"""캐시된 공식 네츄럴코어 라벨에서 보증성분 OCR 대조 자료를 생성."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from part_a_common import LOG_COLUMNS, ROOT, record
from part_a_ocr import LabelOCR

CACHE = ROOT / ".cache_images/naturalcore"
OUTPUT = ROOT / ".cache_ocr/naturalcore_nutrition"


def load_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def image_path(url):
    return CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".img")


def preview(rows, output):
    """원본 전체를 축소하고 세로 위치를 표시해 라벨의 위치를 찾는다."""
    for index, row in enumerate(rows, 1):
        path = image_path(row["url"])
        if not path.is_file():
            continue
        with Image.open(path) as source:
            scale = min(280 / source.width, 2100 / source.height, 1)
            image = source.resize((round(source.width * scale), round(source.height * scale)))
            canvas = Image.new("RGB", (image.width + 48, image.height + 25), "white")
            canvas.paste(image, (0, 25))
            draw = ImageDraw.Draw(canvas)
            draw.text((3, 5), f'{index:02} {row["product_id"]}', fill="black")
            for fraction in range(0, 100, 5):
                y = 25 + round(image.height * fraction / 100)
                draw.line((image.width, y, image.width + 8, y), fill="black")
                draw.text((image.width + 10, y), str(fraction), fill="black")
            canvas.save(output / f'{index:02}_{row["product_id"]}_preview.jpg', quality=88)


def sheets(rows, output):
    tiles = []
    for index, row in enumerate(rows, 1):
        path = image_path(row["url"])
        if not path.is_file():
            continue
        with Image.open(path) as source:
            panel = source.crop((0, round(source.height * .65), source.width, source.height))
            panel = ImageOps.contain(panel.convert("RGB"), (192, 1050))
        tile = Image.new("RGB", (222, panel.height + 25), "white")
        tile.paste(panel, (0, 25))
        draw = ImageDraw.Draw(tile)
        draw.text((3, 5), f'{index:02} {row["product_id"]}', fill="black")
        for percent in range(65, 100, 5):
            y = 25 + round(panel.height * (percent - 65) / 35)
            draw.line((panel.width, y, panel.width + 4, y), fill="black")
            draw.text((panel.width + 6, y), str(percent), fill="black")
        tiles.append(tile)
    for start in range(0, len(tiles), 6):
        batch = tiles[start:start + 6]
        sheet = Image.new("RGB", (222 * len(batch), max(tile.height for tile in batch)), "white")
        for column, tile in enumerate(batch):
            sheet.paste(tile, (222 * column, 0))
        sheet.save(output / f"ingredients_sheet_{start // 6 + 1:02}.jpg", quality=90)


def ocr_crops(rows, profiles, output, *, crop_only=False, field="nutrition"):
    engine = None if crop_only else LabelOCR()
    for key, profile in profiles.items():
        row = rows[profile["image_index"] - 1]
        if row["product_id"] != key:
            raise ValueError(f"이미지 인덱스와 제품 ID 불일치: {key}")
        path = image_path(row["url"])
        crop = profile["crop"]
        with Image.open(path) as image:
            coordinates = tuple(round(edge * span) for edge, span in zip(
                crop, (image.width, image.height, image.width, image.height), strict=True))
            cropped = image.crop(coordinates).convert("RGB")
            cropped.save(output / f"{key}_{field}.png")
        if engine is None:
            continue
        text = engine.read(path, ",".join(map(str, crop)), profile.get("language", "korean"))
        (output / f"{key}_ocr.txt").write_text(text + "\n", encoding="utf-8")
        print(key, len(text), flush=True)


def write_review_log(rows, profiles, reviews, path):
    logs = []
    for key, review in reviews.items():
        item = {"product_id": key}
        if review.get("missing"):
            urls = [row["url"] for row in rows if row["product_id"] == key and row["official_sha256"]]
            record(item, logs, "__review__", " | ".join(urls), "image_review",
                   verified=False, note=review["note"])
            continue
        selected = rows[profiles[key]["image_index"] - 1]
        if selected["product_id"] != key:
            raise ValueError(f"검증 라벨과 제품 ID 불일치: {key}")
        url = selected["url"]
        for condition in ("min", "max"):
            for field, value in review.get(condition, {}).items():
                item[field] = float(value)
                original = f"{value}% {'이상' if condition == 'min' else '이하'}"
                record(item, logs, field, original, "image_review", condition=condition.upper(),
                       unit="%", basis="Unknown", note=url)
        if energy := review.get("energy"):
            item["kcal_per_kg"] = energy["value"]
            record(item, logs, "kcal_per_kg", energy["original"], "image_review",
                   unit=energy["unit"], basis="Unknown", note=url)
        if note := review.get("note"):
            record(item, logs, "__review__", "", "image_review", verified=False,
                   note=f"{note} {url}")
    with path.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, LOG_COLUMNS)
        writer.writeheader()
        writer.writerows(logs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", required=True, type=Path)
    parser.add_argument("--profiles", type=Path, help="제품별 이미지 인덱스 및 상대 크롭 좌표 JSON")
    parser.add_argument("--product", action="append", help="지정한 제품의 크롭만 다시 생성")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--crop-only", action="store_true", help="OCR 없이 대조용 크롭 저장")
    parser.add_argument("--field", choices=("nutrition", "ingredients"), default="nutrition")
    parser.add_argument("--sheets", action="store_true", help="하단 35%를 모은 대조 시트 저장")
    parser.add_argument("--reviewed", type=Path, help="원본 대조한 수치 JSON")
    parser.add_argument("--review-log", type=Path, help="원본 대조 수치 CSV 출력")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = load_rows(args.images)
    if args.reviewed or args.review_log:
        if not (args.reviewed and args.review_log and args.profiles):
            parser.error("--reviewed, --review-log, --profiles를 함께 지정합니다.")
        profiles = json.loads(args.profiles.read_text(encoding="utf-8"))
        reviews = json.loads(args.reviewed.read_text(encoding="utf-8"))
        write_review_log(rows, profiles, reviews, args.review_log)
    elif args.profiles:
        profiles = json.loads(args.profiles.read_text(encoding="utf-8"))
        if args.product:
            profiles = {key: profiles[key] for key in args.product}
        ocr_crops(rows, profiles, args.output, crop_only=args.crop_only, field=args.field)
    elif args.sheets:
        sheets(rows, args.output)
    else:
        preview(rows, args.output)


if __name__ == "__main__":
    main()
