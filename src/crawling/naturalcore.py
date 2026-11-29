"""네츄럴코어 후보 목록과 첨부 HTML·OCR·이미지의 로컬 재검증."""

import csv
import json
import re

from bs4 import BeautifulSoup
from PIL import Image, ImageChops

from part_a_common import ROOT, korean_percentages, notebook_output, percent, product, record, run

BRAND = "naturalcore"
SOURCE = "naturalcore_paddleocr_test.ipynb"
POLICY = ("robots.txt에서 공개 상품 경로를 확인했으며 이용약관 제24조의 자료 재사용 범위를 "
          "확인하기 전까지 첨부 테스트 자료를 사용. https://naturalcore.co.kr/member/agreement.html")
REVIEW_FILE = ROOT / "data/reference/naturalcore_label_review.json"
NUTRIENTS = ("crude_protein", "crude_fat", "calcium", "phosphorus", "crude_ash",
             "crude_fiber", "moisture", "omega6", "omega3")


def read_products(source_dir, filename):
    with (source_dir / filename).open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    products = {row["product_no"]: row for row in rows}
    if len(products) != len(rows):
        raise ValueError(f"중복 상품 번호: {filename}")
    return products


def verify_crop(source_dir, crop):
    original, label, fractions = crop
    with Image.open(source_dir / original) as image, Image.open(source_dir / label) as expected:
        scales = (image.width, image.height, image.width, image.height)
        box = tuple(int(scale * fraction) for scale, fraction in zip(scales, fractions, strict=True))
        actual = image.crop(box).convert("RGB")
        if actual.size != expected.size or ImageChops.difference(actual, expected.convert("RGB")).getbbox():
            raise ValueError(f"원본과 저장 크롭 불일치: {label}")


def parse_nutrition(source_dir, row, logs, key):
    if key == "97":
        soup = BeautifulSoup(notebook_output(source_dir, SOURCE, 91), "html.parser")
        table = next((item for item in soup.select("table.table")
                      if item.caption and item.caption.get_text(strip=True) == "보증성분"), None)
        if table is None:
            raise ValueError("97번 보증성분 표 누락")
        values = zip(table.select("th"), table.select("td"), strict=True)
        text = ", ".join(f"{name.get_text(strip=True)} {value.get_text(strip=True)}"
                         for name, value in values)
        korean_percentages(row, logs, text, "notebook_saved_html")
        if sum(field in row for field in NUTRIENTS) != 7:
            raise ValueError("97번 보증성분 7개 필요")
    if key == "977":
        text = notebook_output(source_dir, SOURCE, 66)
        matches = re.findall(r"^(\w+): (\d+(?:\.\d+)?)% (이상|이하)$", text, re.M)
        if tuple(field for field, _, _ in matches) != NUTRIENTS:
            raise ValueError("977번 보증성분 9개 필요")
        for field, value, condition in matches:
            percent(row, logs, field, field, value, {"이상": "MIN", "이하": "MAX"}[condition],
                    "saved_ocr_and_label_review")


def collect(source_dir):
    products = read_products(source_dir, "naturalcore_product_list.csv")
    candidates = read_products(source_dir, "naturalcore_target_products.csv")
    if any(products.get(key) != row for key, row in candidates.items()):
        raise ValueError("후보와 전체 목록의 상품 정보가 일치하지 않습니다.")
    reviews = json.loads(REVIEW_FILE.read_text(encoding="utf-8"))
    rows, logs = [], []
    for key, review in reviews.items():
        item = candidates[key]
        for crop in review["crops"]:
            verify_crop(source_dir, crop)
        row = product(f"naturalcore_{key}", "naturalcore.co.kr", "Natural Core",
                      item["product_name"], item["url"],
                      ingredients_raw=review["ingredients_raw"], **review["label_fields"])
        ocr = notebook_output(source_dir, SOURCE, review["ocr_cell"])
        record(row, logs, "ingredients_raw", ocr, "saved_ocr",
               note="첨부 라벨 대조 전 OCR 출력", verified=False)
        record(row, logs, "ingredients_raw", review["ingredients_raw"], "image_manual",
               note=f"{review['label']} 원문 전사. 줄바꿈을 공백으로 결합.")
        for field, value in review["label_fields"].items():
            record(row, logs, field, value, "image_manual", note=review["label"],
                   unit="kcal/kg" if field == "kcal_per_kg" else "")
        parse_nutrition(source_dir, row, logs, key)
        if key == "977":
            metadata = notebook_output(source_dir, SOURCE, 61)
            price = int(re.search(r"판매가: (\d+)", metadata)[1])
            weight = float(re.search(r"용량\(g\): (\d+(?:\.\d+)?)", metadata)[1])
            if price != int(item["price"]) or weight <= 0:
                raise ValueError("977번 옵션 가격 또는 중량 불일치")
            row.update(price=price, weight_g=weight, price_per_100g=round(price / weight * 100, 2))
            record(row, logs, "price", price, "notebook_saved_html", unit="KRW", note="2 kg 옵션")
            record(row, logs, "weight_g", weight, "notebook_saved_html", unit="g")
            record(row, logs, "price_per_100g", f"{price} KRW / {weight} g", "calculation",
                   unit="KRW/100g")
        rows.append(row)
    for key in sorted(candidates.keys() - reviews.keys(), key=int):
        record({"product_id": f"naturalcore_{key}"}, logs, "__scope__",
               candidates[key]["product_name"], "candidate_csv", verified=False,
               note="후보. 공식 상세, 품목 범위, 중복 및 원재료 미검증.")
    record({"product_id": ""}, logs, "__policy__", "", "policy_review",
           verified=False, note=POLICY)
    return rows, logs


if __name__ == "__main__":
    run(BRAND, collect)
