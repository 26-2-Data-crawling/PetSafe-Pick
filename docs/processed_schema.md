# 반려견 사료 전처리 스키마

## 일정

| 날짜 | 작업과 확인 기준 |
| --- | --- |
| 11월 30일 | 8개 브랜드 RAW를 통합하고 33개 컬럼, 결측, 중복, 단위, 영양 기준과 이상치 후보를 확인합니다. 원재료 사전과 알레르기 명시 원료의 1차 분류를 생성합니다. |
| 12월 1일 | 알레르기 분류에 영향을 줄 수 있는 미표준화 원재료를 우선 검토하고, 원재료 결측을 공식 자료 또는 수집 로그와 대조합니다. 알레르기 규칙의 오분류 여부를 검토하고, 최종 데이터의 활용 범위를 확정한 뒤 B·C 파트에 전달합니다. |
| 12월 2일 | 팀 피드백을 반영하고 분석·추천 입력 적합성을 확인합니다. PR 생성과 병합은 사용자 승인 후 진행합니다. |

## 재실행과 파일

프로젝트 루트에서 `python src/preprocessing/prepare_dogfood.py`를 실행하거나 `notebooks/preprocessing/dogfood_preprocessing.ipynb`의 셀을 순서대로 실행합니다. 입력은 브랜드별 RAW와 수집 로그입니다.

| 파일 | 내용 |
| --- | --- |
| `data/interim/merged_raw.csv` | RAW 33개 컬럼과 값의 순서를 유지한 통합본입니다. 같은 ID의 완전히 동일한 행은 하나로 합치고, 값이 충돌하는 ID는 오류로 보고합니다. |
| `data/processed/dogfood_processed.csv` | B·C 파트 전달용 전처리 CSV입니다. 공통 33개 컬럼 뒤에 아래 검증·원재료 컬럼 8개를 추가했습니다. |
| `data/reference/ingredient_dictionary.csv` | 검토 키, 원문 예시, 표준명, 매핑 상태, 출현 횟수 및 명시 알레르기 그룹입니다. |
| `data/reference/allergen_dictionary.csv` | 알레르기 분류 그룹과 검색하는 원문 표현입니다. |

CSV는 UTF-8-SIG로 저장합니다. 결측 수치는 빈칸입니다.

## 최종 데이터 검증

12월 7일 이슈 #17 기준으로 로얄캐닌은 `royalcanin_raw_fix.csv`와 수정 수집 로그를, 하림은 `harim_nutrition_fixed.csv`와 기존 수집 로그 및 열량 검증 자료를 사용합니다. 통합 RAW는 212종입니다. 전처리 단계에서 유효한 영양성분이 하나도 없는 로얄캐닌 5종과 내추럴코어 2종을 제외해 B·C 파트 전달본은 205종입니다. 이 중 로얄캐닌은 32종, 하림은 56종입니다. 전달본의 원재료 사전은 표준화 203개, 검토 715개입니다.

12월 2일에 12월 1일 예정 검증을 수행했습니다. 제품 212종의 ID 고유성, 공통 RAW 33개 컬럼 순서, 원재료 토큰과 표준명의 배열 길이를 확인했습니다. 영양성분 및 기준은 이전 검증 결과와 일치합니다.

## B·C 파트 사용 기준

