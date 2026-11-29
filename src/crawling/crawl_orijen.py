import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup


REFERENCE_PATH = Path("data/reference/orijen_volume_result.csv")
RAW_OUTPUT_PATH = Path("data/raw/orijen_raw.csv")
LOG_OUTPUT_PATH = Path("data/raw/orijen_collection_log.csv")

KST = timezone(timedelta(hours=9))

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}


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


def extract_number(pattern, text):
    match = re.search(
        pattern,
        text or "",
        re.IGNORECASE,
    )

    if not match:
        return None

    return float(
        match.group(1).replace(",", "")
    )


def detect_life_stage(text, product_name):
    if not product_name:
        return None

    match = re.search(
        re.escape(product_name)
        + r"\s+Dry Dog Food\s+(.*?)\s+Help",
        text,
        re.DOTALL | re.IGNORECASE,
    )

    target = (
        match.group(1)
        if match
        else ""
    ).lower()

    if (
        "all life stages" in target
        or (
            "all breeds" in target
            and "life stages" in target
        )
    ):
        return "all_life_stages"

    if "puppy" in target:
        return "puppy"

    if "senior" in target:
        return "senior"

    if "adult" in target:
        return "adult"

    return None


def extract_product_name(text):
    match = re.search(
        r"\n([^\n]+)\nDry Dog Food\n\1\nDry Dog Food\n",
        "\n" + text + "\n",
        re.IGNORECASE,
    )

    if not match:
        return None

    return clean_text(
        match.group(1)
    )


def extract_description(text, product_name):
    if not product_name:
        return None

    pattern = (
        re.escape(product_name)
        + r"\s+Dry Dog Food\s+(.*?)\s+Available Sizes"
    )

    match = re.search(
        pattern,
        text,
        re.DOTALL,
    )

    if not match:
        return None

    return clean_text(
        match.group(1)
    )


def extract_sizes(text):
    match = re.search(
        r"Available Sizes\s+(.*?)\s+kg\s+\*Retailer",
        text,
        re.DOTALL,
    )

    if not match:
        return None, None

    sizes_raw = clean_text(
        match.group(1)
    )

    if not sizes_raw:
        return None, None

    size_matches = re.findall(
        r"([\d.]+)\s*kg",
        sizes_raw,
        re.IGNORECASE,
    )

    weight_g = None

    if size_matches:
        weight_g = (
            float(size_matches[0])
            * 1000
        )

    return sizes_raw, weight_g


def extract_ingredients(text):
    match = re.search(
        r"Ingredients\s*&\s*Analysis\s+Ingredients\s+(.*?)\s+ADDITIVES\s*\(per kg\)",
        text,
        re.DOTALL | re.IGNORECASE,
    )

    if not match:
        return None

    return clean_text(
        match.group(1)
    )


def extract_guaranteed_analysis(text):
    # Unicode ligature normalization
    normalized_text = (
        text
        .replace("ﬁ", "fi")
        .replace("ﬂ", "fl")
    )

    result = {
        "crude_protein": None,
        "crude_fat": None,
        "crude_fiber": None,
        "crude_ash": None,
        "moisture": None,
        "calcium": None,
        "phosphorus": None,
        "omega3": None,
        "omega6": None,
        "dha": None,
        "epa": None,
    }

    patterns = {
        "crude_protein":
            r"Crude protein\s*([\d.]+)\s*%",

        "crude_fat":
            r"Fat content\s*([\d.]+)\s*%",

        "crude_ash":
            r"Crude ash\s*([\d.]+)\s*%",

        "crude_fiber":
            r"Crude fib(?:er|re)s?\s*([\d.]+)\s*%",

        "moisture":
            r"Moisture\s*([\d.]+)\s*%",

        "calcium":
            r"Calcium\s*([\d.]+)\s*%",

        "phosphorus":
            r"Phosphorus\s*([\d.]+)\s*%",

        "omega6":
            r"Omega-6(?:\s+fatty acids|\s+FA)?\s*([\d.]+)\s*%",

        "omega3":
            r"Omega-3(?:\s+fatty acids|\s+FA)?\s*([\d.]+)\s*%",

        "dha":
            r"DHA(?:\s*\([^)]*\))?\s*([\d.]+)\s*%",

        "epa":
            r"EPA(?:\s*\([^)]*\))?\s*([\d.]+)\s*%",
    }

    for field_name, pattern in patterns.items():
        result[field_name] = extract_number(
            pattern,
            normalized_text,
        )

    return result


