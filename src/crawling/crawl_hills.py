import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By


REFERENCE_PATH = Path("data/reference/hills_volume_result.csv")
RAW_OUTPUT_PATH = Path("data/raw/hills_raw.csv")
LOG_OUTPUT_PATH = Path("data/raw/hills_collection_log.csv")

KST = timezone(timedelta(hours=9))


RAW_COLUMNS = [
    "product_id",
    "source",
    "brand",
    "product_name",
    "url",
    "collected_at",
    "food_type",
    "life_stage",
    "sizes_raw",
    "weight_g",
    "description",
    "ingredients_raw",
    "crude_protein",
    "crude_fat",
    "crude_fiber",
    "crude_ash",
    "moisture",
    "calcium",
    "phosphorus",
    "kcal_per_kg",
    "carbohydrate",
    "potassium",
    "sodium",
    "magnesium",
    "omega3",
    "omega6",
    "dha",
    "epa",
    "vitamin_c",
    "vitamin_e",
    "kcal_per_cup",
    "price",
    "price_per_100g",
]


LOG_COLUMNS = [
    "product_id",
    "field_name",
    "original_value",
    "normalized_value",
    "original_unit",
    "condition",
    "nutrition_basis",
    "extraction_method",
    "verified",
    "note",
]


def clean_text(value):
    if value is None:
        return None

    value = re.sub(r"\s+", " ", value).strip()

    return value if value else None


def parse_number(value):
    if value is None:
        return None

    match = re.search(
        r"([\d,.]+)",
        value,
    )

    if not match:
        return None

    return float(
        match.group(1).replace(",", "")
    )


def detect_life_stage(product_slug, body_text):
    text = (
        f"{product_slug} {body_text}"
    ).lower()

    if "puppy" in text or "퍼피" in text:
        return "puppy"

    if (
        "senior" in text
        or "11+" in text
        or "시니어" in text
    ):
        return "senior"

    if (
        "mature adult" in text
        or "mature-adult" in text
        or "7+" in text
    ):
        return "mature"

    if "adult" in text or "어덜트" in text:
        return "adult"

    return None


def extract_accordion_item(driver, title):
    elements = driver.find_elements(
        By.XPATH,
        f'//span[normalize-space(text())="{title}"]',
    )

    if not elements:
        return None

    return elements[0].find_element(
        By.XPATH,
        "../../..",
    )


def extract_ingredients(driver):
    item = extract_accordion_item(
        driver,
        "성분",
    )

    if item is None:
        return None

    segments = item.find_elements(
        By.CSS_SELECTOR,
        ".segment",
    )

    texts = []

    for segment in segments:
        text = clean_text(
            segment.get_attribute("textContent")
        )

        if not text:
            continue

        if text == "성분":
            continue

        texts.append(text)

    if not texts:
        return None

    return max(
        texts,
        key=len,
    )