- `missing` 18종은 하림 17종과 힐스 1종입니다. 수집 로그에는 각각 상세 HTML과 감지된 성분 영역에서 원재료 정보를 확보하지 못했다고 기록돼 있습니다. 임의로 채우지 않고 원재료가 확보될 때까지 원재료 기반 추천에서 제외합니다. 다른 항목을 분석할 때는 해당 항목의 품질 플래그와 결측 여부를 확인합니다.
- `review_source` 104종은 명시된 원료를 확인하는 데 사용할 수 있습니다. 추천에서 특정 원료가 없다고 판단하려면 별도 출처 확인이 필요합니다. 빈 `declared_allergens`와 `unknown`은 전체 제품에서 미함유 근거로 사용할 수 없습니다.
- 어유 표기 두 가지를 표준화했고, 피쉬 오일·피쉬오일·whitefish meal의 어류, 치킨윙팁의 닭, 돈지방의 돼지 표기를 규칙에 반영했습니다. 해당 제품에는 이미 같은 원료 그룹이 기록돼 있어 제품별 명시 그룹은 그대로입니다. 원재료 사전의 943개 표현 중 203개는 표준화, 740개는 검토 상태입니다.
- 최종 검토에서 `어류`를 `fish` 규칙에 추가하고, `옥수수글루텐`과 `완두콩단백`을 각각 `옥수수 글루텐`, `완두단백질`에 연결했습니다. 사전의 표준화 표현은 205개이며 검토 대상은 738개입니다.

## 전처리 추가 컬럼

| 컬럼 | 의미 |
| --- | --- |
| `ingredient_parse_status` | `parsed`는 파싱 성공, `missing`은 원재료 문구가 비어 있거나 유효한 토큰이 없는 상태, `unbalanced_brackets`는 괄호 불일치로 파싱할 수 없는 상태입니다. `review_source`는 파싱에 성공해 토큰이 생성됐으며, 원료 표현이 모호하거나 수집 로그에 미확인 기록이 있어 출처 검토가 필요한 상태입니다. |
| `ingredient_tokens` | 괄호 밖에서 구분한 원재료의 JSON 배열입니다. 보정한 7종은 보정 문구를 기준으로 분리하며, 수집 원문은 `ingredients_raw`에 보존합니다. 원재료 결측이나 괄호 불일치로 토큰을 만들지 못하면 빈 배열입니다. |
| `ingredient_standardized` | 원문 토큰과 같은 순서의 표준명 JSON 배열입니다. 미등록 항목은 null입니다. |
| `unmapped_ingredient_count` | 표준명이 없는 토큰 수입니다. 파싱 성공 여부는 별도로 확인합니다. |
| `declared_allergens` | 원재료명으로 확인할 수 있는 명시 원료 그룹의 JSON 배열입니다. |
| `allergen_absence_status` | 미함유가 확인되지 않은 상태를 `unknown`으로 표시합니다. |
| `nutrition_metadata` | 필드별 급여 기준, MIN/MAX 조건, 원본 단위, 수집 로그 검증 플래그를 담은 JSON 객체입니다. 최종 숫자와 일치한 로그를 연결합니다. |
| `quality_flags` | 필수값 결측, 원료·영양 기준 검토, 이상치 후보 등의 JSON 배열입니다. |

## 원재료 괄호 표기 대조

초기 `unbalanced_brackets` 7종의 공식 한국 상품 페이지를 대조했습니다. 로얄캐닌 6종은 사용자 결정에 따라 파싱할 때만 `0.35%)`를 `0.35%))`로 보정하고 `ingredients:bracket_corrected`를 기록합니다. `ingredients_raw`에는 수집 문구를 보존합니다.

