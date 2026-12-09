"""Validate, merge and preprocess branded RAW CSVs without changing inputs."""

import argparse
import csv
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import quantiles
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = ("product_id", "source", "brand", "product_name", "url", "collected_at", "food_type", "ingredients_raw")
BRACKETS = {"(": ")", "[": "]", "{": "}"}
STAGES = {"puppy": "puppy", "adult": "adult", "senior": "senior", "all": "all", "all_life_stages": "all"}
BASES = {"as fed": "As Fed", "dry matter": "Dry Matter"}

# Conservative literal aliases. Unlisted phrases remain available for human review.
ALIASES = {
    "닭고기": ("닭", "닭고기", "계육", "chicken", "chicken meat", "fresh chicken", "raw chicken", "de-boned chicken"),
    "닭기름": ("닭기름", "계유", "정제닭기름", "chicken fat"),
    "오리고기": ("오리", "오리고기", "duck", "duck meat", "de-boned duck"),
    "칠면조고기": ("칠면조", "칠면조고기", "turkey", "turkey meat", "de-boned turkey", "raw turkey"),
    "소고기": ("소", "쇠고기", "소고기", "beef", "beef meat"),
    "양고기": ("양고기", "lamb", "lamb meat"),
    "돼지고기": ("돼지", "돼지고기", "돈육", "pork"),
    "연어": ("연어", "salmon", "de-boned salmon", "raw salmon"),
    "쌀": ("쌀", "백미", "rice", "white rice"),
    "현미": ("현미", "brown rice"),
    "옥수수": ("옥수수", "통옥수수", "corn", "maize"),
    "밀": ("밀", "통밀", "wheat", "whole wheat"),
    "보리": ("보리", "통보리", "barley", "whole barley"),
    "귀리": ("귀리", "통귀리", "oats", "whole oats"),
    "대두": ("대두", "soy", "soya", "soybean", "soy bean"),
    "완두": ("완두", "완두콩", "pea", "peas", "green peas"),
    "감자": ("감자", "potato", "potatoes"),
    "고구마": ("고구마", "sweet potato", "sweet potatoes"),
    "달걀": ("달걀", "계란", "egg", "eggs", "whole egg", "whole dried egg"),
    "아마씨": ("아마씨", "아마인", "flaxseed", "flax seed", "flax seeds", "linseed"),
    "비트펄프": ("비트펄프", "사탕무박", "beet pulp"),
    "어유": ("어유", "생선오일", "생선기름", "fish oil", "피쉬 오일", "피쉬오일"),
    "대두유": ("대두유", "soy oil", "soya oil", "soybean oil"),
    "대두박": ("대두박", "soybean meal", "soy bean meal", "soya meal"),
    "계란분말": ("계란분말", "달걀분말", "egg powder", "dried egg powder"),
    "병아리콩": ("병아리콩", "chickpeas", "chickpea", "garbanzo beans"),
    "렌틸콩": ("렌틸", "렌틸콩", "lentils", "lentil"),
    "타피오카전분": ("타피오카전분", "타피오카 전분", "tapioca starch"),
    "완두전분": ("완두전분", "완두 전분", "pea starch"),
    "완두단백질": ("완두콩단백질", "완두콩단백", "완두 단백질", "pea protein"),
    "당근": ("당근", "carrots", "carrot"),
    "사과": ("사과", "apples", "apple"),
    "단호박": ("단호박",),
    "호박": ("호박", "pumpkin"),
    "고수": ("고수", "coriander"),
    "시금치": ("시금치", "spinach"),
    "블루베리": ("블루베리", "blueberries", "blueberry"),
    "크랜베리": ("크랜베리", "cranberries", "cranberry"),
    "카놀라유": ("카놀라유", "canola oil"),
    "천일염": ("천일염", "sea salt", "sun dried salt"),
    "정제소금": ("정제소금", "refined salt"),
    "소금": ("소금", "salt"),
    "닭간": ("닭간", "닭 간", "chicken liver"),
    "치커리 뿌리 건조물": ("dried chicory root", "건조 치커리 뿌리"),
    "치커리이눌린": ("치커리이눌린", "chicory inulin"),
    "이눌린": ("이눌린", "inulin"),
    "염화칼륨": ("염화칼륨", "potassium chloride"),
    "탄산칼슘": ("탄산칼슘", "calcium carbonate"),
    "염화콜린": ("염화콜린", "choline chloride"),
    "인산칼슘": ("인산칼슘", "calcium phosphate"),
    "제이인산칼슘": ("제이인산칼슘", "dicalcium phosphate"),
    "제일인산칼슘": ("제일인산칼슘", "monocalcium phosphate"),
    "소르빈산칼륨": ("소르빈산칼륨", "potassium sorbate"),
    "타우린": ("타우린", "taurine"),
    "L-카르니틴": ("l-카르니틴", "l-carnitine", "l-carnitin"),
    "L-라이신": ("l-라이신", "l-lysine"),
    "DL-메티오닌": ("dl-메티오닌", "dl-메치오닌", "dl-methionine"),
    "메티오닌": ("메티오닌", "methionine"),
    "맥주효모": ("맥주효모", "맥주 효모", "brewer's yeast", "brewers yeast", "brewer’s yeast"),
    "로즈마리 추출물": ("로즈마리추출물", "로즈마리 추출물", "rosemary extract"),
    "녹차추출물": ("녹차추출물", "녹차 추출물", "green tea extract"),
    "유카추출물": ("유카추출물", "유카 추출물", "yucca extract"),
    "유카시디게라 추출물": ("유카시디게라 추출물", "유카시디게라추출물", "yucca schidigera extract", "yuccaschidigera extract"),
    "프락토올리고당": ("프락토올리고당", "프락토 올리고당", "fructooligosaccharide", "fructo-oligosaccharides"),
    "글루코사민": ("글루코사민", "glucosamine"),
    "제올라이트": ("제올라이트", "zeolite"),
    "비타민제 합제": ("비타민제합제", "비타민제 합제"),
    "비타민 C": ("비타민 c", "비타민c", "vitamin c"),
    "비타민 E": ("비타민 e", "비타민e", "vitamin e"),
    "페뉴그릭추출물": ("페뉴그릭추출물", "페뉴그릭 추출물", "fenugreek extract"),
    "글리세린지방산에스테르": ("글리세린지방산에스테르", "글리세린 지방산 에스테르"),
    "비트식이섬유": ("비트식이섬유",),
    "가수분해 닭고기분(천연향미제)": ("가수분해닭고기분(천연향미제)",),
    "건조 Lactobacillus acidophilus 발효물": ("dried lactobacillus acidophilus fermentation product",),
    "완두 식이섬유": ("pea fibre",),
    "구리": ("구리",),
    "망간": ("망간",),
    "밀 글루텐": ("밀 글루텐",),
    "브로콜리": ("브로콜리", "broccoli"),
    "셀레늄": ("셀레늄",),
    "아연": ("아연",),
    "요오드": ("요오드",),
    "철": ("철",),
    "바나나": ("bananas",),
    "블랙베리": ("blackberries",),
    "카놀라유(혼합 토코페롤로 보존)": ("canola oil (preserved with mixed tocopherols)",),
    "코코넛오일(혼합 토코페롤로 보존)": ("coconut oil (preserved with mixed tocopherols)",),
    "밀기울": ("소맥피", "wheat bran"),
    "닭고기분": ("계육분", "chicken meal"),
    "가수분해 닭고기분": ("가수분해 계육분", "hydrolyzed chicken meal"),
    "어유(오메가3오일)": ("생선기름(오메가3오일)",),
    "정제어유": ("정제어유",),
    "소기름": ("소기름", "beef fat"),
    "옥수수 글루텐": ("옥수수 글루텐", "옥수수글루텐", "corn gluten"),
    "베타카로틴": ("베타카로틴", "beta-carotene"),
    "토코페롤": ("토코페롤", "tocopherols"),
    "천연 토코페롤": ("천연토코페롤",),
    "프로테아제(단백질분해효소)": ("프로테아제(단백질분해효소)",),
    "건조 Enterococcus faecium 발효물": ("dried enterococcus faecium fermentation product",),
    "건조 로즈마리": ("dried rosemary",),
    "파파야": ("papaya", "papayas"),
    "석류": ("pomegranate",),
    "금잔화 분말": ("금잔화 분말",),
    "보리지유": ("보리지유", "borage oil"),
    "젖산": ("젖산", "lactic acid"),
    "블루베리 분말": ("블루베리분말",),
    "토마토": ("토마토", "tomato"),
    "비타민 A": ("비타민 a", "비타민a", "vitamin a"),
    "비타민 D3": ("비타민 d3", "비타민d3", "vitamin d3"),
    "옥수수가루": ("옥수수가루", "corn flour"),
    "밀가루": ("밀가루", "wheat flour"),
}
# Positive declarations only. This dictionary does not infer allergic reactions.
ALLERGENS = {
    "chicken": ("닭", "계육", "계유", "치킨윙팁", "chicken"),
    "duck": ("오리", "duck"),
    "turkey": ("칠면조", "turkey"),
    "beef": ("소고기", "쇠고기", "우육", "소기름", "beef", "bovine"),
    "lamb": ("양고기", "양육", "lamb", "mutton"),
    "pork": ("돼지", "돈육", "돈지방", "pork"),
    "fish": ("어유", "어류", "생선", "연어", "청어", "송어", "대구", "참치", "고등어", "물메기",
             "피쉬 오일", "피쉬오일", "whitefish", "fish", "salmon", "herring", "trout", "cod",
             "tuna", "pollock", "catfish", "mackerel", "hake", "sardine", "anchovy"),
    "egg": ("달걀", "계란", "난황", "난백", "egg", "eggs"),
    "dairy": ("우유", "유청", "치즈", "카제인", "milk", "whey", "cheese", "casein"),
    "wheat": ("밀", "통밀", "소맥", "wheat"),
    "soy": ("대두", "soy", "soya", "soybean", "soybeans"),
    "corn": ("옥수수", "corn", "maize"),
    "shellfish": ("새우", "홍합", "크릴", "갑각류", "shrimp", "mussel", "mussels", "krill", "crustacean", "crustaceans"),
}
AMBIGUOUS = re.compile(
    r"동물성\s*(?:지방|유지|단백질|유도단백질)|가금(?:류|지방)|육분|유도단백질|천연\s*향(?:료|미제)|"
    r"\b(?:animal fats?|animal proteins?|poultry|natural flavou?rs?|meat meal)\b", re.I
)
NEGATION = re.compile(r"무첨가|불포함|미함유|제외|\b(?:free|without|no|excludes?)\b", re.I)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        if not reader.fieldnames or any(None in row or None in row.values() for row in rows):
            raise ValueError(f"Malformed CSV: {path}")
        return reader.fieldnames, rows