def extract_nutrition(driver):
    item = extract_accordion_item(
        driver,
        "평균 영양소 및 칼로리 함량",
    )

    result = {
        "kcal_per_kg": None,
        "kcal_per_cup": None,
        "crude_protein": None,
        "crude_fat": None,
        "crude_fiber": None,
        "crude_ash": None,
        "moisture": None,
        "calcium": None,
        "phosphorus": None,
        "carbohydrate": None,
        "potassium": None,
        "sodium": None,
        "magnesium": None,
        "omega3": None,
        "omega6": None,
        "dha": None,
        "epa": None,
        "vitamin_c": None,
        "vitamin_e": None,
    }

    logs = []

    if item is None:
        return result, logs

    item_text = clean_text(
        item.get_attribute("textContent")
    ) or ""

    kcal_kg_match = re.search(
        r"([\d,]+(?:\.\d+)?)\s*kcal/kg",
        item_text,
        re.IGNORECASE,
    )

    if kcal_kg_match:
        result["kcal_per_kg"] = float(
            kcal_kg_match.group(1).replace(",", "")
        )

    kcal_cup_match = re.search(
        r"([\d,]+(?:\.\d+)?)\s*kcal/cup",
        item_text,
        re.IGNORECASE,
    )

    if kcal_cup_match:
        result["kcal_per_cup"] = float(
            kcal_cup_match.group(1).replace(",", "")
        )

    tables = item.find_elements(
        By.TAG_NAME,
        "table",
    )

    if not tables:
        return result, logs

    rows = tables[0].find_elements(
        By.TAG_NAME,
        "tr",
    )

    field_map = {
        "단백질": "crude_protein",
        "지방": "crude_fat",
        "조섬유": "crude_fiber",
        "조회분": "crude_ash",
        "수분": "moisture",
        "칼슘": "calcium",
        "인": "phosphorus",
        "탄수화물": "carbohydrate",
        "칼륨": "potassium",
        "나트륨": "sodium",
        "마그네슘": "magnesium",
        "총 Omega-3 지방산": "omega3",
        "총 Omega-6 지방산": "omega6",
        "DHA": "dha",
        "EPA": "epa",
        "비타민 C": "vitamin_c",
        "비타민 E": "vitamin_e",
    }

    for row in rows:
        cells = row.find_elements(
            By.TAG_NAME,
            "td",
        )

        if len(cells) < 2:
            continue

        nutrient_name = clean_text(
            cells[0].get_attribute("textContent")
        )

        original_value = clean_text(
            cells[1].get_attribute("textContent")
        )

        if nutrient_name not in field_map:
            continue

        field_name = field_map[nutrient_name]

        value = parse_number(
            original_value
        )

        result[field_name] = value

        unit = ""

        if original_value:
            if "%" in original_value:
                unit = "%"
            elif "ppm" in original_value.lower():
                unit = "ppm"
            elif "iu/kg" in original_value.lower():
                unit = "IU/kg"

        logs.append({
            "field_name": field_name,
            "original_value": original_value,
            "normalized_value": value,
            "original_unit": unit,
            "condition": "",
            "nutrition_basis": "Dry Matter",
            "extraction_method": "selenium(html_table)",
            "verified": False,
            "note": "",
        })

    return result, logs


def extract_basic_info(driver):
    body = driver.find_element(
        By.TAG_NAME,
        "body",
    )

    body_text = body.text

    product_name = None
    description = None
    sizes_raw = None
    weight_g = None

    lines = [
        line.strip()
        for line in body_text.splitlines()
        if line.strip()
    ]

    try:
        idx = lines.index(
            "힐스 사이언스 다이어트"
        )

        if idx + 1 < len(lines):
            product_name = lines[idx + 1]

        if idx + 2 < len(lines):
            description = lines[idx + 2]

    except ValueError:
        pass

    if "사이즈" in lines:
        idx = lines.index("사이즈")

        if idx + 1 < len(lines):
            sizes_raw = lines[idx + 1]

    if sizes_raw:
        size_matches = re.findall(
            r"([\d.]+)\s*kg",
            sizes_raw,
            re.IGNORECASE,
        )

        if size_matches:
            weight_g = (
                float(size_matches[0])
                * 1000
            )

    return {
        "product_name": product_name,
        "description": description,
        "sizes_raw": sizes_raw,
        "weight_g": weight_g,
        "body_text": body_text,
    }


