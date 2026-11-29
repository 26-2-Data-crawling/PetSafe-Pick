"""PetSafe Pick - 본 크롤링 통합본 (V3 RAW 33컬럼)

필요: 같은 폴더에 site_test.py (URL 수집/robots/렌더링 함수를 가져다 씁니다)
실행: python crawl_raw.py acana --render   (아카나: 동적/Playwright)
      python crawl_raw.py anf               (ANF: 정적/requests)
결과: data/raw/{사이트}/{사이트}.csv  (utf-8-sig)
      data/raw/{사이트}/html/*.html (원본 저장: 파싱을 고칠 때 다시 접속하지 않고 재사용)

요청 간격은 5초 이상, robots.txt 규칙을 따른다.
"""
import argparse
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
from bs4 import BeautifulSoup

import site_test as st

SITE = "acana"            # main()에서 인자로 바뀐다
OUT_DIR = Path("data/raw/acana")
HTML_DIR = OUT_DIR / "html"
MAX_PRODUCTS = 80          # 상한 (실제는 목록에서 찾은 만큼)
KST = timezone(timedelta(hours=9))

COLUMNS = [
    "product_id", "source", "brand", "product_name", "url", "collected_at", "food_type",
    "life_stage", "sizes_raw", "weight_g", "description", "ingredients_raw",
    "crude_protein", "crude_fat", "crude_fiber", "crude_ash", "moisture",
    "calcium", "phosphorus", "kcal_per_kg", "carbohydrate", "potassium", "sodium",
    "magnesium", "omega3", "omega6", "dha", "epa", "vitamin_c", "vitamin_e",
    "kcal_per_cup", "price", "price_per_100g",
]

# 아카나 일부 페이지는 지방 항목이 영어 'Fat content' 로 표기된다 (조지방/지방 함량 은 기존 패턴)
st.NUTRI_PATTERNS["crude_fat"] = r"(?:조지방|지방\s*함량|crude fat|fat content)\D{0,12}?(\d+(?:\.\d+)?)\s*%"

# 이 스크립트에서만 추가로 읽는 값 (못 찾으면 NaN. 추측하지 않는다)
EXTRA_PATTERNS = {
    "calcium": r"(?:칼슘|calcium)\D{0,12}?(\d+(?:\.\d+)?)\s*%",
    "phosphorus": r"(?:phosphorus|(?<![가-힣])인(?![가-힣]))\D{0,12}?(\d+(?:\.\d+)?)\s*%",
    "omega3": r"(?:오메가\s*-?3|omega[\s-]*3)[^\d\n]{0,25}?(\d+(?:\.\d+)?)\s*%",
    "omega6": r"(?:오메가\s*-?6|omega[\s-]*6)[^\d\n]{0,25}?(\d+(?:\.\d+)?)\s*%",
    "dha": r"\bDHA\b\D{0,12}?(\d+(?:\.\d+)?)\s*%",
    "epa": r"\bEPA\b\D{0,12}?(\d+(?:\.\d+)?)\s*%",
}


def find_sizes(body_text):
    """'2kg / 6kg / 11.4kg' 같은 용량 옵션. 급여량 표(체중 kg)와 섞이지 않도록 급여 안내 앞부분만 본다."""
    cut = re.search(r"급여\s*(?:가이드|안내|량)|feeding", body_text, flags=re.I)
    head = body_text[: cut.start()] if cut else body_text[:3000]
    found = []
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(kg|g)\b", head, flags=re.I):
        val, unit = float(m.group(1).replace(",", ".")), m.group(2).lower()
        if unit == "g" and val < 100:          # '6g' 같은 급여량·첨가량 숫자는 용량이 아니다
            continue
        tok = f"{m.group(1).replace(',', '.')}{unit}"
        if tok not in found:
            found.append(tok)
    return found


