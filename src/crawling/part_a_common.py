"""A 파트의 로컬 사전 자료 검증 및 RAW 저장."""

import argparse
import csv
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
DOMAINS = {"royalcanin": "www.royalcanin.com", "nowfresh": "nowfresh.com",
           "naturalcore": "naturalcore.co.kr"}
LOCALES = {"royalcanin": "/kr/", "nowfresh": "/en-us/", "naturalcore": "/product/"}
LOG_COLUMNS = (
    "product_id field_name original_value normalized_value original_unit "
    "condition nutrition_basis extraction_method verified note"
).split()
KOREAN_FIELDS = dict(zip(
    ("조단백질", "조단백", "조지방", "칼슘", "인", "조섬유", "조회분", "수분", "오메가3", "오메가6"),
    ("crude_protein", "crude_protein", "crude_fat", "calcium", "phosphorus",
     "crude_fiber", "crude_ash", "moisture", "omega3", "omega6"),
))


def notebook_output(directory, filename, cell):
    notebook = json.loads((directory / filename).read_text(encoding="utf-8-sig"))
    return "".join(
        "".join(output.get("text", []))
        for output in notebook["cells"][cell - 1]["outputs"]
    ).strip()


def validate_url(brand, address, *, nowfresh_locale="en-us"):
    url = urlsplit(address)
    prefix = f"/{nowfresh_locale}/" if brand == "nowfresh" else LOCALES[brand]
    if url.scheme != "https" or url.netloc != DOMAINS[brand] or not url.path.startswith(prefix):
        raise ValueError("공식 도메인 또는 국가 경로가 일치하지 않습니다.")


def product(key, source, brand, name, url, **fields):
    return dict(product_id=key, source=source, brand=brand, product_name=name,
                url=url, food_type="dry", **fields)


def record(row, logs, field, original, method, *, condition="", unit="", verified=True,
           note="", basis=""):
    logs.append(dict(
        product_id=row["product_id"], field_name=field, original_value=original,
        normalized_value=row.get(field), original_unit=unit, condition=condition,
        nutrition_basis=basis, extraction_method=method, verified=verified, note=note,
    ))


def percent(row, logs, field, label, value, condition, method):
    if field:
        row[field] = float(value)
    record(row, logs, field or label, f"{label} {value}%", method,
           unit="%", condition=condition, basis="Unknown", verified=bool(field),
           note="" if field else "RAW 대응 항목 또는 보증성분 정의 미확인")


def korean_percentages(row, logs, text, method):
    labels = "|".join(KOREAN_FIELDS)
    for label, value, condition in re.findall(
        rf"(?<![가-힣])({labels})\s*(\d+(?:\.\d+)?)\s*%\s*(이상|이하)", text
    ):
        percent(row, logs, KOREAN_FIELDS[label], label, value,
                {"이상": "MIN", "이하": "MAX"}[condition], method)


def validate(rows, *, allow_empty=False):
    columns = re.findall(
        r'^    "(\w+)",?$', (ROOT / "docs/raw_schema.txt").read_text(encoding="utf-8"), re.M
    )
    if len(columns) != 33 or len(set(columns)) != 33:
        raise ValueError("RAW 스키마에 고유 컬럼 33개가 필요합니다.")
    if (not rows and not allow_empty) or len({row["product_id"] for row in rows}) != len(rows):
        raise ValueError("빈 결과 또는 중복 상품 ID")
    required = {"product_id", "source", "brand", "product_name", "url", "food_type", "ingredients_raw"}
    for row in rows:
        missing = {field for field in required if not row.get(field)}
        if missing or row["food_type"] != "dry" or set(row) - set(columns):
            raise ValueError(f"{row['product_id']}: 필수 정보 또는 스키마 오류 {missing}")
        for field in [*columns[12:], "weight_g"]:
            value = row.get(field)
            if value is not None and (not math.isfinite(float(value)) or float(value) < 0):
                raise ValueError(f"{row['product_id']}: 잘못된 수치 {field}={value}")
    return columns


def save(brand, rows, logs, output_dir, *, allow_empty=False, scope="저장된 사전 자료 재처리"):
    columns = validate(rows, allow_empty=allow_empty)
    timestamp = datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")
    export_rows = [dict(row, collected_at=timestamp) for row in rows]
    log_rows = list(logs)
    for row in rows:
        missing = ", ".join(field for field in columns if row.get(field) in (None, "") and field != "collected_at")
        record(row, log_rows, "__missing__", "", "validation", verified=False, note=missing)
        record(row, log_rows, "__scope__", "", "offline", verified=False,
               note=f"{scope}. collected_at은 RAW 추출 시각.")
    jobs = [
        (output_dir / f"{brand}_raw.csv", columns, export_rows),
        (output_dir / f"{brand}_collection_log.csv", LOG_COLUMNS, log_rows),
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(path.exists() for path, _, _ in jobs):
        raise FileExistsError("기존 CSV 보호를 위해 비어 있는 출력 위치를 지정하세요.")
    for path, fields, data in jobs:
        with path.open("x", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fields)
            writer.writeheader()
            writer.writerows(data)
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != fields or len(list(reader)) != len(data):
                raise ValueError(f"CSV 재검증 실패: {path}")
    return [path for path, _, _ in jobs]


def run(brand, collect):
    parser = argparse.ArgumentParser(description=f"{brand} 로컬 대표 제품 RAW 재현")
    parser.add_argument("--source-dir", type=Path, required=True, help="첨부 테스트 자료가 있는 폴더")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/interim/part_a")
    options = parser.parse_args()
    rows, logs = collect(options.source_dir)
    for path in save(brand, rows, logs, options.output_dir):
        print(path)
