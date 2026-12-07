"""공식 사이트에서 확보한 상품별 HTML과 라벨을 RAW V3으로 처리."""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from part_a_common import DOMAINS, KOREAN_FIELDS, ROOT, korean_percentages, percent, product, record, save, validate_url

NAMES = {"royalcanin": "Royal Canin", "nowfresh": "NOW FRESH", "naturalcore": "Natural Core"}
FIELDS = {"crude protein": "crude_protein", "crude fat": "crude_fat",
          "crude fiber": "crude_fiber", "ash": "crude_ash", "crude ash": "crude_ash",
          "moisture": "moisture", "calcium": "calcium", "phosphorus": "phosphorus",
          "total carbohydrate": "carbohydrate", "omega-3": "omega3", "omega-6": "omega6"}
EXCLUSIONS = {"wet", "treat", "prescription", "cat", "supplement", "sample", "bundle"}
REQUIRED = {"product_no", "recipe_id", "url", "kind", "html_path"}
LABEL_UNITS = dict.fromkeys(
    ("crude_protein", "crude_fat", "crude_fiber", "crude_ash", "moisture", "calcium",
     "phosphorus", "carbohydrate", "potassium", "sodium", "magnesium", "omega3", "omega6",
     "dha", "epa"), "%"
)
LABEL_UNITS.update(kcal_per_kg="kcal/kg", kcal_per_cup="kcal/cup", vitamin_c="mg/kg", vitamin_e="IU/kg")


def read_manifest(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = REQUIRED - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"목록 필수 열 누락: {', '.join(sorted(missing))}")
        return [{key: (value or "").strip() for key, value in row.items() if key}
                for row in reader]


def local_file(base, name):
    path = (base / name).resolve()
    if not path.is_relative_to(base):
        raise ValueError(f"입력 폴더 밖의 파일: {name}")
    return path


def nowfresh(soup, row, logs):
    paragraph = soup.select_one('p[class*="ingredientDetail_text"]')
    if paragraph:
        for dots in paragraph.select("span.dots"):
            dots.decompose()
        row["ingredients_raw"] = paragraph.get_text(separator="").strip()
    for table in soup.find_all("table"):
        heading = table.find_previous(re.compile(r"^h[2-6]$"))
        if not heading or heading.get_text(" ", strip=True).lower() not in {
            "pet nutrition facts", "guaranteed analysis"
        }:
            continue
        for line in table.find_all("tr"):
            cells = [cell.get_text(" ", strip=True) for cell in line.find_all(["th", "td"])]
            if len(cells) < 2:
                continue
            label = re.fullmatch(r"(.+?)\s*\((min|max)\)", cells[0], re.I)
            value = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%", cells[1])
            if label and value:
                key = label[1].strip("*† ").lower()
                percent(row, logs, FIELDS.get(key), label[1], value[1], label[2].upper(), "official_html")
        if any(item["original_unit"] == "%" for item in logs):
            break
    text = soup.get_text(" ", strip=True)
    if "life_stage" not in row:
        audience = re.search(
            r"Recommended For\s+(Adult Dogs|Senior Dogs|Puppies|All Life Stages)\b", text, re.I
        )
        if audience:
            stages = {"adult dogs": "adult", "senior dogs": "senior",
                      "puppies": "puppy", "all life stages": "all"}
            row["life_stage"] = stages[audience[1].lower()]
            record(row, logs, "life_stage", audience[0], "official_html")
        else:
            stage = re.match(r"(?:(?:Small|Large) Breed )?(Adult|Senior|Puppy)\b", row["product_name"], re.I)
            if stage:
                row["life_stage"] = stage[1].lower()
                record(row, logs, "life_stage", row["product_name"], "official_html")
    direct = re.search(r"([\d,]+(?:\.\d+)?)\s*kcal/kg", text, re.I)
    cup = re.search(r"([\d,]+(?:\.\d+)?)\s*kcal/cup(?:\s*\(([\d.]+)\s*g\))?", text, re.I)
    if direct:
        row["kcal_per_kg"] = float(direct[1].replace(",", ""))
        record(row, logs, "kcal_per_kg", direct[0], "official_html", unit="kcal/kg")
    if cup:
        row["kcal_per_cup"] = float(cup[1].replace(",", ""))
        record(row, logs, "kcal_per_cup", cup[0], "official_html", unit="kcal/cup")
        if not direct and cup[2] and float(cup[2]) > 0:
            row["kcal_per_kg"] = round(row["kcal_per_cup"] / float(cup[2]) * 1000, 2)
            record(row, logs, "kcal_per_kg", cup[0], "calculation", unit="kcal/cup",
                   note="컵당 열량 ÷ 컵당 원문 중량(g) × 1000")
    sizes = re.search(r"Available in\s+(.*?)\s+bag sizes?\b", text, re.I)
    if sizes:
        row["sizes_raw"] = sizes[1]
        pounds = re.search(r"(\d+(?:\.\d+)?)\s*lb", sizes[1])
        if pounds:
            row["weight_g"] = round(float(pounds[1]) * 453.59237, 5)
            record(row, logs, "weight_g", pounds[0], "calculation", unit="lb",
                   note="첫 공식 옵션 × 453.59237")