def find_sizes_dom(html, body_text):
    """아카나: <div class="product-sizes"> 안의 <span class="sizes"> ('2kg / 6kg / 11.4kg') 만 읽는다.
    이 요소가 있으면 비어 있어도 그대로 신뢰한다(용량 정보가 없는 제품은 빈칸). 요소가 없는 사이트는 본문 휴리스틱."""
    soup = BeautifulSoup(html, "lxml")
    el = soup.select_one(".product-sizes .sizes")
    if el is None:
        return find_sizes(body_text)
    found = []
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(kg|g)\b", el.get_text(" ", strip=True), flags=re.I):
        tok = f"{m.group(1).replace(',', '.')}{m.group(2).lower()}"
        if tok not in found:
            found.append(tok)
    return found


def raw_life_stage(name, body_text):
    """AAFCO 문장/한국어 문구/제품명에서 '원문 그대로의 표현'을 가져온다. (표준화는 A 담당)"""
    # 1순위: 제품 정보 박스의 '급여대상 (연령)' 값. 예) 생후 12개월 이후 (같은 줄 또는 다음 줄)
    m = re.search(r"급여\s*대상\s*\(?\s*연령\s*\)?\s*[:：]?[ \t]*\n?[ \t]*([^\n]{2,40})", body_text)
    if m and not re.match(r"(?:맛|중량|급여\s*대상)", m.group(1).strip()):
        return m.group(1).strip()
    m = re.search(r"AAFCO[^.]{0,250}?(all life stages?|adult maintenance|growth(?: and reproduction)?)",
                  body_text, flags=re.I)
    if m:
        return m.group(1)
    m = re.search(r"전\s*견종\s*및\s*전\s*연령\s*대상|전\s*연령\s*대상", body_text)
    if m:
        return m.group(0)
    m = re.search(r"puppy|junior|senior|adult|퍼피|시니어|성견|어덜트|에이징|노령", name or "", flags=re.I)
    return m.group(0) if m else None


def kcal_values(body_text):
    num = r"(\d{1,2},?\d{3}(?:\.\d+)?|\d{3,5}(?:\.\d+)?)"      # 3,800 처럼 쉼표가 있어도 인식
    per_kg = re.search(num + r"\s*kcal\s*/\s*kg", body_text, flags=re.I)
    if per_kg:
        kg = float(per_kg.group(1).replace(",", ""))
    else:
        per100 = re.search(r"(\d{3,4}(?:\.\d+)?)\s*kcal\s*/\s*100\s*g", body_text, flags=re.I)
        kg = float(per100.group(1)) * 10 if per100 else None
    cup = re.search(r"(\d{2,4}(?:\.\d+)?)\s*kcal\s*/\s*(?:cup|컵)", body_text, flags=re.I)
    return kg, float(cup.group(1)) if cup else None


def normalize_life_stage(raw, name):
    """공통 스키마: puppy / adult / senior / all, 근거가 없으면 None(NaN).
    우선순위: 사이트 '급여대상' 원문의 전연령 표기 -> 원문 속 단어 -> 제품명 -> 나이 표현(12개월 이상=adult, 11세 이상=senior)."""
    t = (raw or "").strip()
    low = t.lower()
    if re.search(r"전\s*견종|전\s*연령|전연령|all life stages?", low):
        return "all"
    if re.search(r"adult maintenance|\badult\b|성견|어덜트", low):
        return "adult"
    if re.search(r"\bpuppy\b|growth|퍼피|자견", low):
        return "puppy"
    if re.search(r"senior|시니어|노령|에이징", low):
        return "senior"
    n = (name or "").lower()
    if re.search(r"senior|시니어|노령|에이징", n):
        return "senior"
    if re.search(r"puppy|퍼피|junior", n):
        return "puppy"
    if re.search(r"adult|어덜트|성견", n):
        return "adult"
    m = re.search(r"(\d+)\s*(개월|세)", t)
    if m:
        months = int(m.group(1)) * (1 if m.group(2) == "개월" else 12)
        if months >= 132:
            return "senior"
        if months >= 12:
            return "adult"
    return None


