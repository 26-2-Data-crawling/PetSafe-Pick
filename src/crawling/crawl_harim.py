import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

import json

from urllib.parse import urljoin

from selenium import webdriver
from selenium.webdriver.chrome.options import Options


REFERENCE_PATH = Path("data/reference/harim_volume_result.csv")
RAW_OUTPUT_PATH = Path("data/raw/harim_raw.csv")
LOG_OUTPUT_PATH = Path("data/raw/harim_collection_log.csv")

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


def extract_percent(pattern, text):
    match = re.search(pattern, text or "")
    return float(match.group(1)) if match else None


def extract_number(pattern, text):
    match = re.search(pattern, text or "")
    return float(match.group(1).replace(",", "")) if match else None


def detect_life_stage(product_name):
    name = (product_name or "").lower()

    if "퍼피" in name or "puppy" in name:
        return "puppy"

    if "시니어" in name or "senior" in name:
        return "senior"

    if "어덜트" in name or "adult" in name:
        return "adult"

    return None

def infer_life_stage_from_description(description):
    if not description:
        return None

    text = str(description)

    if "성견을 위한" in text:
        return "adult"

    if (
        "노령견의" in text
        or "시니어 강아지(노령견)" in text
    ):
        return "senior"

    return None


def extract_weight_g(product_name):
    match = re.search(
        r"(\d+(?:\.\d+)?)\s*(kg|g)\b",
        product_name or "",
        re.IGNORECASE,
    )

    if not match:
        return None

    value = float(match.group(1))
    unit = match.group(2).lower()

    if unit == "kg":
        return value * 1000

    return value

def extract_option_sizes(soup):
    sizes = []

    for option in soup.find_all("option"):
        option_text = option.get_text(" ", strip=True)

        matches = re.findall(
            r"\d+(?:\.\d+)?\s*(?:kg|g)\b",
            option_text,
            re.IGNORECASE,
        )

        for size in matches:
            size = re.sub(r"\s+", "", size)
            sizes.append(size)

    return list(dict.fromkeys(sizes))

def extract_nutrition_text(soup, page_text):
    # 1차: 기존 텍스트 패턴
    patterns = [
        r"영양\s*정보\s*:?\s*(.*?)(?=\s*-\s*일일\s*권장\s*급여량)",
        r"영양\s*정보\s*:?\s*(.*?)(?=일일\s*권장\s*급여량)",
        r"영양정보\s*:?\s*(.*?)(?=일일\s*권장\s*급여량)",
    ]

    for pattern in patterns:
        match = re.search(pattern, page_text or "", re.DOTALL)
        if match:
            value = re.sub(r"\s+", " ", match.group(1)).strip()

            if value:
                return value, "regex(page_text)"

    # 2차: 영양성분 키워드가 포함된 HTML 요소 탐색
    nutrition_keywords = [
        "조단백질",
        "조지방",
        "조섬유",
        "조회분",
        "칼슘",
        "인",
        "수분",
    ]

    candidates = []

    for tag in soup.find_all(["div", "p", "span", "td", "li"]):
        value = tag.get_text(" ", strip=True)

        if not value:
            continue

        keyword_count = sum(
            keyword in value
            for keyword in nutrition_keywords
        )

        if keyword_count >= 3:
            candidates.append(
                (keyword_count, len(value), value)
            )

    if candidates:
        candidates.sort(
            key=lambda x: (x[0], x[1]),
            reverse=True,
        )

        return candidates[0][2], "html_keyword_fallback"

    return "", "not_found"

def extract_detail_image_urls_with_selenium(url):
    options = Options()
    options.add_argument("--headless=new")

    driver = webdriver.Chrome(options=options)

    try:
        driver.get(url)
        time.sleep(3)

        detail_html = driver.execute_script(
            "return document.querySelector('#prdDetail')?.innerHTML || ''"
        )

        image_paths = re.findall(
            r'["\']([^"\']*/bb/[^"\']+\.(?:jpg|jpeg|png|gif))["\']',
            detail_html,
            flags=re.IGNORECASE,
        )

        image_paths = list(dict.fromkeys(image_paths))

        image_urls = [
            urljoin(url, path)
            for path in image_paths
        ]

        return image_urls

    finally:
        driver.quit()