def royalcanin(soup, row, logs):
    text = soup.get_text(" ", strip=True)
    # 일부 공식 페이지에서는 원료와 등록성분량 제목이 뒤바뀌어 있다.
    swapped = re.search(
        r"사용한 원료의 명칭\s*((?:조?단백질?|조지방)\s*\d[^※]*?)"
        r"등록\s*성분량\s*(.+?)(?=※|급여\s*가이드|$)", text, re.S
    )
    if swapped:
        text = (text[:swapped.start()] + "사용한 원료의 명칭 " + swapped[2]
                + " 등록성분량 " + swapped[1] + text[swapped.end():])
    ingredients = re.search(
        r"사용한 원료의 명칭\s*[:：]?\s*(.*?)\s*(?=※|등록\s*성분량|ADDITIVES\s*\(|"
        r"ANALYTICAL CONSTITUENTS|급여\s*가이드|FEEDING INSTRUCTIONS|$)", text, re.S | re.I
    )
    if ingredients:
        row["ingredients_raw"] = ingredients[1].strip()
    fields = {**KOREAN_FIELDS, "단백질": "crude_protein", "지방": "crude_fat", "NFE": "carbohydrate"}
    labels = "|".join(sorted(fields, key=len, reverse=True))
    for section in re.finditer(r"등록\s*성분량\s*(.*?)(?=※|급여\s*가이드|사용한 원료|등록\s*성분량|RSA|$)", text, re.S):
        for label, value, bound in re.findall(
            rf"(?<![가-힣])({labels})\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%\s*(이상|이하)?", section[1]
        ):
            percent(row, logs, fields[label], label, value, {"이상": "MIN", "이하": "MAX", "": ""}[bound], "official_html")
    if analytical := re.search(
        r"ANALYTICAL CONSTITU[EA]NTS\s*:\s*(.*?)(?=RSA|FEEDING INSTRUCTIONS|급여\s*가이드|$)", text, re.S | re.I
    ):
        fields = {"crude ash": "crude_ash", "crude fibre": "crude_fiber",
                  "crude fibres": "crude_fiber", "crude fiber": "crude_fiber",
                  "crude fibers": "crude_fiber", "crude protein": "crude_protein",
                  "crude fat": "crude_fat", "moisture": "moisture",
                  "protein": "crude_protein", "fat content": "crude_fat"}
        labels = "|".join(sorted(fields, key=len, reverse=True))
        for label, value in re.findall(rf"\b({labels})\s*:\s*(\d+(?:\.\d+)?)\s*%", analytical[1], re.I):
            percent(row, logs, fields.get(label.lower()), label, value, "", "official_html")


def naturalcore(soup, row, logs):
    for table in soup.select("table"):
        if not table.caption or table.caption.get_text(strip=True) not in {"보증성분", "등록성분량"}:
            continue
        headers = table.select("th")
        values = table.select("td")
        if headers and len(headers) == len(values):
            text = ", ".join(f"{key.get_text(strip=True)} {value.get_text(strip=True)}"
                             for key, value in zip(headers, values, strict=True))
            korean_percentages(row, logs, text, "official_html")
            break
    ingredients = re.search(
        r"(?:사용한 원료의 명칭|사용한 원료의 전성분 표시)\s*[:：]?\s*(.*?)"
        r"(?=등록성분량|보증성분|권장연령|급여방법)", soup.get_text(" ", strip=True)
    )
    if ingredients:
        row["ingredients_raw"] = ingredients[1].strip()
    weight = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g)\s*$", row["product_name"], re.I)
    price = re.search(r"판매가\s*[:：]?\s*([\d,]+)\s*원", soup.get_text(" ", strip=True))
    if weight:
        row["weight_g"] = float(weight[1]) * (1000 if weight[2].lower() == "kg" else 1)
        record(row, logs, "weight_g", weight[0], "official_html", unit=weight[2])
    if price and row.get("weight_g") and row.pop("_same_price_option"):
        row["price"] = int(price[1].replace(",", ""))
        row["price_per_100g"] = round(row["price"] / row["weight_g"] * 100, 2)
        record(row, logs, "price", price[0], "official_html", unit="KRW")
        record(row, logs, "price_per_100g", f"{row['price']} / {row['weight_g']}", "calculation",
               unit="KRW/100g")
    row.pop("_same_price_option", None)