LOG = []          # collection_log 행 (build_row 가 채운다)
LOG_COLUMNS = ["product_id", "field_name", "original_value", "normalized_value", "original_unit",
               "condition", "nutrition_basis", "extraction_method", "verified", "note"]
LOG_FIELDS = {      # 필드 -> (정규식, 단위)
    "crude_protein": (st.NUTRI_PATTERNS["crude_protein"], "%"),
    "crude_fat": (st.NUTRI_PATTERNS["crude_fat"], "%"),
    "crude_fiber": (st.NUTRI_PATTERNS["crude_fiber"], "%"),
    "crude_ash": (st.NUTRI_PATTERNS["crude_ash"], "%"),
    "moisture": (st.NUTRI_PATTERNS["moisture"], "%"),
}


def _condition(window):
    w = window.lower()
    if re.search(r"이상|최소|\bmin", w):
        return "min"
    if re.search(r"이하|최대|\bmax", w):
        return "max"
    return ""


def add_log(row, body, raw_stage):
    """공통 스키마 5절: 보증성분 조건(MIN/MAX), 기준, 원본 단위, 추출 방식을 별도 로그에 남긴다."""
    pid = row["product_id"]
    fields = dict(LOG_FIELDS)
    for key in ("calcium", "phosphorus", "dha", "epa", "omega3", "omega6"):
        fields[key] = (EXTRA_PATTERNS[key], "%")
    for key, (pat, unit) in fields.items():
        m = re.search(pat, body, flags=re.I)
        if not m:
            if key in ("crude_protein", "crude_fat", "crude_fiber", "crude_ash", "moisture", "calcium", "phosphorus"):
                LOG.append([pid, key, "", "", unit, "", "Unknown", "regex(html)", False, "페이지에서 찾지 못함"])
            continue
        # 숫자 바로 뒤의 '이상/이하/최소/최대/min/max' 만 조건으로 본다 (앞뒤 다른 항목의 표기와 섞이지 않게)
        mc = re.match(r"\s*\(?\s*(이상|이하|최소|최대|min|max)\w*\.?\)?", body[m.end():], flags=re.I)
        cond = _condition(mc.group(1)) if mc else _condition(m.group(0))
        orig = re.sub(r"\s+", " ", m.group(0) + (mc.group(0) if mc else "")).strip()
        LOG.append([pid, key, orig, row[key], unit, cond, "Unknown", "regex(html)", False,
                    "" if cond else "MIN/MAX 표기 없음"])
    kg = re.search(r"(\d{1,2},?\d{3}(?:\.\d+)?|\d{3,5}(?:\.\d+)?)\s*kcal\s*/\s*kg", body, flags=re.I)
    if kg:
        LOG.append([pid, "kcal_per_kg", re.sub(r"\s+", " ", kg.group(0)), row["kcal_per_kg"], "kcal/kg", "",
                    "Unknown", "regex(html)", False, ""])
    else:
        LOG.append([pid, "kcal_per_kg", "", "", "kcal/kg", "", "Unknown", "regex(html)", False, "페이지에서 찾지 못함"])
    LOG.append([pid, "life_stage", raw_stage or "", row["life_stage"], "", "", "", "rule(급여대상/제품명)", False,
                "" if row["life_stage"] else "연령 근거 없음 -> NaN"])
    if row["sizes_raw"]:
        LOG.append([pid, "weight_g", row["sizes_raw"], row["weight_g"], "kg/g", "", "", "dom/regex", False,
                    "첫 용량을 대표 중량으로 사용"])