def crawl_product(row):
    url = row["url"]
    product_no = str(row["product_no"])

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=20,
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    jsonld_sizes, jsonld_prices = extract_jsonld_product_info(soup)

    if not jsonld_sizes:
        jsonld_sizes = extract_option_sizes(soup)

    text = soup.get_text("\n", strip=True)

    product_name_match = re.search(
        r"상품명\s*(.*?)\s*판매가",
        text,
        re.DOTALL,
    )

    product_name = (
        product_name_match.group(1).strip()
        if product_name_match
        else row.get("normalized_name")
    )

    price_match = re.search(
    	r"판매가격\s*([\d,]+)원",
    	text,
    )

    price = (
    	float(price_match.group(1).replace(",", ""))
    	if price_match
    	else None
    )

    if jsonld_prices:
        price = jsonld_prices[0]

    sizes_raw = ", ".join(jsonld_sizes) if jsonld_sizes else None

    weight_g = None

    if jsonld_sizes:
        first_size = jsonld_sizes[0]

        m = re.search(
            r"(\d+(?:\.\d+)?)\s*(kg|g)",
            first_size,
            re.IGNORECASE,
        )

        if m:
            value = float(m.group(1))
            unit = m.group(2).lower()

            weight_g = (
                value * 1000
                if unit == "kg"
                else value
            )

    if weight_g is None:
        weight_g = extract_weight_g(product_name)

    price_per_100g = (
        round(price / weight_g * 100, 2)
        if price is not None and weight_g
        else None
    )

    description_match = re.search(
        r"상품간략설명\s*(.*?)\s*SNS 상품홍보",
        text,
        re.DOTALL,
    )

    description = (
        description_match.group(1).strip()
        if description_match
        else None
    )

    nutrition_text, nutrition_extraction_method = (
        extract_nutrition_text(
            soup,
            text,
        )
    )

    ingredients_match = re.search(
        r"원재료\s*및\s*주의사항:\s*(.*?)(?:특정\s*원료에\s*알레르기가|상품상세\s*배송/반품/교환/환불)",
        text,
        re.DOTALL,
    )

    ingredients_raw = (
    	ingredients_match.group(1).strip()
    	if ingredients_match
    	else None
    )

    product_id = f"harim_{product_no}"
    collected_at = datetime.now(KST).isoformat(timespec="seconds")

    crude_protein = extract_percent(
        r"조단백질\s*([\d.]+)%",
        nutrition_text,
    )

    crude_fat = extract_percent(
        r"조지방\s*([\d.]+)%",
        nutrition_text,
    )

    crude_fiber = extract_percent(
        r"조섬유\s*([\d.]+)%",
        nutrition_text,
    )

    crude_ash = extract_percent(
        r"조회분\s*([\d.]+)%",
        nutrition_text,
    )

    moisture = extract_percent(
        r"수분\s*([\d.]+)%",
        nutrition_text,
    )

    calcium = extract_percent(
        r"칼슘\s*([\d.]+)%",
        nutrition_text,
    )

    phosphorus = extract_percent(
        r"인\s*([\d.]+)%",
        nutrition_text,
    )

    kcal_per_kg = extract_number(
        r"([\d,]+(?:\.\d+)?)\s*kcal/kg",
        nutrition_text,
    )

    life_stage = detect_life_stage(product_name)

    if not life_stage:
        life_stage = infer_life_stage_from_description(description)

    raw_row = {
        "product_id": product_id,
        "source": "harimpetfood.com",
        "brand": "Harim Pet Food",
        "product_name": product_name,
        "url": url,
        "collected_at": collected_at,
        "food_type": "dry",
        "life_stage": life_stage,
        "sizes_raw": sizes_raw,
        "weight_g": weight_g,
        "description": description,
        "ingredients_raw": ingredients_raw,
        "crude_protein": crude_protein,
        "crude_fat": crude_fat,
        "crude_fiber": crude_fiber,
        "crude_ash": crude_ash,
        "moisture": moisture,
        "calcium": calcium,
        "phosphorus": phosphorus,
        "kcal_per_kg": kcal_per_kg,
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
        "kcal_per_cup": None,
        "price": price,
        "price_per_100g": price_per_100g,
    }

    logs = []

    nutrition_fields = {
        "crude_protein": (
            crude_protein,
            "%",
            "min" if re.search(r"조단백질\s*[\d.]+%\s*이상", nutrition_text) else ""
        ),
        "crude_fat": (
            crude_fat,
            "%",
            "min" if re.search(r"조지방\s*[\d.]+%\s*이상", nutrition_text) else ""
        ),
        "crude_fiber": (
            crude_fiber,
            "%",
            "max" if re.search(r"조섬유\s*[\d.]+%\s*이하", nutrition_text) else ""
        ),
        "crude_ash": (
            crude_ash,
            "%",
            "max" if re.search(r"조회분\s*[\d.]+%\s*이하", nutrition_text) else ""
        ),
        "moisture": (
            moisture,
            "%",
            "max" if re.search(r"수분\s*[\d.]+%\s*이하", nutrition_text) else ""
        ),
        "calcium": (
            calcium,
            "%",
            "min" if re.search(r"칼슘\s*[\d.]+%\s*이상", nutrition_text) else ""
        ),
        "phosphorus": (
            phosphorus,
            "%",
            "min" if re.search(r"인\s*[\d.]+%\s*이상", nutrition_text) else ""
        ),
        "kcal_per_kg": (
            kcal_per_kg,
            "kcal/kg",
            ""
        ),
    }

    if not nutrition_text:
        logs.append({
            "product_id": product_id,
            "field_name": "nutrition",
            "original_value": "",
            "normalized_value": "",
            "original_unit": "",
            "condition": "",
            "nutrition_basis": "Unknown",
            "extraction_method": nutrition_extraction_method,
            "verified": False,
            "note": "nutrition detail unavailable in HTML",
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
            "extraction_method": "html",
            "verified": False,
            "note": "ingredient detail unavailable in HTML",
        })

    for field_name, (value, unit, condition) in nutrition_fields.items():
        if value is not None:
            logs.append({
                "product_id": product_id,
                "field_name": field_name,
                "original_value": nutrition_text,
                "normalized_value": value,
                "original_unit": unit,
                "condition": condition,
                "nutrition_basis": "Unknown",
                "extraction_method": nutrition_extraction_method,
                "verified": False,
                "note": "",
            })

    if raw_row["life_stage"]:
        logs.append({
            "product_id": product_id,
            "field_name": "life_stage",
            "original_value": product_name,
            "normalized_value": raw_row["life_stage"],
            "original_unit": "",
            "condition": "",
            "nutrition_basis": "",
            "extraction_method": "rule(product_name)",
            "verified": False,
            "note": "",
        })

    return raw_row, logs

