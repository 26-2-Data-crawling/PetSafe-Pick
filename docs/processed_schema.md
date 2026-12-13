# 반려견 사료 전처리 스키마

[최종 전처리 CSV](../data/processed/dogfood_processed.csv)는 [RAW 스키마](raw_schema.txt)의 33개 컬럼에 아래 8개를 추가한 데이터입니다. CSV는 UTF-8-SIG로 저장하며, 결측 수치는 빈칸으로 둡니다.

| 추가 컬럼 | 의미 |
| --- | --- |
| `ingredient_parse_status` | `parsed`는 파싱 성공, `missing`은 원재료 결측, `unbalanced_brackets`는 괄호 불일치, `review_source`는 파싱 후 원료 출처 확인이 필요한 상태입니다. |
| `ingredient_tokens` | 괄호 밖 구분자로 나눈 원재료의 JSON 배열입니다. 수집 원문은 `ingredients_raw`에 보존합니다. |
| `ingredient_standardized` | 원재료 토큰과 같은 순서로 저장한 표준명 JSON 배열입니다. 미등록 항목은 `null`입니다. |
| `unmapped_ingredient_count` | 표준명이 없는 원재료 토큰 수입니다. |
| `declared_allergens` | 원재료 표기에서 확인한 알레르기 분류 그룹의 JSON 배열입니다. |
| `allergen_absence_status` | 미함유가 확인되지 않은 경우 `unknown`으로 기록합니다. |
| `nutrition_metadata` | 영양성분별 표시 기준, `MIN`·`MAX` 조건, 원본 단위와 수집 로그의 검증 상태를 담은 JSON 객체입니다. |
| `quality_flags` | 결측, 원료 및 영양 표시 기준 검토, 이상치 후보를 기록한 JSON 배열입니다. |

## 결측과 검증 기준

- 통합 RAW 212종 중 유효한 영양성분이 하나도 없는 7종을 제외해 전처리 CSV는 205종입니다. 웹 추천에서는 이 중 원재료 원문이 없는 18종을 제외합니다.
- 같은 제품 ID의 동일한 행은 하나로 합칩니다. 같은 ID에 서로 다른 값이 있으면 오류로 보고합니다.
- 영양성분 수치는 표시 기준(`As Fed`, `Dry Matter`, `Unknown`)과 보증 조건을 함께 확인합니다. 비유한 수치, 음수, 100%를 초과하는 비율은 결측으로 처리합니다.
- 원료 표기가 모호하면 제조사 자료를 확인합니다. 빈 `declared_allergens`와 `unknown`은 미함유 판단에 사용할 수 없습니다.

전처리를 다시 실행하려면 프로젝트 루트에서 `python src/preprocessing/prepare_dogfood.py`를 실행합니다.