def to_float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def build_row(url, html, cfg):
    base = st.parse_product(url, html, cfg)               # 이름/원재료/영양(조단백 등)/설명
    body = BeautifulSoup(html, "lxml").get_text("\n", strip=True)
    sizes = find_sizes_dom(html, body)
    kcal_kg, kcal_cup = kcal_values(body)
    slug = Path(urlparse(url).path).stem

    row = {c: None for c in COLUMNS}
    row.update({
        "product_id": f"{SITE}_{slug}",
        "source": urlparse(url).netloc,
        "brand": cfg["brand_name"],
        "product_name": base["product_name"],
        "url": url,
        "collected_at": datetime.now(KST).isoformat(timespec="seconds"),
        "food_type": "dry",
        "life_stage": None,
        "sizes_raw": "|".join(sizes) if sizes else None,
        "weight_g": st.parse_weight_g(sizes[0]) if sizes else None,   # 첫 용량 = 대표 용량 (팀 합의 필요)
        "description": base["description_full"],
        "ingredients_raw": base["ingredients_raw"],
        "crude_protein": to_float(base["crude_protein"]),
        "crude_fat": to_float(base["crude_fat"]),
        "crude_fiber": to_float(base["crude_fiber"]),
        "crude_ash": to_float(base["crude_ash"]),
        "moisture": to_float(base["moisture"]),
        "kcal_per_kg": kcal_kg,
        "kcal_per_cup": kcal_cup,
        "price": None,            # 이 사이트들은 가격 미제공 (다른 사이트로 확장 시 수정)
        "price_per_100g": None,
    })
    for key, pat in EXTRA_PATTERNS.items():
        m = re.search(pat, body, flags=re.I)
        row[key] = to_float(m.group(1)) if m else None
    raw_stage = raw_life_stage(base["product_name"], body)
    row["life_stage"] = normalize_life_stage(raw_stage, base["product_name"])
    add_log(row, body, raw_stage)
    # 사이트 원문 자체가 깨진 글자(U+FFFD)로 내려오는 경우: 같은 제품군 다른 페이지에서 확인된 '라벤더'만 복구한다.
    for col in ("ingredients_raw", "description", "product_name"):
        if isinstance(row[col], str):
            row[col] = re.sub("\ufffd+벤더", "라벤더", row[col])
            if "\ufffd" in row[col]:
                print(f"  [경고] {row['product_id']} {col} 에 깨진 글자(U+FFFD)가 남아 있습니다.")
    return row


URL_FROM_STEM = {            # 저장된 파일명 -> 원래 제품 주소
    "anf": lambda stem: f"https://wooriwa.com/{stem}/",
    "acana": lambda stem: f"https://apac.acana.com/ko-KR/{stem}.html",
    "orijen": lambda stem: f"https://apac.orijenpetfoods.com/ko-KR/{stem}.html",
}


def save_outputs(df):
    """스키마 5절: data/raw/브랜드명_raw.csv + 브랜드명_collection_log.csv (UTF-8-SIG, index=False)"""
    raw_dir = Path("data/raw")
    raw_dir.mkdir(parents=True, exist_ok=True)
    path = raw_dir / f"{SITE}_raw.csv"
    log_path = raw_dir / f"{SITE}_collection_log.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    pd.DataFrame(LOG, columns=LOG_COLUMNS).to_csv(log_path, index=False, encoding="utf-8-sig")
    print(f"저장: {path}  shape={df.shape}")
    print(f"저장: {log_path}  행={len(LOG)}")


def offline(cfg):
    """저장해 둔 HTML만 다시 읽어서 CSV를 새로 만든다. 사이트에 접속하지 않는다."""
    LOG.clear()
    if SITE not in URL_FROM_STEM:
        print("이 사이트는 --offline 을 지원하지 않습니다.")
        sys.exit(1)
    files = sorted(HTML_DIR.glob("*.html"))
    print(f"=== {SITE} 오프라인 재파싱: HTML {len(files)}개 (접속 없음) ===")
    rows = []
    for f in files:
        url = URL_FROM_STEM[SITE](f.stem)
        if cfg.get("exclude") and re.search(cfg["exclude"], url, flags=re.I):
            print(f"  제외(exclude 규칙): {f.stem}")
            continue
        rows.append(build_row(url, f.read_text(encoding="utf-8"), cfg))
    df = pd.DataFrame(rows, columns=COLUMNS)
    save_outputs(df)
    print("\n컬럼별 채움 (값이 있는 제품 수 / 전체)")
    for c in COLUMNS:
        print(f"  {c:16s} {df[c].notna().sum():>3}/{len(df)}")
    print("\n미리보기")
    print(df[["product_id", "product_name", "life_stage", "sizes_raw", "weight_g",
              "crude_protein", "crude_fat", "kcal_per_kg"]].to_string(index=False))


