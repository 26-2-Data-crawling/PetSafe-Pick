"""로얄캐닌 미니 어덜트의 저장된 한국 상세 출력 파싱."""

import re

from part_a_common import korean_percentages, notebook_output, product, record, run

BRAND = "royalcanin"
SOURCE = "사이트테스트.ipynb"
URL = "https://www.royalcanin.com/kr/dogs/products/retail-products/mini-adult-3001"
POLICY = "Mars 이용약관 5절 자동 접근 제한. 첨부 노트북 저장 출력만 사용. https://www.mars.com/legal"


def collect(source_dir):
    source = notebook_output(source_dir, SOURCE, 2).split("===== 등록성분량 =====")[0]
    source = source.split("===== 사용한 원료의 명칭 =====", 1)[-1]
    sections = re.search(
        r"사용한 원료의 명칭\s*(.*?)\s*등록성분량\s*(.*?)(?=※|급여가이드|$)", source, re.S
    )
    if not sections:
        raise ValueError("셀 2의 원재료 및 등록성분 구간을 찾지 못했습니다.")
    ingredients, nutrition = (section.strip() for section in sections.groups())
    expected = notebook_output(source_dir, SOURCE, 3).split("\n", 1)[1].strip()
    if ingredients != expected:
        raise ValueError("원재료와 사전 검증 출력이 일치하지 않습니다.")
    row = product("royalcanin_3001", "www.royalcanin.com", "Royal Canin", "미니 어덜트",
                  URL, life_stage="adult", ingredients_raw=ingredients)
    logs = []
    record(row, logs, "ingredients_raw", ingredients, "notebook_saved_html",
           note="사이트테스트.ipynb 셀 2와 셀 3 대조")
    korean_percentages(row, logs, nutrition, "notebook_saved_html")
    if sum(item["original_unit"] == "%" for item in logs) != 7:
        raise ValueError("사전 확인한 등록성분 7개와 일치하지 않습니다.")
    record(row, logs, "__policy__", "", "policy_review", verified=False, note=POLICY)
    return [row], logs


if __name__ == "__main__":
    run(BRAND, collect)
