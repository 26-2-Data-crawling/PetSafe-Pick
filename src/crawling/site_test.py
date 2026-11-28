"""PetSafe Pick - 사이트 테스트 스크립트 (제품 5개 수집 -> CSV -> O/△/X 요약)

사용법
    pip install requests beautifulsoup4 lxml pandas playwright
    playwright install chromium          # Playwright가 필요할 때만

    python site_test.py royalcanin       # SITES 에 정의한 이름
    python site_test.py royalcanin --render   # requests 대신 Playwright 사용

순서: robots 확인 -> 제품 URL 5개 -> requests 응답 확인 -> 필드 추출 -> 5개 반복 -> CSV -> 요약
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import pandas as pd
import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (PetSafePick student project; contact: team email)"
HEADERS = {"User-Agent": UA, "Accept-Language": "ko,en;q=0.8"}
N_SAMPLE = 5

# ---------------------------------------------------------------------------
# 1) 사이트 설정: 여기만 사이트마다 고친다.
#    - url_pattern : 사이트맵에서 "강아지 건식 사료 상세 페이지"만 고르는 정규식 (직접 보고 수정)
#    - delay       : 요청 간격(초). Hill's는 robots Crawl-delay 10 이므로 10 이상.
#    - selectors   : 개발자도구(F12)로 찾은 CSS selector. 모르면 None 으로 두면 텍스트 검색으로 시도.
# ---------------------------------------------------------------------------
SITES = {
    "royalcanin": {
        "base": "https://www.royalcanin.com",
        "sitemap": "https://www.royalcanin.com/kr/sitemap.xml",
        "url_pattern": r"/kr/dogs/products/",      # 예시: 실제 URL 보고 수정
        "delay": 5,
        "selectors": {"name": "h1", "brand": None, "price": None,
                      "ingredients": None, "description": None},
    },
    "hills": {
        "base": "https://www.hillspet.co.kr",
        "sitemap": "https://www.hillspet.co.kr/sitemap.xml",
        "url_pattern": r"/dog-food/",               # 예시: 실제 URL 보고 수정
        "delay": 10,                                # robots.txt Crawl-delay: 10
        "selectors": {"name": "h1", "brand": None, "price": None,
                      "ingredients": None, "description": None},
    },
    # ---- C 파트: robots.txt 확인 완료 (아래 url_pattern/selectors 는 직접 보고 수정) ----
    "anf": {
        "brand_name": "ANF",
        "base": "https://wooriwa.com",
        "sitemap": None,   # 사이트맵 인덱스가 블로그 글 등 하위 파일이 많고 느려서 사용하지 않음
        "list_url": "https://wooriwa.com/brands/anf/",        # 1단계: 제품 라인(카테고리) 링크가 있는 페이지
        "category_pattern": r"/brands/anf/anf-[^/]+/?$",     # 1단계에서 모을 카테고리 주소
        "category_exclude": r"treat|snack|간식",              # 간식 카테고리 제외 (주소 확인 후 수정)
        # 2단계: 카테고리 페이지 안의 개별 제품 카드 링크. 예) /anf-life-stage-dog-6-aging/
        "url_pattern": r"wooriwa\.com/anf-[a-z0-9-]*dog[a-z0-9-]*/?(?:\?|$)",
        "exclude": r"-cat(-|/|$)|tab=cat|treat|snack|anf-dr-pro-",   # 고양이/간식/처방식(닥터프로) 제외 (README: 처방식 제외)
        "delay": 5,
        "selectors": {"name": "h1", "brand": None, "price": None,
                      "ingredients": None, "description": None},
    },
    "acana": {
        "brand_name": "ACANA",
        "base": "https://apac.acana.com",
        "sitemap": None,                              # /sitemap.xml 404 확인됨
        "list_url": "https://apac.acana.com/ko-KR/search?cgid=dogs",
        "url_pattern": r"/ko-KR/ap-(ds|ns)-aca-",    # 건식만. 실제 URL 보고 수정
        # 사이트맵이 없고 목록 링크도 못 찾을 때 쓰는 시작 URL (웹 검색에서 확인한 강아지 건식 제품).
        # 본 크롤링용 목록은 브라우저로 제품 목록 페이지를 찾아 따로 만들어야 한다.
        "seed_urls": [
            "https://apac.acana.com/ko-KR/ap-ds-aca-freshwater-fish.html",
            "https://apac.acana.com/ko-KR/ap-ds-aca-light-fit.html",
            "https://apac.acana.com/ko-KR/ap-ds-aca-wild-atlantic-dog.html",
            "https://apac.acana.com/ko-KR/ap-ds-aca-puppy-junior.html",
            "https://apac.acana.com/ko-KR/ap-ds-aca-meadowlands-dog.html",
            "https://apac.acana.com/ko-KR/ap-ns-aca-adult.html",
            "https://apac.acana.com/ko-KR/ap-ns-aca-puppy-junior.html",
        ],
        "exclude": r"cat|kitten|freeze|wet",         # 고양이/동결건조/습식 제외
        "delay": 5,
        "selectors": {"name": "h1", "brand": None, "price": None,
                      "ingredients": None, "description": None},
    },
    "orijen": {
        "brand_name": "ORIJEN",
        "base": "https://apac.orijenpetfoods.com",
        "sitemap": None,
        "list_url": "https://apac.orijenpetfoods.com/ko-KR/search?cgid=dogs",   # 건식 7개, 페이지네이션 없음
        "url_pattern": r"/ko-KR/ap-ori-ns-",
        "seed_urls": [
            "https://apac.orijenpetfoods.com/ko-KR/ap-ori-ns-puppy.html",
            "https://apac.orijenpetfoods.com/ko-KR/ap-ori-ns-puppylrg.html",
            "https://apac.orijenpetfoods.com/ko-KR/ap-ori-ns-original.html",
            "https://apac.orijenpetfoods.com/ko-KR/ap-ori-ns-sixfish.html",
            "https://apac.orijenpetfoods.com/ko-KR/ap-ori-ns-small-breed.html",
            "https://apac.orijenpetfoods.com/ko-KR/ap-ori-ns-fittrim.html",
            "https://apac.orijenpetfoods.com/ko-KR/ap-ori-ns-senior.html",
        ],
        "exclude": r"cat|kitten|freeze|wet",
        "delay": 5,
        "selectors": {"name": "h1", "brand": None, "price": None,
                      "ingredients": None, "description": None},
    },
    "naturalbalance": {
        "brand_name": "Natural Balance",
        "base": "https://naturalbalance.co.kr",
        "sitemap": None,                              # sitemap.xml 이 vetglobal.co.kr(별도 쇼핑몰) 링크를 돌려줘서 사용 안 함
        "list_url": "https://naturalbalance.co.kr/product/brand01.html?cate_no=29",
        "url_pattern": r"/product/detail\.html\?product_no=\d+&cate_no=63",   # 건식 강아지(DOG>DRY)만
        "exclude": r"page_4=|page_6=|/exec/front/",  # robots 로 막힌 파라미터/경로 (+ 캔/간식/고양이는 직접 걸러야 함)
        "delay": 10,                                 # bingbot Crawl-delay 10 을 참고해 보수적으로
        "selectors": {"name": "h1", "brand": None, "price": None,
                      "ingredients": None, "description": None},
    },
    "farmina": {
        "base": "https://www.farmina.com",
        "sitemap": "https://www.farmina.com/sitemap.xml",  # 없을 수 있음 -> list_url 사용
        "list_url": "https://www.farmina.com/kr/",          # 사이트맵이 없을 때 링크 수집
        "url_pattern": r"/(kr|us)/.*(dog|canine).*\.html",
        "delay": 5,
        "selectors": {"name": "h1", "brand": None, "price": None,
                      "ingredients": None, "description": None},
    },
}

# ---------------------------------------------------------------------------
# 2) robots.txt 확인
# ---------------------------------------------------------------------------
def parse_robots_rules(text):
    """User-agent: * 그룹의 Allow/Disallow/Crawl-delay 를 읽는다. (와일드카드 * 와 $ 지원)"""
    rules, delay, in_star, seen_rule = [], None, False, False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, val = [s.strip() for s in line.split(":", 1)]
        key = key.lower()
        if key == "user-agent":
            if seen_rule:                 # 새 그룹 시작
                in_star, seen_rule = False, False
            if val == "*":
                in_star = True
        elif in_star and key in ("allow", "disallow"):
            seen_rule = True
            if val:                        # 빈 Disallow 는 '전부 허용'
                rules.append((key, val))
        elif in_star and key == "crawl-delay":
            try:
                delay = float(val)
            except ValueError:
                pass
    return rules, delay


def _rule_regex(pattern):
    end = pattern.endswith("$")
    body = re.escape(pattern[:-1] if end else pattern).replace(r"\*", ".*")
    return re.compile("^" + body + ("$" if end else ""))


def is_allowed(url, rules):
    """가장 긴 매칭 규칙이 이긴다(길이가 같으면 Allow). 와일드카드 지원."""
    p = urlparse(url)
    target = p.path + (("?" + p.query) if p.query else "")
    best_len, allowed = -1, True
    for kind, pat in rules:
        if _rule_regex(pat).match(target):
            if len(pat) > best_len or (len(pat) == best_len and kind == "allow"):
                best_len, allowed = len(pat), (kind == "allow")
    return allowed


def check_robots(base, sample_url=None):
    try:
        r = requests.get(urljoin(base, "/robots.txt"), headers=HEADERS, timeout=10)
    except Exception as e:  # noqa: BLE001
        print(f"[robots] 읽기 실패: {e}")
        return {"exists": None, "crawl_delay": None, "allowed": None, "rules": []}
    if r.status_code == 404:
        print("[robots] 404 -> robots.txt 없음 (허용이라는 뜻은 아님, 이용약관 확인)")
        return {"exists": False, "crawl_delay": None, "allowed": True, "rules": []}
    rules, delay = parse_robots_rules(r.text)
    allowed = is_allowed(sample_url, rules) if sample_url else True
    print(f"[robots] 규칙 {len(rules)}개, Crawl-delay={delay}, sample 허용={allowed}")
    return {"exists": True, "crawl_delay": delay, "allowed": allowed, "rules": rules}


# ---------------------------------------------------------------------------
# 3) 제품 URL 수집 (사이트맵 우선, 없으면 목록 페이지 링크)
# ---------------------------------------------------------------------------
def http_get(url, retries=2, timeout=40):
    """시간 초과/연결 오류가 나도 멈추지 않고 재시도 후 None 을 돌려준다."""
    for i in range(retries + 1):
        try:
            return requests.get(url, headers=HEADERS, timeout=timeout)
        except requests.exceptions.RequestException as e:
            print(f"[http] {url} 실패({i + 1}/{retries + 1}): {type(e).__name__}")
            time.sleep(3)
    return None


def urls_from_sitemap(sitemap_url, pattern, limit, depth=0):
    if depth > 2:
        return []
    r = http_get(sitemap_url)
    if r is None or r.status_code != 200:
        print(f"[sitemap] {sitemap_url} -> {None if r is None else r.status_code} (건너뜀)")
        return []
    locs = re.findall(r"<loc>\s*(.*?)\s*</loc>", r.text)
    found = []
    for loc in locs:
        if loc.endswith(".xml"):           # 사이트맵 인덱스 -> 하위 사이트맵
            found += urls_from_sitemap(loc, pattern, limit - len(found), depth + 1)
        elif re.search(pattern, loc):
            found.append(loc)
        if len(found) >= limit:
            break
    return found


def urls_from_list_page(list_url, pattern, limit):
    r = http_get(list_url)
    if r is None or r.status_code != 200:
        print(f"[list] {list_url} -> {None if r is None else r.status_code} (건너뜀)")
        return []
    soup = BeautifulSoup(r.text, "lxml")
    found = []
    for a in soup.select("a[href]"):
        href = urljoin(list_url, a["href"])
        if re.search(pattern, href) and href not in found:
            found.append(href)
        if len(found) >= limit:
            break
    return found


def urls_from_list_page_rendered(list_url, pattern, limit, scrolls=4):
    """Playwright 로 목록 페이지를 열고 스크롤해서(무한 스크롤/지연 로딩 대응) 링크를 모은다."""
    from playwright.sync_api import sync_playwright
    found = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=UA, locale="ko-KR")
        try:
            page.goto(list_url, wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(2500)
            for _ in range(scrolls):
                page.mouse.wheel(0, 4000)
                page.wait_for_timeout(1200)
            hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        except Exception as e:  # noqa: BLE001
            print(f"[list-render] 실패: {type(e).__name__}: {e}")
            hrefs = []
        browser.close()
    for h in hrefs:
        if re.search(pattern, h) and h not in found:
            found.append(h)
        if len(found) >= limit:
            break
    print(f"[list-render] {list_url} 에서 패턴에 맞는 링크 {len(found)}개")
    return found


def get_product_urls(cfg, limit=N_SAMPLE, rules=(), render=False):
    """사이트맵 -> 목록 페이지 순으로 모으고, exclude 패턴과 robots 규칙에 걸리는 URL 은 버린다."""
    def ok(u):
        if cfg.get("exclude") and re.search(cfg["exclude"], u, flags=re.I):
            return False
        return is_allowed(u, rules)

    pool = limit * 6                      # 걸러질 것을 감안해 넉넉히 모은다
    urls = []
    if cfg.get("sitemap"):
        urls = [u for u in urls_from_sitemap(cfg["sitemap"], cfg["url_pattern"], pool) if ok(u)]
    list_fn = urls_from_list_page_rendered if render else urls_from_list_page
    if len(urls) < limit and cfg.get("category_pattern") and cfg.get("list_url"):
        # 2단계 수집: 목록 -> 카테고리 페이지들 -> 각 카테고리의 제품 링크
        cats = [c for c in list_fn(cfg["list_url"], cfg["category_pattern"], 40)
                if not re.search(cfg.get("category_exclude") or r"$^", c, flags=re.I)]
        print(f"[category] {len(cats)}개")
        for c in cats:
            print("   ", c)
        for c in cats:
            if len(urls) >= limit:
                break
            for u in list_fn(c, cfg["url_pattern"], pool):
                u = u.split("#")[0]
                if u not in urls and ok(u):
                    urls.append(u)
            time.sleep(cfg.get("delay", 5))
    elif len(urls) < limit and cfg.get("list_url"):
        for u in list_fn(cfg["list_url"], cfg["url_pattern"], pool):
            if u not in urls and ok(u):
                urls.append(u)
    if len(urls) < limit and cfg.get("seed_urls"):
        print("[urls] 사이트맵/목록에서 못 찾아 seed_urls 로 보충합니다.")
        for u in cfg["seed_urls"]:
            if u not in urls and ok(u):
                urls.append(u)
    return urls[:limit]


# ---------------------------------------------------------------------------
# 4) 페이지 가져오기: requests 먼저, 필요하면 Playwright
# ---------------------------------------------------------------------------
def fetch_requests(url):
    r = requests.get(url, headers=HEADERS, timeout=15)
    return r.status_code, r.text


def fetch_rendered(url, wait_ms=1500):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=UA, locale="ko-KR")
        resp = page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(wait_ms)
        # 접힌 영역/탭 클릭이 필요하면 여기서 page.click("selector") 추가
        html = page.content()
        status = resp.status if resp else None
        browser.close()
    return status, html


def probe(url):
    """STEP 2: requests 응답 확인. 본문이 짧거나 제품명이 없으면 렌더링 필요 가능성."""
    status, html = fetch_requests(url)
    soup = BeautifulSoup(html, "lxml")
    h1 = soup.select_one("h1")
    print(f"[probe] status={status}, len={len(html)}, title={soup.title.string if soup.title else None}, "
          f"h1={h1.get_text(strip=True) if h1 else None}")
    return status, len(html), bool(h1)


# ---------------------------------------------------------------------------
# 5) 필드 추출
# ---------------------------------------------------------------------------
def text_of(soup, selector):
    if not selector:
        return None
    el = soup.select_one(selector)
    return el.get_text(" ", strip=True) if el else None


def jsonld_product(soup):
    """schema.org Product JSON-LD 가 있으면 이름/브랜드/설명/가격을 바로 얻는다."""
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.string or "")
        except Exception:  # noqa: BLE001
            continue
        items = data if isinstance(data, list) else [data]
        for it in items:
            if isinstance(it, dict) and it.get("@type") in ("Product", ["Product"]):
                offers = it.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                brand = it.get("brand")
                return {
                    "name": it.get("name"),
                    "brand": brand.get("name") if isinstance(brand, dict) else brand,
                    "description": it.get("description"),
                    "price": offers.get("price"),
                }
    return {}


HEAD_WORDS = r"(?:성분|원재료(?:명)?|ingredients?|composition)"
STOP_WORDS = r"(?:보장\s*성분|보장된\s*분석|등록\s*성분|guaranteed analysis|analytical|급여|feeding|영양\s*정보|nutrition)"


def find_after_keyword(text, keywords=None, max_len=2500):
    """'성분/원재료/Ingredients/Composition' 라는 **제목 줄**을 찾고, 다음 제목 전까지를 가져온다.
    본문 문장 속의 'ingredients' 같은 단어(홍보 문구)에는 반응하지 않는다."""
    lines = [l.strip() for l in text.splitlines()]
    for i, line in enumerate(lines):
        if re.fullmatch(HEAD_WORDS + r"\s*[:：]?", line, flags=re.I):
            chunk = []
            for nxt in lines[i + 1:]:
                if re.fullmatch(STOP_WORDS + r".{0,20}", nxt, flags=re.I):
                    break
                chunk.append(nxt)
                if sum(len(c) for c in chunk) > max_len:
                    break
            joined = " ".join(c for c in chunk if c).strip()
            if len(joined) >= 20:
                return joined[:max_len]
    return None


NUTRI_PATTERNS = {
    # 'protein' 같은 흔한 단어만으로는 매칭하지 않는다 (홍보 문구의 '70% ...' 오인 방지)
    "crude_protein": r"(?:조단백(?:질)?|crude protein)\D{0,12}?(\d+(?:\.\d+)?)\s*%",
    "crude_fat": r"(?:조지방|지방\s*함량|crude fat)\D{0,12}?(\d+(?:\.\d+)?)\s*%",
    "crude_fiber": r"(?:조섬유|crude fibers?|crude fibres?)\D{0,12}?(\d+(?:\.\d+)?)\s*%",
    "crude_ash": r"(?:조회분|crude ash|\bash\b)\D{0,12}?(\d+(?:\.\d+)?)\s*%",
    "moisture": r"(?:수분|moisture)\D{0,12}?(\d+(?:\.\d+)?)\s*%",
    # 3,120 처럼 쉼표가 있는 숫자도 통째로 읽는다 (쉼표 뒤만 잡히는 오류 방지)
    "kcal": r"(\d{1,2},\d{3}(?:\.\d+)?|\d{3,5}(?:\.\d+)?)\s*kcal\s*/\s*kg|(\d{3,4}(?:\.\d+)?)\s*kcal\s*/\s*100\s*g",
}


def parse_nutrition(text):
    out = {}
    for key, pat in NUTRI_PATTERNS.items():
        m = re.search(pat, text, flags=re.I)
        if m:
            out[key] = next((g for g in m.groups() if g), None)
            if key == "kcal" and out[key]:
                out[key] = out[key].replace(",", "")
        else:
            out[key] = None            # 없는 값은 추측하지 않는다
    return out


def parse_weight_g(text):
    """'2kg', '500 g', '5.5lb' 중 첫 번째 값을 g 로 변환. 여러 용량이면 첫 번째만(대표 용량)."""
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|g|lb)\b", text or "", flags=re.I)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    unit = m.group(2).lower()
    return round(val * {"kg": 1000, "g": 1, "lb": 453.592}[unit], 1)


def _stage_from(t):
    t = (t or "").lower()
    if re.search(r"all life stages?|전연령|전 연령", t):
        return "all"
    if re.search(r"puppy|junior|퍼피|자견|성장기", t):
        return "puppy"
    if re.search(r"senior|mature|시니어|노령|에이징", t):
        return "senior"
    if re.search(r"adult|성견|어덜트", t):
        return "adult"
    return None


def guess_life_stage(name, body_text):
    """1) AAFCO 문장('... for All Life Stages / Adult Maintenance')  2) 제품명 순으로만 판단한다.
    본문 전체(메뉴 등)에서 단어를 찾으면 'senior' 같은 단어에 잘못 반응한다. 못 찾으면 None."""
    m = re.search(r"AAFCO[^.]{0,250}?(all life stages?|adult maintenance|growth|reproduction)",
                  body_text or "", flags=re.I)
    if m:
        k = m.group(1).lower()
        if k.startswith("all life"):
            return "all"
        if k.startswith("adult"):
            return "adult"
        if k.startswith("growth"):
            return "puppy"
    # AAFCO 문장이 없는 페이지(한국어): 제품 설명의 '전 견종 및 전 연령 대상' 문구
    if re.search(r"전\s*견종\s*및\s*전\s*연령|전\s*연령\s*대상", body_text or ""):
        return "all"
    return _stage_from(name)


def clean_html_text(t):
    """description 안에 남은 <p>, <sup> 같은 태그와 중복 공백을 제거한다."""
    if not t:
        return t
    t = BeautifulSoup(t, "lxml").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", t).strip()


def trim_ingredients(t):
    """원재료 뒤에 붙는 대사에너지/AAFCO 문장은 원재료가 아니므로 잘라낸다 (원문은 page 에 그대로 있음)."""
    if not t:
        return t
    # 영어: 대사에너지/AAFCO 문장, 한국어: '...FEDIAF에서 지정한 영양 수준' 문장과 '신진대사 에너지' 이후
    t = re.split(r"METABOLIZABLE ENERGY|Metabolizable Energy|formulated to meet|[^.]{0,80}FEDIAF|신진대사\s*에너지|\s\*",
                 t, maxsplit=1)[0]       # ' *' = 각주(*유전자변형 옥수수 …) 이후는 원재료가 아님
    return re.sub(r"\s+", " ", t).strip(" .")


def parse_product(url, html, cfg):
    soup = BeautifulSoup(html, "lxml")
    sel = cfg["selectors"]
    ld = jsonld_product(soup)
    body_text = soup.get_text("\n", strip=True)

    ingredients = text_of(soup, sel.get("ingredients")) or find_after_keyword(body_text)
    nutrition = parse_nutrition(body_text)
    name = text_of(soup, sel.get("name")) or ld.get("name")
    price_txt = text_of(soup, sel.get("price")) or ld.get("price")

    row = {
        "source": urlparse(url).netloc,
        "url": url,
        "product_name": name,
        "brand": cfg.get("brand_name") or text_of(soup, sel.get("brand")) or ld.get("brand"),
        "price": price_txt,
        "weight_g": parse_weight_g(name or "") or parse_weight_g(body_text[:3000]),
        "life_stage": guess_life_stage(name, body_text),
        "ingredients_raw": trim_ingredients(ingredients),
        "description_full": clean_html_text(text_of(soup, sel.get("description")) or ld.get("description")),
        "page_text_len": len(body_text),
        "collected_at": datetime.now().isoformat(timespec="seconds"),
    }
    row.update(nutrition)
    return row


# ---------------------------------------------------------------------------
# 6) 5개 반복 수집 + CSV + 요약
# ---------------------------------------------------------------------------
def mark(series):
    """채움 비율로 O / △ / X"""
    ratio = series.notna().mean() if len(series) else 0
    return "O" if ratio == 1 else ("△" if ratio > 0 else "X")


def summarize(df):
    fields = ["product_name", "brand", "price", "weight_g", "life_stage",
              "ingredients_raw", "crude_protein", "crude_fat", "crude_fiber",
              "crude_ash", "moisture", "kcal", "description_full"]
    print("\n===== 기록 양식용 요약 (O=5/5, △=일부, X=없음) =====")
    for f in fields:
        if f in df:
            print(f"{f:18s} {mark(df[f])}   ({df[f].notna().sum()}/{len(df)})")
    if "description_full" in df and df["description_full"].notna().any():
        avg = df["description_full"].dropna().str.len().mean()
        print(f"제품 설명 평균 길이: {avg:.0f}자  (너무 짧으면 임베딩용 가치 낮음)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site", choices=SITES.keys())
    ap.add_argument("--render", action="store_true", help="requests 대신 Playwright 사용")
    args = ap.parse_args()

    cfg = SITES[args.site]
    delay = cfg["delay"]
    print(f"=== {args.site} 테스트 시작 (간격 {delay}초) ===")

    robots = check_robots(cfg["base"])           # 먼저 robots 를 읽고 URL 수집 때 규칙을 적용
    if robots.get("crawl_delay"):
        delay = max(delay, robots["crawl_delay"])

    urls = get_product_urls(cfg, rules=robots.get("rules", []), render=args.render)
    print(f"[urls] {len(urls)}개 확보 (robots/exclude 로 걸러진 URL 제외)")
    for u in urls:
        print("  ", u)
    if len(urls) < N_SAMPLE:
        print("제품 URL 5개를 못 모았습니다. url_pattern / exclude / list_url 을 고치세요.")
        sys.exit(1)

    # STEP 2: 첫 URL 응답 확인
    status, length, has_h1 = probe(urls[0])
    use_render = args.render
    if status in (403, 429):
        print("접근 제한(403/429). 우회하지 말고 기록 후 중단.")
        sys.exit(1)
    if not has_h1 and not use_render:
        print("requests 응답에 제품명이 안 보입니다 -> --render 로 다시 실행해 보세요.")

    rows, errors = [], []
    for i, url in enumerate(urls, 1):
        try:
            status, html = fetch_rendered(url) if use_render else fetch_requests(url)
            if status != 200:
                errors.append((url, f"status {status}"))
                print(f"[{i}] 실패 status={status}")
            else:
                row = parse_product(url, html, cfg)
                rows.append(row)
                print(f"[{i}] OK {row['product_name']}")
        except Exception as e:  # noqa: BLE001
            errors.append((url, repr(e)))
            print(f"[{i}] 예외 {e!r}")
        time.sleep(delay)

    df = pd.DataFrame(rows)
    print(f"\n수집 {len(rows)}/{N_SAMPLE}, 실패 {len(errors)}")
    for u, why in errors:
        print("  실패:", u, why)
    if df.empty:
        sys.exit(1)

    out = Path("data/test")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{args.site}_sample_5.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"저장: {path}  shape={df.shape}")
    summarize(df)
    result = "성공" if len(rows) == N_SAMPLE else ("부분성공" if rows else "실패")
    print(f"\n5개 자동 수집: {result}")
    print("다음: CSV 를 직접 열어 한글 깨짐/컬럼 밀림을 확인하고 KEEP/HOLD/DROP 을 기록하세요.")


if __name__ == "__main__":
    main()