def main():
    global SITE, OUT_DIR, HTML_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("site", choices=["acana", "anf", "naturalbalance", "orijen"])
    ap.add_argument("--render", action="store_true", help="Playwright(동적) 사용")
    ap.add_argument("--offline", action="store_true",
                    help="접속하지 않고 data/raw/{사이트}/html 에 저장된 HTML을 다시 파싱만 한다")
    args = ap.parse_args()
    SITE = args.site
    OUT_DIR = Path("data/raw") / SITE
    HTML_DIR = OUT_DIR / "html"

    cfg = st.SITES[SITE]
    LOG.clear()
    if args.offline:
        offline(cfg)
        return
    delay = cfg["delay"]
    mode = "동적/Playwright" if args.render else "정적/requests"
    print(f"=== {SITE} 본 크롤링 시작 ({mode}, 간격 {delay}초) ===")

    robots = st.check_robots(cfg["base"])
    if robots.get("crawl_delay"):
        delay = max(delay, robots["crawl_delay"])

    urls = st.get_product_urls(cfg, limit=MAX_PRODUCTS, rules=robots.get("rules", []), render=args.render)
    uniq, seen = [], set()
    for u in urls:
        key = u if "product_no=" in u else u.split("?")[0].split("#")[0]   # 내추럴발란스는 쿼리가 제품 식별자
        if key not in seen:
            seen.add(key)
            uniq.append(key)
    print(f"[urls] {len(uniq)}개")
    for u in uniq:
        print("  ", u)
    if not uniq:
        print("제품 URL을 못 찾았습니다. 중단합니다.")
        sys.exit(1)

    HTML_DIR.mkdir(parents=True, exist_ok=True)
    rows, errors = [], []
    for i, url in enumerate(uniq, 1):
        try:
            status, html = st.fetch_rendered(url) if args.render else st.fetch_requests(url)
            if status != 200:
                errors.append((url, f"status {status}"))
                print(f"[{i}/{len(uniq)}] 실패 status={status}")
                if status in (403, 429):
                    print("접근 제한(403/429). 우회하지 않고 중단합니다.")
                    break
            else:
                (HTML_DIR / f"{Path(urlparse(url).path).stem}.html").write_text(html, encoding="utf-8")
                row = build_row(url, html, cfg)
                rows.append(row)
                print(f"[{i}/{len(uniq)}] OK {row['product_name']}")
        except Exception as e:  # noqa: BLE001
            errors.append((url, repr(e)))
            print(f"[{i}/{len(uniq)}] 예외 {e!r}")
        time.sleep(delay)

    if not rows:
        print("수집된 제품이 없습니다.")
        sys.exit(1)

    df = pd.DataFrame(rows, columns=COLUMNS)
    save_outputs(df)
    print(f"(실패 {len(errors)}건)")
    for u, why in errors:
        print("  실패:", u, why)

    print("\n컬럼별 채움 (값이 있는 제품 수 / 전체)")
    for c in COLUMNS:
        print(f"  {c:16s} {df[c].notna().sum():>3}/{len(df)}")
    print("\n미리보기")
    print(df[["product_id", "product_name", "life_stage", "sizes_raw", "weight_g",
              "crude_protein", "crude_fat", "kcal_per_kg"]].to_string(index=False))


if __name__ == "__main__":
    main()
