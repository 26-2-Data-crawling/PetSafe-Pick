"""NOW FRESH 미국 성견용 사전 테스트의 저장 HTML과 영양성분 파싱."""

import re

from bs4 import BeautifulSoup

from part_a_common import notebook_output, percent, product, record, run

BRAND = "nowfresh"
SOURCE = "사이트테스트.ipynb"
SLUG = "grain-free-adult-recipe-with-turkey-salmon-duck"
POLICY = ("미국 이용약관의 사이트 자료 배포 제한. 첨부 대표 제품만 로컬 재현. "
          "https://nowfresh.com/en-us/legal-terms-conditions")
FIELDS = {"Moisture": "moisture", "Calcium": "calcium", "Phosphorus": "phosphorus",
          "Total Carbohydrate†": "carbohydrate", "Omega-3": "omega3", "Omega-6": "omega6"}


def extract_ingredients(source_dir):
    saved = notebook_output(source_dir, SOURCE, 10)
    paragraph = re.search(r'<p class="ingredientDetail_text[^"]*">.*?</p>', saved, re.S)
    if not paragraph:
        raise ValueError("원재료 HTML 단락 누락")
    # 저장 출력은 prettify()를 거쳤으므로 출력용 들여쓰기를 제거한다.
    soup = BeautifulSoup(re.sub(r"\n[ ]*", "", paragraph[0]), "html.parser")
    for dots in soup.select("span.dots"):
        dots.decompose()
    ingredients = soup.p.get_text(separator="").strip()
    expected = notebook_output(source_dir, SOURCE, 16).split("\n", 1)[1].strip()
    if ingredients != expected:
        raise ValueError("말줄임표 제거 결과와 저장 원재료가 일치하지 않습니다.")
    return ingredients


def collect(source_dir):
    ingredients = extract_ingredients(source_dir)
    metadata = notebook_output(source_dir, SOURCE, 18)
    name, sizes = [re.search(rf"^{label}: (.+)$", metadata, re.M)[1] for label in ("제품명", "용량")]
    pounds = float(re.search(r"(\d+(?:\.\d+)?)\s*lb", sizes)[1])
    row = product(f"nowfresh_{SLUG}", "nowfresh.com", "NOW FRESH", name,
                  f"https://nowfresh.com/en-us/dog-food/dry/{SLUG}",
                  life_stage="adult", sizes_raw=sizes, weight_g=round(pounds * 453.59237, 5),
                  ingredients_raw=ingredients)
    logs = []
    record(row, logs, "ingredients_raw", ingredients, "notebook_saved_html", note="셀 10과 셀 16 대조")
    record(row, logs, "weight_g", pounds, "calculation", unit="lb", note="첫 공식 옵션 × 453.59237")
    nutrition = notebook_output(source_dir, SOURCE, 12).split("Feeding Guide")[0]
    labels = "|".join(map(re.escape, [*FIELDS, "Protein", "Fat", "Dietary Fiber"]))
    matches = re.findall(rf"(?<!\w)({labels}) \((min|max)\) (\d+(?:\.\d+)?)%", nutrition)
    if len(matches) != 9:
        raise ValueError("사전 확인한 영양성분 표 9개 항목과 일치하지 않습니다.")
    for label, condition, value in matches:
        percent(row, logs, FIELDS.get(label), label, value, condition.upper(), "notebook_saved_html")
    calories = re.search(r"(\d+) kcal/cup \((\d+) g\)", notebook_output(source_dir, SOURCE, 11))
    if not calories or int(calories[2]) == 0:
        raise ValueError("공식 컵당 중량 또는 열량 누락")
    kcal, grams = map(int, calories.groups())
    row.update(kcal_per_cup=kcal, kcal_per_kg=round(kcal / grams * 1000, 2))
    record(row, logs, "kcal_per_cup", calories[0], "notebook_saved_html", unit="kcal/cup")
    record(row, logs, "kcal_per_kg", calories[0], "calculation", unit="kcal/cup",
           note="컵당 열량 ÷ 컵당 중량(g) × 1000")
    record(row, logs, "__policy__", "", "policy_review", verified=False, note=POLICY)
    return [row], logs


if __name__ == "__main__":
    run(BRAND, collect)
