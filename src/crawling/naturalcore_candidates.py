"""네츄럴코어 공식 목록과 사전 선별 후보로 상세 수집 목록을 작성."""

import argparse
import csv
import re
from pathlib import Path
from urllib.parse import urlsplit

from naturalcore import read_products
from part_a_common import ROOT, validate_url
from part_a_discovery import MANIFEST_COLUMNS

CATALOG = ROOT / "data/interim/part_a/naturalcore_catalog/naturalcore_manifest.csv"


def build_candidates(catalog, reviewed):
    current = read_products(catalog.parent, catalog.name)
    review = read_products(reviewed.parent, reviewed.name)
    missing = review.keys() - current.keys()
    if missing:
        raise ValueError(f"공식 목록에 없는 사전 후보: {', '.join(sorted(missing))}")
    rows = []
    for number, candidate in review.items():
        url = current[number]["url"]
        validate_url("naturalcore", url)
        if f"/{number}/" not in urlsplit(url).path:
            raise ValueError(f"공식 URL과 상품번호 불일치: {number}")
        name = candidate["product_name"]
        stage = "puppy" if re.search(r"퍼피|puppy", name, re.I) else (
            "senior" if re.search(r"시니어|senior", name, re.I) else ""
        )
        rows.append(dict(product_no=number, recipe_id=number, url=url, kind="dry",
                         product_name=name, life_stage=stage, life_stage_evidence=name if stage else ""))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--reviewed", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = build_candidates(args.catalog, args.reviewed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"상세 검토 후보 {len(rows)}개: {args.output}")


if __name__ == "__main__":
    main()