def write_csv(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        writer.writerows(rows)


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def ingredient_key(token):
    key = normalize(token)
    key = re.sub(r"\s*\(\s*\d+(?:\.\d+)?\s*%\s*\)\s*$", "", key)
    return re.sub(r"\s+\d+(?:\.\d+)?\s*%\s*$", "", key).strip(" .;")


def split_ingredients(text):
    if not text.strip():
        return [], "missing"
    tokens, stack, start = [], [], 0
    for index, char in enumerate(text):
        if char in BRACKETS:
            stack.append(BRACKETS[char])
        elif char in BRACKETS.values():
            if not stack or stack.pop() != char:
                return [], "unbalanced_brackets"
        elif not stack and char in ",;\n":
            if char == "," and index and index + 1 < len(text) and text[index-1].isdigit() and text[index+1].isdigit():
                continue
            tokens.append(text[start:index].strip())
            start = index + 1
    if stack:
        return [], "unbalanced_brackets"
    tokens.append(text[start:].strip())
    tokens = [token for token in tokens if ingredient_key(token)]
    return tokens, "parsed" if tokens else "missing"


def finite(value):
    try:
        number = float(value.strip())
    except (AttributeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def classify(key):
    if NEGATION.search(key):
        return []
    return [label for label, terms in ALLERGENS.items()
            if any(re.search(
                (rf"(?<![a-z]){re.escape(term)}(?![a-z])" if term.isascii()
                 else r"(?<![가-힣])밀(?![가-힣])|밀(?:가루|글루텐|전분|분말)" if term == "밀"
                 else re.escape(term)), key)
                   for term in terms)]


def resolve_stage(raw, name, issues):
    key = normalize(raw)
    stage = STAGES.get(key, "")
    if key and not stage:
        issues.add("unknown_life_stage")
    title = normalize(name)
    # Use the explicit product-type prefix when it conflicts with a collected value.
    named_stage = re.match(r"^(어덜트|퍼피|시니어|adult|puppy|senior)\b", title)
    if named_stage and stage:
        marker = {"어덜트": "adult", "퍼피": "puppy", "시니어": "senior"}.get(named_stage[1], named_stage[1])
        if marker != stage:
            issues.add("life_stage_conflict")
            if re.search(r"\d+\s*\+", title):
                return ""
            return marker
    return stage


def build(root):
    schema = (root / "docs/raw_schema.txt").read_text(encoding="utf-8")
    columns = re.findall(r'^    "(\w+)",?$', schema, re.M)
    if len(columns) != 33 or len(set(columns)) != 33:
        raise ValueError("Invalid RAW schema")
    sources = sorted((root / "data/raw").glob("*_raw.csv"))
    if not sources:
        raise ValueError("No brand RAW files")
    percentage = set(columns[12:19] + columns[20:28])
    numeric = {"weight_g", *columns[12:]}
    nutrients = set(columns[12:31])
    merged, metadata, ids, conflict, source_counts = [], defaultdict(list), {}, set(), {}
    raw_rows, ingredient_failed = 0, set()
    for path in sources:
        log = path.with_name(path.name.replace("_raw.csv", "_collection_log.csv"))
        if path.name == "royalcanin_raw.csv":
            path = path.with_name("royalcanin_raw_fix.csv")
            log = log.with_name("royalcanin_collection_log_fix.csv")
        elif path.name == "harim_raw.csv":
            path = root / "data/processed/harim_nutrition_fixed.csv"
            _, evidence = read_csv(path.with_name("harim_nutrition_evidence.csv"))
            for item in evidence:
                if item["status"] == "verified_filled":
                    metadata[item["product_id"], "kcal_per_kg"].append({
                        "normalized_value": item["kcal_per_kg"], "original_unit": "kcal/kg",
                        "condition": "", "nutrition_basis": "Unknown", "verified": "True",
                    })
        header, rows = read_csv(path)
        if header != columns:
            raise ValueError(f"RAW columns differ from schema: {path}")
        raw_rows += len(rows)
        source_counts[path.stem] = len(rows)
        if log.exists():
            _, logs = read_csv(log)
            for entry in logs:
                key = entry["product_id"]
                if entry["field_name"] == "ingredients_raw" and entry["verified"].lower() == "false" and not entry["normalized_value"]:
                    ingredient_failed.add(key)
                if entry["field_name"] in nutrients:
                    metadata[key, entry["field_name"]].append(entry)
        for row in rows:
            key = row["product_id"].strip()
            if not key:
                raise ValueError(f"Missing product ID: {path}")
            if key in ids:
                if ids[key] != row:
                    conflict.add(key)
                continue
            ids[key] = row
            merged.append(row)
    if conflict:
        raise ValueError(f"Conflicting duplicate product IDs: {sorted(conflict)}")
    dictionary, processed, groups = {}, [], defaultdict(list)
    variants = defaultdict(list)
    for raw in merged:
        name = re.sub(r"(?<![\w.])\d+(?:\.\d+)?\s*(?:kg|lb|g|㎏)(?!\w)", "", normalize(raw["product_name"]))
        variants[normalize(raw["brand"]), name.strip(" -()/")].append(raw["product_id"])
    duplicate_candidates = {key for group in variants.values() if len(group) > 1 for key in group}
    alias_map = {alias: canonical for canonical, aliases in ALIASES.items() for alias in aliases}
    for raw in merged:
        row = raw.copy()
        issues, labels, info, standardized = set(), set(), {}, []
        key = row["product_id"]
        for field in REQUIRED:
            if not row[field].strip():
                issues.add(f"missing:{field}")
        if key in duplicate_candidates:
            issues.add("possible_recipe_duplicate")
        if row["food_type"] != "dry":
            issues.add("food_type_review")
        try:
            datetime.fromisoformat(row["collected_at"])
        except ValueError:
            issues.add("invalid_collected_at")
        url = urlsplit(row["url"])
        if url.scheme not in {"http", "https"} or (url.hostname or "").removeprefix("www.") != row["source"].lower().removeprefix("www."):
            issues.add("source_url_review")
        row["life_stage"] = resolve_stage(row["life_stage"], row["product_name"], issues)
        for field in numeric:
            original = row[field].strip()
            number = finite(original)
            if original and (number is None or number < 0 or (field in percentage and number > 100)
                             or (field in {"weight_g", "kcal_per_kg", "kcal_per_cup"} and number == 0)):
                issues.add(f"physically_invalid:{field}")
                number = None
            row[field] = number
            if field not in nutrients or number is None:
                continue
            entries = [entry for entry in metadata[key, field] if finite(entry["normalized_value"]) == number]
            bases = {BASES.get(normalize(entry["nutrition_basis"]), "Unknown") for entry in entries} or {"Unknown"}
            basis = next(iter(bases)) if len(bases) == 1 else "Unknown"
            conditions = sorted({entry["condition"].upper() for entry in entries if entry["condition"]})
            current = {"basis": basis, "conditions": conditions,
                       "original_units": sorted({entry["original_unit"] for entry in entries if entry["original_unit"]}),
                       "verified": any(entry["verified"].lower() == "true" for entry in entries)}
            info[field] = current
            if len(bases) > 1:
                issues.add(f"ambiguous_basis:{field}")
            if field in percentage and basis == "Unknown":
                issues.add(f"unverified_basis:{field}")
            if field in percentage or field in {"kcal_per_kg", "kcal_per_cup"}:
                groups[field, basis, tuple(conditions)].append((key, number))
        if not info:
            continue
        if all(row[x] is not None for x in ("price", "weight_g", "price_per_100g")):
            if not math.isclose(row["price"] / row["weight_g"] * 100, row["price_per_100g"], abs_tol=.05, rel_tol=.005):
                issues.add("price_weight_mismatch")
        ingredients = raw["ingredients_raw"]
        if key in {"royalcanin_1255", "royalcanin_2220", "royalcanin_2437",
                   "royalcanin_3059", "royalcanin_3080", "royalcanin_3972"}:
            label = "혼합광물질류 합제(폴리인산나트륨 포함(0.35%)"
            corrected = ingredients.replace(label + ",", label + "),", 1)
            if corrected != ingredients:
                ingredients = corrected
                issues.add("ingredients:bracket_corrected")
        if key == "hills_science-diet-puppy-large-breed-dry":
            original = (
                "비타민제(비타민E,비타민C.DL-메티오닌, L-트레오닌,타우린, "
                "미량광물질류합제(황산제일철, (산화아연), L-트립토판,d-토코페롤,천연향료,L-카르니틴, 베타카로틴"
            )
            replacement = (
                "비타민제(비타민E, 비타민C), DL-메티오닌, L-트레오닌, 타우린, "
                "미량광물질류합제(황산제일철, 산화아연), L-트립토판, d-토코페롤, 천연향료, L-카르니틴, 베타카로틴"
            )
            if ingredients and ingredients.endswith(original):
                ingredients = ingredients.removesuffix(original) + replacement
                issues.add("ingredients:bracket_corrected")
        tokens, status = split_ingredients(ingredients)
        for token in tokens:
            term = ingredient_key(token)
            canonical = alias_map.get(term, "")
            tags = classify(term)
            labels.update(tags)
            standardized.append(canonical or None)
            if term not in dictionary:
                dictionary[term] = {"ingredient_key": term, "example_raw": token, "standard_name": canonical,
                                    "status": "mapped" if canonical else "review", "occurrences": 0,
                                    "declared_allergens": json.dumps(tags, ensure_ascii=False)}
            dictionary[term]["occurrences"] += 1
        if status == "parsed" and (AMBIGUOUS.search(raw["ingredients_raw"]) or key in ingredient_failed):
            status = "review_source"
        if status != "parsed":
            issues.add(f"ingredients:{status}")
        row.update(ingredient_parse_status=status, ingredient_tokens=json.dumps(tokens, ensure_ascii=False),
                   ingredient_standardized=json.dumps(standardized, ensure_ascii=False),
                   unmapped_ingredient_count=sum(item is None for item in standardized),
                   declared_allergens=json.dumps(sorted(labels), ensure_ascii=False),
                   allergen_absence_status="unknown",
                   nutrition_metadata=json.dumps(info, ensure_ascii=False, sort_keys=True))
        processed.append((row, issues))
    issue_by_id = {row["product_id"]: issues for row, issues in processed}
    for (field, basis, condition), values in groups.items():
        if len(values) < 12 or basis == "Unknown":
            continue
        q1, _, q3 = quantiles([number for _, number in values], n=4, method="inclusive")
        if q3 > q1:
            for key, number in values:
                if not q1 - 3 * (q3 - q1) <= number <= q3 + 3 * (q3 - q1):
                    issue_by_id[key].add(f"statistical_outlier:{field}")
    for row, issues in processed:
        row["quality_flags"] = json.dumps(sorted(issues), ensure_ascii=False)
    result = [row for row, _ in processed]
    return columns, merged, result, dictionary, source_counts, raw_rows


def main(root=ROOT):
    columns, merged, processed, dictionary, counts, raw_rows = build(root)
    data = root / "data"
    allergens = [{"allergen_group": group, "declared_term": term, "rule": "positive_literal"}
                 for group, terms in ALLERGENS.items() for term in terms]
    write_csv(data / "interim/merged_raw.csv", columns, merged)
    write_csv(data / "processed/dogfood_processed.csv", list(processed[0]), processed)
    write_csv(data / "reference/ingredient_dictionary.csv", list(next(iter(dictionary.values()))),
              [dictionary[key] for key in sorted(dictionary)])
    write_csv(data / "reference/allergen_dictionary.csv", list(allergens[0]), allergens)
    print("RAW", raw_rows, "merged", len(merged), counts)
    print("Ingredients", len(dictionary), Counter(x["status"] for x in dictionary.values()))
    print("Parse status", Counter(x["ingredient_parse_status"] for x in processed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    main(parser.parse_args().root)
