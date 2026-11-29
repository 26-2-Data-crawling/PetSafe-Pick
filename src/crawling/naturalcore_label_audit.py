"""네츄럴코어의 현재 상세 이미지와 사전 테스트 원본을 대조."""

import argparse
import csv
import hashlib
from pathlib import Path

import requests
from PIL import Image, ImageChops

from part_a_common import ROOT
from part_a_fetch import AccessStopped
from part_a_ocr import download_image

ORIGINALS = {
    "naturalcore_97": "naturalcore_auto_test_05.jpg",
    "naturalcore_15": "naturalcore_test_02.jpg",
    "naturalcore_977": "naturalcore_auto_test_01.jpg",
    "naturalcore_1167": "naturalcore_test_04.jpg",
    "naturalcore_1486": "naturalcore_test_03.jpg",
}
COMMON_IMAGES = {"sc_3.jpg", "detail_common_logo.jpg"}
FIELDS = ("product_id", "url", "original_file", "official_sha256", "original_sha256",
          "width", "height", "status", "note")


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def compare(downloaded, original):
    current_hash, original_hash = sha256(downloaded), sha256(original)
    if current_hash == original_hash:
        return "identical_bytes", original_hash
    with Image.open(downloaded) as current, Image.open(original) as expected:
        if current.size == expected.size and not ImageChops.difference(
            current.convert("RGB"), expected.convert("RGB")
        ).getbbox():
            return "identical_pixels", original_hash
    return "different_image", original_hash


def audit(log_path, originals, *, all_images=False, missing_nutrition=False, common_only=False):
    with log_path.open(encoding="utf-8-sig", newline="") as handle:
        candidates = list(csv.DictReader(handle))
    cache = ROOT / ".cache_images/naturalcore"
    policies = {}
    seen_common = set()
    covered = {row["product_id"] for row in candidates if row["field_name"] == "crude_protein"
               and row["extraction_method"] == "official_html"}
    for row in candidates:
        if row["field_name"] != "__image_candidate__":
            continue
        key, url = row["product_id"], row["original_value"]
        if missing_nutrition and key in covered:
            continue
        common = url.rsplit("/", 1)[-1] in COMMON_IMAGES
        if common_only:
            if not common or url in seen_common:
                continue
            seen_common.add(url)
        elif common or (key not in ORIGINALS and not all_images):
            continue
        original = originals / ORIGINALS[key] if key in ORIGINALS and not common else None
        review = {"product_id": key, "url": url, "original_file": original.name if original else ""}
        try:
            downloaded = download_image(url, cache, policies=policies)
            with Image.open(downloaded) as image:
                review.update(width=image.width, height=image.height)
            review.update(official_sha256=sha256(downloaded), status="pending_visual_review")
            if original:
                review["status"], review["original_sha256"] = compare(downloaded, original)
        except AccessStopped as error:
            yield dict(review, status="access_stopped", note=str(error))
            return
        except (OSError, ValueError, requests.RequestException) as error:
            review.update(status="failed", note=str(error))
        yield review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection-log", required=True, type=Path)
    parser.add_argument("--original-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--all-images", action="store_true", help="사전 원본이 없는 라벨도 로컬에 확보")
    parser.add_argument("--missing-nutrition", action="store_true", help="HTML 보증성분이 없는 제품만 확인")
    parser.add_argument("--common-only", action="store_true", help="공통 이미지도 성분표가 있는지 별도 확인")
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in audit(args.collection_log, args.original_dir,
                         all_images=args.all_images or args.missing_nutrition,
                         missing_nutrition=args.missing_nutrition, common_only=args.common_only):
            writer.writerow(row)
            handle.flush()
            print(row["product_id"], row["status"], flush=True)


if __name__ == "__main__":
    main()
