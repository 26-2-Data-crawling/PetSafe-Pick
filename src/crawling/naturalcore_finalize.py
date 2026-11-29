"""대조된 원재료와 보증성분을 합쳐 네츄럴코어 RAW를 생성."""

import argparse
import json
from pathlib import Path

from naturalcore_nutrition_review import load_rows
from part_a_common import ROOT, product, record, save

CATALOG = ROOT / "data/interim/part_a/naturalcore_catalog"
REFERENCE = ROOT / "data/reference"
NUMERIC_FIELDS = {
    "weight_g", "crude_protein", "crude_fat", "crude_fiber", "crude_ash", "moisture",
    "calcium", "phosphorus", "kcal_per_kg", "carbohydrate", "potassium", "sodium", "magnesium",
    "omega3", "omega6", "dha", "epa", "vitamin_c", "vitamin_e", "kcal_per_cup", "price", "price_per_100g",
}


def assemble(candidates, html_logs, nutrition_logs, match_audit, new_reviews, saved_reviews,
             image_audit, profiles):
    matched = {row["product_id"]: row["url"] for row in match_audit
               if row["status"] in {"identical_bytes", "identical_pixels"}}
    rows, logs, pending = [], [], []
    recipes = set()
    for candidate in candidates:
        number = candidate["product_no"]
        key = f"naturalcore_{number}"
        recipe = candidate["recipe_id"]
        if candidate["kind"] != "dry" or recipe in recipes:
            continue
        review = new_reviews.get(key)
        if review and key in profiles:
            evidence = image_audit[profiles[key]["image_index"] - 1]
            if evidence["product_id"] != key or not evidence["official_sha256"]:
                raise ValueError(f"원재료와 공식 라벨 연결 실패: {key}")
            ingredients, label = review.strip(), evidence["url"]
        elif key in matched and number in saved_reviews:
            ingredients, label = saved_reviews[number]["ingredients_raw"].strip(), matched[key]
        else:
            pending.append(key)
            continue
        if not ingredients:
            pending.append(key)
            continue
        row = product(key, "naturalcore.co.kr", "Natural Core", candidate["product_name"],
                      candidate["url"], ingredients_raw=ingredients)
        recipes.add(recipe)
        for entry in [*html_logs, *nutrition_logs]:
            if entry["product_id"] != key or entry["field_name"] in {"__error__", "__image_candidate__"}:
                continue
            field, value = entry["field_name"], entry["normalized_value"]
            if value and entry["verified"].lower() == "true":
                if field in NUMERIC_FIELDS:
                    row.setdefault(field, float(value))
                elif field in {"life_stage", "description", "sizes_raw"}:
                    row.setdefault(field, value)
            logs.append(entry)
        if key in matched and number in saved_reviews:
            for field, value in saved_reviews[number]["label_fields"].items():
                if field not in row:
                    row[field] = value
                    record(row, logs, field, value, "image_review", note=label,
                           unit="kcal/kg" if field == "kcal_per_kg" else "")
        record(row, logs, "ingredients_raw", label, "image_review",
               note="공식 라벨 수동 대조 원문")
        rows.append(row)
    return rows, logs, pending


def record_catalog_scope(catalog, candidates, scope, logs):
    by_id = {row["product_no"]: row for row in catalog}
    assessed = set()
    details = {row["product_no"] for row in candidates}
    for reason, ids in scope["excluded"].items():
        for number in ids:
            if number in assessed or number in details:
                raise ValueError(f"수집 범위 중복: {number}")
            assessed.add(number)
            record({"product_id": f"naturalcore_{number}"}, logs, "__excluded__",
                   by_id[number]["url"], "catalog_scope", note=reason)
    for representative, ids in scope["variants"].items():
        if representative not in details:
            raise ValueError(f"대표 상품이 상세 수집 후보에 없습니다: {representative}")
        for number in ids:
            if number in assessed or number in details:
                raise ValueError(f"수집 범위 중복: {number}")
            assessed.add(number)
            record({"product_id": f"naturalcore_{number}"}, logs, "__duplicate__",
                   by_id[number]["url"], "catalog_scope", verified=False,
                   note=f"공식 목록의 레시피명·용량·입자 옵션 기준 대표 {representative}; 이 변형 상세 라벨 미검증")
    if assessed | details != set(by_id):
        raise ValueError(f"공식 목록 범위 미검토: {sorted(set(by_id) - assessed - details)}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=CATALOG)
    parser.add_argument("--reviews", type=Path, required=True)
    parser.add_argument("--unavailable", type=Path, help="원재료를 확인할 수 없는 상품 및 검토 근거 JSON")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/raw")
    args = parser.parse_args()
    root = args.directory
    candidates = load_rows(root / "naturalcore_reviewed_candidates.csv")
    rows, logs, pending = assemble(
        candidates,
        load_rows(root / "naturalcore_collection_log.csv"),
        load_rows(root / "naturalcore_nutrition_review_log.csv"),
        load_rows(root / "naturalcore_label_audit.csv"),
        read_json(args.reviews), read_json(REFERENCE / "naturalcore_label_review.json"),
        load_rows(root / "naturalcore_ingredient_images.csv"),
        read_json(REFERENCE / "naturalcore_ingredient_crops.json"),
    )
    unavailable = read_json(args.unavailable) if args.unavailable else {}
    missing = [key for key in pending if not unavailable.get(key)]
    if missing:
        parser.exit(1, f"원재료 대조 대기 {len(missing)}개: {', '.join(missing)}\n")
    for key in pending:
        record({"product_id": key}, logs, "__error__", "", "image_review",
               verified=False, note=unavailable[key])
    record_catalog_scope(load_rows(root / "naturalcore_manifest.csv"), candidates,
                         read_json(REFERENCE / "naturalcore_catalog_scope.json"), logs)
    for path in save("naturalcore", rows, logs, args.output_dir, scope="공식 라벨 및 HTML 검증"):
        print(path)


if __name__ == "__main__":
    main()