| 제품 | 확인 결과 |
| --- | --- |
| [미니어처 슈나우저 어덜트](https://www.royalcanin.com/kr/dogs/products/retail-products/miniature-schnauzer-adult-2220) | 공식 원료 표기에도 폴리인산나트륨 함량 뒤 혼합광물질류 합제의 닫는 괄호가 빠져 있습니다. |
| [닥스훈트 퍼피](https://www.royalcanin.com/kr/dogs/products/retail-products/dachshund-puppy-2437) | 공식 원료 표기에도 폴리인산나트륨 함량 뒤 혼합광물질류 합제의 닫는 괄호가 빠져 있습니다. |
| [푸들 퍼피](https://www.royalcanin.com/kr/dogs/products/retail-products/poodle-puppy-3080) | 공식 원료 표기에도 폴리인산나트륨 함량 뒤 혼합광물질류 합제의 닫는 괄호가 빠져 있습니다. |
| [닥스훈트 어덜트](https://www.royalcanin.com/kr/dogs/products/retail-products/dachshund-adult-3059) | 공식 원료 표기에도 폴리인산나트륨 함량 뒤 혼합광물질류 합제의 닫는 괄호가 빠져 있습니다. |
| [요크셔테리어 퍼피](https://www.royalcanin.com/kr/dogs/products/retail-products/yorkshire-terrier-puppy-3972) | 공식 원료 표기에도 폴리인산나트륨 함량 뒤 혼합광물질류 합제의 닫는 괄호가 빠져 있습니다. |
| [포메라니안 어덜트](https://www.royalcanin.com/kr/dogs/products/retail-products/pomeranian-adult-1255) | 공식 원료 표기에도 폴리인산나트륨 함량 뒤 혼합광물질류 합제의 닫는 괄호가 빠져 있습니다. |
| [힐스 퍼피 라지 브리드 치킨 & 현미](https://www.hillspet.co.kr/dog-food/science-diet-puppy-large-breed-dry) | 공식 페이지에서 수집 당시 원재료 전문을 재확인하지 못했습니다. 비타민제와 미량광물질류합제의 범위를 확정하려면 동일 제품의 포장 표시가 필요합니다. |

힐스 1종은 사용자 지정 문구를 파싱에 적용하고 `ingredients:bracket_corrected`를 기록합니다. 비타민제는 비타민 C 뒤에서, 미량광물질류합제는 산화아연 뒤에서 닫습니다. 수집 원문은 `ingredients_raw`에 보존합니다. 보정 후 `unbalanced_brackets`는 0종이며, 보정한 7종은 `review_source`로 표시됩니다.

## 검증 기준

- 중량은 g, 영양성분 퍼센트는 0–100, 에너지는 kcal/kg 또는 kcal/cup, 가격은 KRW입니다. 원본 단위가 다를 수 있는 경우 로그의 원본 단위를 메타데이터에 보존합니다.
- 비유한 수치, 음수, 100%를 넘는 퍼센트, 0 중량·에너지는 전처리 결과에 결측으로 둡니다. 같은 성분·급여 기준·보증 조건이 확인된 12개 이상 표본에 3 IQR 기준을 적용하며 범위를 벗어난 값은 원본을 보존하고 검토 플래그를 추가합니다.
- Dry Matter, As Fed, Unknown 수치를 다른 기준으로 환산하지 않습니다. 확정 수분 데이터 없이 보증 상한만 사용할 경우 환산값을 검증할 수 없습니다. 성분을 비교할 때 메타데이터의 기준과 조건을 일치시켜야 합니다.
- 생애주기 표기 all_life_stages는 all로 통일합니다. RAW 분류가 제품명 첫머리의 명시적 생애주기와 충돌하면 전처리 값에 제품명 분류를 사용하고 `life_stage_conflict`를 남깁니다. 연령 하한이 함께 표기된 충돌 행은 전처리 값을 결측으로 둡니다. 같은 브랜드 안에서 용량을 뺀 제품명이 같은 행은 possible_recipe_duplicate로 표시합니다.
- 알레르기 분류는 표기된 원료의 양성 신호입니다. 표기가 모호하거나 누락된 제품, 분리하지 못한 원문, 미표준화 토큰은 추가 검증이 필요합니다. 빈 알레르기 목록이나 `unknown`을 미함유 판정에 사용하면 안 됩니다.
- 11월 30일 추가 검토에서는 미분류 표현을 출현 횟수 내림차순과 원재료 키 오름차순으로 정렬해 상위 20개를 확인했습니다. 혼합광물질류 합제, 미량광물질류합제(미네랄), 항산화제는 구성이나 출처가 구체적으로 표시되지 않아 검토 상태를 유지했습니다. 오일의 혼합 토코페롤 표기와 닭고기분의 천연향미제 표기는 표준명에도 보존했습니다.
- 결측 대체, 스케일링, 변수 선정은 B·C 모델링에서 수행합니다.
- 후속 원재료 검토에서 소맥피, 계육분, 가수분해 계육분, 생선기름(오메가3오일), 정제어유, 소기름, 옥수수 글루텐과 일치하는 표현을 표준화했습니다. 원료 표기에 있는 가수분해·정제 등의 가공 정보와 오메가3오일 표기는 보존합니다. 소맥피의 밀 분류를 포함해 표준화 전후 전체 제품의 명시 원료 그룹을 비교했습니다.
- 추가로 빈도가 높은 원료 표현 중 건조 로즈마리, 블루베리 분말, 비타민 A·D3 등 명칭을 확인할 수 있는 23개 표현을 표준화했습니다. 범위가 넓은 `squash`와 출처가 불명확한 `natural flavour`는 검토 상태로 유지했습니다.
- 재실행 검증에서 212종의 제품 ID가 고유하고, 전처리 CSV의 첫 33개 컬럼과 순서가 RAW 스키마와 일치하며, 표준화 전후 명시 원료 그룹이 동일함을 확인했습니다. 원재료 사전에는 고유 표현 943개 중 표준화 201개와 검토 742개가 있습니다. 원재료 출처 검토 109종과 원재료 결측 18종의 상태 및 영양성분 이상치 후보 11개 값의 플래그를 유지했습니다.

## 영양성분 이상치 후보 원본 대조

2026년 11월 30일 기준, 이상치 후보 11개 값은 힐스 한국 공식 상품 페이지 10개의 건물 기준(Dry Matter) 영양성분 표와 수집 로그에 모두 일치했습니다. 값과 단위를 유지하고 통계적으로 범위를 벗어났음을 나타내는 `statistical_outlier` 플래그를 보존했습니다. `nutrition_metadata.verified`는 기존 수집 로그의 검증 플래그이며, 이번 사후 대조 결과는 아래 표에 기록합니다.

| 공식 상품 페이지 | 항목 | 대조 일치값 (Dry Matter) |
| --- | --- | --- |
| [adult-light-small-paws-breed](https://www.hillspet.co.kr/dog-food/science-diet-adult-light-small-paws-breed-dry) | 조섬유 | 12.2% |
| [adult-oral-care](https://www.hillspet.co.kr/dog-food/science-diet-adult-oral-care-dry) | 조섬유 | 10.1% |
| [adult-salmon-brown-rice](https://www.hillspet.co.kr/dog-food/science-diet-adult-salmon-brown-rice-dry) | 오메가3 | 1.25% |
| [mature-adult-large-breed](https://www.hillspet.co.kr/dog-food/science-diet-mature-adult-large-breed-dry) | 조단백 | 18.7% |
| [mature-adult-small-bites](https://www.hillspet.co.kr/dog-food/science-diet-mature-adult-small-bites-dry) | 조단백 | 19% |
| [oral-adult-oral-care-small-mini](https://www.hillspet.co.kr/dog-food/science-diet-oral-adult-oral-care-small-mini-dry) | 조섬유 | 10.0% |
| [puppy-sensitive-stomach-skin-salmon-brown-rice](https://www.hillspet.co.kr/dog-food/science-diet-puppy-sensitive-stomach-skin-salmon-brown-rice-dry) | 조단백 | 30.7% |
| [puppy-small-bites](https://www.hillspet.co.kr/dog-food/science-diet-puppy-small-bites-dry) | 인 | 1.26% |
| [puppy-small-paws-breed](https://www.hillspet.co.kr/dog-food/science-diet-puppy-small-paws-breed-dry) | 인 | 1.31% |
| [senior-11-small-paws](https://www.hillspet.co.kr/dog-food/science-diet-senior-11-small-paws-dry) | 오메가3 | 1.2% |
| [adult-light-small-paws-breed](https://www.hillspet.co.kr/dog-food/science-diet-adult-light-small-paws-breed-dry) | 조지방 | 8.2% |