def detail_images(soup, url):
    found = set()
    for image in soup.select("img"):
        for attr in ("ec-data-src", "data-src", "data-original", "src"):
            value = (image.get(attr) or "").strip()
            if value and not value.lower().startswith("data:"):
                break
        else:
            continue
        candidate = urljoin(url, value)
        address = urlsplit(candidate)
        if address.scheme == "https" and address.netloc in {"naturalcore.co.kr", "shop-phinf.pstatic.net"} and (
            "se-image-resource" in image.get("class", []) or "/detail/dog/feed/" in address.path
            or address.netloc == "shop-phinf.pstatic.net"
        ) and candidate not in found:
            found.add(candidate)
            yield candidate


PARSERS = {"royalcanin": royalcanin, "nowfresh": nowfresh, "naturalcore": naturalcore}


def reviewed_nutrition(path, row, logs):
    items = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(items, list):
        raise ValueError("대조된 영양성분 JSON은 항목 배열이어야 합니다.")
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("대조된 영양성분 항목은 객체여야 합니다.")
        field, unit, condition = (item.get(key) for key in ("field", "unit", "condition"))
        if field not in LABEL_UNITS or unit != LABEL_UNITS[field] or condition not in {"", "MIN", "MAX"}:
            raise ValueError(f"원본 대조 영양성분의 필드·단위·조건 오류: {field}")
        if not item.get("original") or item.get("value") is None:
            raise ValueError(f"원본 대조 영양성분의 원본 및 수치 누락: {field}")
        value = float(item["value"])
        if not 0 <= value < float("inf") or (unit == "%" and value > 100):
            raise ValueError(f"원본 대조 영양성분의 수치 범위 오류: {field}")
        if field in row:
            continue
        row[field] = value
        record(row, logs, field, item["original"], "image_review", unit=unit,
               condition=condition, basis=item.get("basis") or "Unknown", note=path.name)


def parse_item(brand, item, directory, logs, ocr=None, fetch=None, *, cached=False, nowfresh_locale="en-us"):
    validate_url(brand, item["url"], nowfresh_locale=nowfresh_locale)
    if item["html_path"]:
        html = local_file(directory, item["html_path"]).read_text(encoding="utf-8-sig")
    else:
        digest = hashlib.sha256(item["url"].encode()).hexdigest()
        cache = ROOT / ".cache_html" / brand
        cache.mkdir(parents=True, exist_ok=True)
        path = cache / f"{digest}.html"
        if path.exists() or cached:
            html = path.read_text(encoding="utf-8")
        else:
            html = fetch(item["url"])
            with path.open("x", encoding="utf-8") as handle:
                handle.write(html)
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    name = item.get("product_name") or (heading.get_text(" ", strip=True) if heading else "")
    if not name:
        raise ValueError("공식 상품명 누락")
    row = product(f"{brand}_{item['product_no']}", DOMAINS[brand], NAMES[brand], name, item["url"])
    description = soup.select_one('meta[property="og:description"][content]')
    if description and description["content"].strip():
        row["description"] = description["content"].strip()
    if brand == "naturalcore":
        row["_same_price_option"] = item.get("price_option_verified") == "yes"
    stage = item.get("life_stage")
    if stage in {"puppy", "adult", "senior", "all"} and item.get("life_stage_evidence"):
        row["life_stage"] = stage
        record(row, logs, "life_stage", item["life_stage_evidence"], "official_metadata")
    PARSERS[brand](soup, row, logs)
    image = None
    if brand == "naturalcore":
        candidates = list(detail_images(soup, item["url"]))
        for candidate in candidates:
            record(row, logs, "__image_candidate__", candidate, "official_html", verified=False)
        if item.get("image_path"):
            image = local_file(directory, item["image_path"])
        elif item.get("image_url") and ocr and fetch:
            from part_a_ocr import download_image

            if item["image_url"] not in candidates:
                raise ValueError("지정한 이미지가 해당 상품의 상세 이미지 후보에 없습니다.")
            image = download_image(item["image_url"], ROOT / ".cache_images" / brand)
    if image and ocr:
        text = ocr.read(image, item.get("ingredient_crop", ""), item.get("ocr_lang") or "korean")
        record(row, logs, "ingredients_raw", text, "paddleocr", verified=False,
               note="라벨 원문 대조 필요")
        if item.get("nutrition_crop"):
            text = ocr.read(image, item["nutrition_crop"], "korean")
            record(row, logs, "__nutrition_ocr__", text, "paddleocr", verified=False,
                   note="표의 열, 단위 및 이상/이하 조건을 원본 대조한 후 반영")
    reviewed = item.get("ingredients_verified_path")
    if reviewed:
        row["ingredients_raw"] = local_file(directory, reviewed).read_text(encoding="utf-8-sig").strip()
    if item.get("nutrition_verified_path"):
        reviewed_nutrition(local_file(directory, item["nutrition_verified_path"]), row, logs)
    if not row.get("ingredients_raw"):
        raise ValueError("HTML 또는 원본 대조가 완료된 원재료 누락")
    record(row, logs, "ingredients_raw", reviewed or item["html_path"] or item["url"],
           "image_review" if reviewed else "official_html")
    return row