def crawl_product(row):
    url = row["url"]
    slug = row["product_slug"]

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=20,
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser",
    )

    text = soup.get_text(
        "\n",
        strip=True,
    )

    product_name = extract_product_name(
        text
    )

    description = extract_description(
        text,
        product_name,
    )

    sizes_raw, weight_g = extract_sizes(
        text
    )

    ingredients_raw = extract_ingredients(
        text
    )

    nutrition = extract_guaranteed_analysis(
        text
    )

    kcal_per_kg = extract_number(
        r"Metabolizable Energy is\s*([\d,]+(?:\.\d+)?)\s*kcal/kg",
        text,
    )

    kcal_per_cup = extract_number(
        r"\(([\d,]+(?:\.\d+)?)\s*kcal per .*? cup\)",
        text,
    )

    product_id = (
        "orijen_"
        + slug
        .replace(".html", "")
        .replace("ap-ori-ns-", "")
    )

    collected_at = datetime.now(
        KST
    ).isoformat(
        timespec="seconds"
    )

    raw_row = {
        "product_id": product_id,
        "source": "apac.orijenpetfoods.com",
        "brand": "ORIJEN",
        "product_name": product_name,
        "url": url,
        "collected_at": collected_at,
        "food_type": "dry",
        "life_stage": detect_life_stage(
            text,
            product_name,
        ),
        "sizes_raw": sizes_raw,
        "weight_g": weight_g,
        "description": description,
        "ingredients_raw": ingredients_raw,
        "crude_protein": nutrition["crude_protein"],
        "crude_fat": nutrition["crude_fat"],
        "crude_fiber": nutrition["crude_fiber"],
        "crude_ash": nutrition["crude_ash"],
        "moisture": nutrition["moisture"],
        "calcium": nutrition["calcium"],
        "phosphorus": nutrition["phosphorus"],
        "kcal_per_kg": kcal_per_kg,
        "carbohydrate": None,
        "potassium": None,
        "sodium": None,
        "magnesium": None,
        "omega3": nutrition["omega3"],
        "omega6": nutrition["omega6"],
        "dha": nutrition["dha"],
        "epa": nutrition["epa"],
        "vitamin_c": None,
        "vitamin_e": None,
        "kcal_per_cup": kcal_per_cup,
        "price": None,
        "price_per_100g": None,
    }

    logs = []

    ga_fields = {
        "crude_protein": nutrition["crude_protein"],
        "crude_fat": nutrition["crude_fat"],
        "crude_fiber": nutrition["crude_fiber"],
        "crude_ash": nutrition["crude_ash"],
        "moisture": nutrition["moisture"],
        "calcium": nutrition["calcium"],
        "phosphorus": nutrition["phosphorus"],
        "omega3": nutrition["omega3"],
        "omega6": nutrition["omega6"],
        "dha": nutrition["dha"],
        "epa": nutrition["epa"],
    }

    for field_name, value in ga_fields.items():
        if value is None:
            continue

        logs.append({
            "product_id": product_id,
            "field_name": field_name,
            "original_value": value,
            "normalized_value": value,
            "original_unit": "%",
            "condition": "",
            "nutrition_basis": "As Fed",
            "extraction_method": "regex(html)",
            "verified": False,
            "note": "Guaranteed Analysis",
        })

    if kcal_per_kg is not None:
        logs.append({
            "product_id": product_id,
            "field_name": "kcal_per_kg",
            "original_value": kcal_per_kg,
            "normalized_value": kcal_per_kg,
            "original_unit": "kcal/kg",
            "condition": "",
            "nutrition_basis": "As Fed",
            "extraction_method": "regex(html)",
            "verified": False,
            "note": "Metabolizable Energy",
        })

    if kcal_per_cup is not None:
        logs.append({
            "product_id": product_id,
            "field_name": "kcal_per_cup",
            "original_value": kcal_per_cup,
            "normalized_value": kcal_per_cup,
            "original_unit": "kcal/cup",
            "condition": "",
            "nutrition_basis": "As Fed",
            "extraction_method": "regex(html)",
            "verified": False,
            "note": "Metabolizable Energy",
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
            "extraction_method": "regex(html)",
            "verified": False,
            "note": "ingredient detail unavailable in HTML",
        })

    if raw_row["life_stage"]:
        logs.append({
            "product_id": product_id,
            "field_name": "life_stage",
            "original_value": text,
            "normalized_value": raw_row["life_stage"],
            "original_unit": "",
            "condition": "",
            "nutrition_basis": "",
            "extraction_method": "rule(page_text)",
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

    raw_rows = []
    log_rows = []

    for i, (_, row) in enumerate(
        keep_df.iterrows(),
        start=1,
    ):
        try:
            raw_row, logs = crawl_product(
                row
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

        time.sleep(1)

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