def crawl_product(driver, row):
    url = row["url"]
    slug = row["product_slug"]

    driver.get(url)
    time.sleep(2.5)

    basic = extract_basic_info(
        driver
    )

    ingredients_raw = extract_ingredients(
        driver
    )

    nutrition, nutrition_logs = extract_nutrition(
        driver
    )

    product_id = f"hills_{slug}"

    collected_at = datetime.now(
        KST
    ).isoformat(
        timespec="seconds"
    )

    raw_row = {
        "product_id": product_id,
        "source": "hillspet.co.kr",
        "brand": "Hill's Science Diet",
        "product_name": basic["product_name"],
        "url": url,
        "collected_at": collected_at,
        "food_type": "dry",
        "life_stage": detect_life_stage(
            slug,
            basic["body_text"],
        ),
        "sizes_raw": basic["sizes_raw"],
        "weight_g": basic["weight_g"],
        "description": basic["description"],
        "ingredients_raw": ingredients_raw,
        "crude_protein": nutrition["crude_protein"],
        "crude_fat": nutrition["crude_fat"],
        "crude_fiber": nutrition["crude_fiber"],
        "crude_ash": nutrition["crude_ash"],
        "moisture": nutrition["moisture"],
        "calcium": nutrition["calcium"],
        "phosphorus": nutrition["phosphorus"],
        "kcal_per_kg": nutrition["kcal_per_kg"],
        "carbohydrate": nutrition["carbohydrate"],
        "potassium": nutrition["potassium"],
        "sodium": nutrition["sodium"],
        "magnesium": nutrition["magnesium"],
        "omega3": nutrition["omega3"],
        "omega6": nutrition["omega6"],
        "dha": nutrition["dha"],
        "epa": nutrition["epa"],
        "vitamin_c": nutrition["vitamin_c"],
        "vitamin_e": nutrition["vitamin_e"],
        "kcal_per_cup": nutrition["kcal_per_cup"],
        "price": None,
        "price_per_100g": None,
    }

    logs = []

    for log in nutrition_logs:
        log["product_id"] = product_id
        logs.append(log)

    if nutrition["kcal_per_kg"] is not None:
        logs.append({
            "product_id": product_id,
            "field_name": "kcal_per_kg",
            "original_value": nutrition["kcal_per_kg"],
            "normalized_value": nutrition["kcal_per_kg"],
            "original_unit": "kcal/kg",
            "condition": "",
            "nutrition_basis": "As Fed",
            "extraction_method": "selenium(text)",
            "verified": False,
            "note": "",
        })

    if nutrition["kcal_per_cup"] is not None:
        logs.append({
            "product_id": product_id,
            "field_name": "kcal_per_cup",
            "original_value": nutrition["kcal_per_cup"],
            "normalized_value": nutrition["kcal_per_cup"],
            "original_unit": "kcal/cup",
            "condition": "",
            "nutrition_basis": "As Fed",
            "extraction_method": "selenium(text)",
            "verified": False,
            "note": "",
        })

    if ingredients_raw is None:
        logs.append({
            "product_id": product_id,
            "field_name": "ingredients_raw",
            "original_value": "",
            "normalized_value": "",
            "original_unit": "",
            "condition": "",
            "nutrition_basis": "",
            "extraction_method": "selenium(html)",
            "verified": False,
            "note": "ingredient detail unavailable in detected segment structure",
        })

    if raw_row["life_stage"]:
        logs.append({
            "product_id": product_id,
            "field_name": "life_stage",
            "original_value": slug,
            "normalized_value": raw_row["life_stage"],
            "original_unit": "",
            "condition": "",
            "nutrition_basis": "",
            "extraction_method": "rule(product_slug/body_text)",
            "verified": False,
            "note": "",
        })

    return raw_row, logs


def main():
    reference_df = pd.read_csv(
        REFERENCE_PATH,
        encoding="utf-8-sig",
    )

    keep_df = reference_df[
        reference_df["final_status"] == "KEEP"
    ].copy()

    print(
        "KEEP products:",
        len(keep_df),
    )

    options = Options()
    options.add_argument(
        "--headless=new"
    )
    options.add_argument(
        "--disable-gpu"
    )

    driver = webdriver.Chrome(
        options=options
    )

    raw_rows = []
    log_rows = []

    try:
        for i, (_, row) in enumerate(
            keep_df.iterrows(),
            start=1,
        ):
            try:
                raw_row, logs = crawl_product(
                    driver,
                    row,
                )

                raw_rows.append(
                    raw_row
                )

                log_rows.extend(
                    logs
                )

                print(
                    f"[{i:02d}/{len(keep_df)}] OK | "
                    f"{raw_row['product_name']}"
                )

            except Exception as e:
                print(
                    f"[{i:02d}/{len(keep_df)}] ERROR | "
                    f"{row['url']} | "
                    f"{type(e).__name__}: {e}"
                )

    finally:
        driver.quit()

    raw_df = pd.DataFrame(
        raw_rows
    )

    for col in RAW_COLUMNS:
        if col not in raw_df.columns:
            raw_df[col] = None

    raw_df = raw_df[
        RAW_COLUMNS
    ]

    log_df = pd.DataFrame(
        log_rows,
        columns=LOG_COLUMNS,
    )

    RAW_OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    raw_df.to_csv(
        RAW_OUTPUT_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    log_df.to_csv(
        LOG_OUTPUT_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    print()
    print(
        "RAW saved:",
        RAW_OUTPUT_PATH,
    )
    print(
        "LOG saved:",
        LOG_OUTPUT_PATH,
    )
    print(
        "RAW shape:",
        raw_df.shape,
    )
    print(
        "LOG shape:",
        log_df.shape,
    )


if __name__ == "__main__":
    main()