def collect(brand, manifest, ocr=None, fetch=None, *, cached=False, nowfresh_locale="en-us"):
    from part_a_fetch import AccessStopped
    from requests import RequestException

    rows, logs, recipes, ids = [], [], set(), set()
    for item in read_manifest(manifest):
        key = {"product_id": f"{brand}_{item['product_no']}"}
        kind = item["kind"]
        if kind in EXCLUSIONS:
            record(key, logs, "__excluded__", kind, "catalog", note=item["url"])
            continue
        if kind != "dry" or not item["recipe_id"] or not item["product_no"] or (
            not item["html_path"] and fetch is None and not cached
        ):
            record(key, logs, "__error__", kind, "catalog", verified=False,
                   note="건식 주식 판정, 상품번호, 레시피 ID 또는 HTML 경로 누락")
            continue
        if item["recipe_id"] in recipes or item["product_no"] in ids:
            record(key, logs, "__duplicate__", item["recipe_id"], "catalog", note=item["url"])
            continue
        fields = []
        try:
            row = parse_item(brand, item, manifest.parent.resolve(), fields, ocr, fetch,
                             cached=cached, nowfresh_locale=nowfresh_locale)
        except AccessStopped as error:
            record(key, logs, "__error__", item["url"], "catalog", verified=False, note=str(error))
            break
        except (OSError, ValueError, RuntimeError, RequestException) as error:
            record(key, logs, "__error__", item["url"], "catalog", verified=False, note=str(error))
        else:
            rows.append(row)
            recipes.add(item["recipe_id"])
            ids.add(item["product_no"])
        logs.extend(fields)
    return rows, logs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brand", choices=DOMAINS)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output-dir", default=ROOT / "data/interim/part_a/catalog", type=Path)
    parser.add_argument("--ocr", action="store_true", help="네츄럴코어 이미지 PaddleOCR 실행")
    source_mode = parser.add_mutually_exclusive_group()
    source_mode.add_argument("--fetch", action="store_true", help="검토한 목록의 누락 HTML을 공식 사이트에서 요청")
    source_mode.add_argument("--cached", action="store_true", help="누락 HTML을 로컬 URL 캐시에서만 읽기")
    parser.add_argument("--chromium", action="store_true", help="네츄럴코어 Playwright 요청 컨텍스트 사용")
    parser.add_argument("--nowfresh-locale", choices=("en", "en-us"), default="en-us")
    args = parser.parse_args()
    if args.ocr and args.brand != "naturalcore":
        parser.error("--ocr는 네츄럴코어에만 적용됩니다.")
    if args.chromium and (not args.fetch or args.brand != "naturalcore"):
        parser.error("--chromium은 네츄럴코어 --fetch와 함께 사용합니다.")
    ocr = None
    if args.ocr:
        from part_a_ocr import LabelOCR
        ocr = LabelOCR()
    if args.fetch:
        from part_a_fetch import AccessStopped, fetcher
        from requests import RequestException

        if args.brand == "royalcanin":
            parser.error("로얄캐닌은 승인된 로컬 HTML만 처리합니다.")
        try:
            with fetcher(args.brand, chromium=args.chromium, nowfresh_locale=args.nowfresh_locale) as fetch:
                rows, logs = collect(args.brand, args.manifest, ocr, fetch,
                                     nowfresh_locale=args.nowfresh_locale)
        except (RequestException, AccessStopped) as error:
            rows, logs = [], []
            record({"product_id": ""}, logs, "__error__", "", "policy_review",
                   verified=False, note=str(error))
    else:
        rows, logs = collect(args.brand, args.manifest, ocr, cached=args.cached,
                             nowfresh_locale=args.nowfresh_locale)
    for path in save(args.brand, rows, logs, args.output_dir, allow_empty=True,
                     scope="상품 목록과 제공된 공식 상세 자료 처리"):
        print(path)
    print(f"저장 {len(rows)}개, 추출 실패 {sum(log['field_name'] == '__error__' for log in logs)}개")


if __name__ == "__main__":
    main()