def extract_jsonld_product_info(soup):
    sizes = []
    prices = []

    def collect_product(item):
        if not isinstance(item, dict):
            return

        # @graph 내부 재귀 탐색
        if "@graph" in item and isinstance(item["@graph"], list):
            for sub_item in item["@graph"]:
                collect_product(sub_item)

        # 일반 리스트/중첩 구조도 탐색
        for value in item.values():
            if isinstance(value, dict):
                collect_product(value)
            elif isinstance(value, list):
                for sub_item in value:
                    if isinstance(sub_item, dict):
                        collect_product(sub_item)

        if item.get("@type") != "Product":
            return

        props = item.get("additionalProperty", [])

        if isinstance(props, dict):
            props = [props]

        for prop in props:
            if (
                isinstance(prop, dict)
                and prop.get("name") == "단량"
                and prop.get("value")
            ):
                sizes.append(str(prop["value"]))

        offers = item.get("offers")

        if isinstance(offers, dict):
            if offers.get("price") is not None:
                try:
                    prices.append(float(offers["price"]))
                except Exception:
                    pass

        elif isinstance(offers, list):
            for offer in offers:
                if isinstance(offer, dict) and offer.get("price") is not None:
                    try:
                        prices.append(float(offer["price"]))
                    except Exception:
                        pass

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            if not script.string:
                continue

            data = json.loads(script.string)
        except Exception:
            continue

        if isinstance(data, list):
            for item in data:
                collect_product(item)
        else:
            collect_product(data)

    sizes = list(dict.fromkeys(sizes))
    prices = list(dict.fromkeys(prices))

    return sizes, prices


def main():
    reference_df = pd.read_csv(
        REFERENCE_PATH,
        encoding="utf-8-sig",
    )

    keep_df = reference_df[
        reference_df["final_status"] == "KEEP"
    ].copy()

    print("KEEP products:", len(keep_df))

    raw_rows = []
    log_rows = []

    for i, (_, row) in enumerate(keep_df.iterrows(), start=1):
        try:
            raw_row, logs = crawl_product(row)

            raw_rows.append(raw_row)
            log_rows.extend(logs)

            print(
                f"[{i:02d}/{len(keep_df)}] OK | "
                f"{raw_row['product_name']}"
            )

        except Exception as e:
            print(
                f"[{i:02d}/{len(keep_df)}] ERROR | "
                f"{row['url']} | {type(e).__name__}: {e}"
            )

        time.sleep(1)

    raw_df = pd.DataFrame(raw_rows)

    for col in RAW_COLUMNS:
        if col not in raw_df.columns:
            raw_df[col] = None

    raw_df = raw_df[RAW_COLUMNS]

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
    print("RAW saved:", RAW_OUTPUT_PATH)
    print("LOG saved:", LOG_OUTPUT_PATH)
    print("RAW shape:", raw_df.shape)
    print("LOG shape:", log_df.shape)


if __name__ == "__main__":
    main()