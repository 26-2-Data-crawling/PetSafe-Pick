# A 파트 크롤링 재현 안내

[프로젝트 README](../README.md) · [RAW 스키마](raw_schema.txt) · [전처리 스키마](processed_schema.md)

## 수집 및 검증 원칙

- 수집 전에 사이트의 이용약관과 `robots.txt`를 확인하고 요청 간격을 지킵니다.
- 출처 URL과 수집 시각을 기록합니다.
- 결측값은 비워 두고 제품 중복, 단위, 보증성분의 표시 기준을 확인합니다.
- OCR 결과는 원본 이미지와 대조해 검증합니다.

## A 파트 대표 제품 재현

`notebooks/crawling/`의 브랜드별 노트북이나 아래 Python 스크립트를 실행합니다. Python 3.11과 기존 `paddle_ocr` 환경을 사용합니다. NOW FRESH는 BeautifulSoup, 네츄럴코어는 BeautifulSoup과 Pillow가 필요합니다.

```powershell
conda activate paddle_ocr
$source = '../SkillBridge/src'
$output = 'data/interim/part_a'
python src/crawling/royalcanin.py --source-dir $source --output-dir $output
python src/crawling/nowfresh.py --source-dir $source --output-dir $output
python src/crawling/naturalcore.py --source-dir $source --output-dir $output
```

`--source-dir`에는 사전 테스트 노트북, 네츄럴코어 목록·후보 CSV, OCR 원본 및 크롭 이미지가 있는 디렉터리를 지정합니다. `data/reference/naturalcore_label_review.json`에는 수동 대조한 원문, 출처 이미지, 크롭 좌표 및 라벨에서 읽은 일부 값을 기록했습니다. 결과 재생성에는 기존 RAW CSV를 입력으로 사용하지 않습니다.

| 브랜드 | 대표 자료 처리 |
| --- | --- |
| 로얄캐닌 | 저장된 국내 상세 출력에서 원재료와 등록성분 7개 추출 |
| NOW FRESH | 미국 저장 HTML의 접힌 원재료 복원, 보증치 추출, 컵당 열량 환산 |
| 네츄럴코어 | 목록과 후보의 상품번호 대조, 6개 크롭 재현, 저장된 OCR·HTML과 수동 라벨 대조 |

스크립트는 RAW와 로그를 UTF-8-SIG CSV로 저장합니다. 기존 파일이 있으면 새 출력 폴더를 지정합니다. `collected_at`은 재실행 시각이며 원래 웹에서 수집한 시각은 확인되지 않았습니다.

대표 노트북의 입력은 첨부 자료의 7종입니다. 네츄럴코어 대표 실행은 기존 OCR 출력을 읽고 크롭 좌표를 재검증합니다.

### A 파트 상품 목록 일괄 처리

공식 목록 HTML을 페이지별로 확보한 뒤 상세 URL 후보 CSV를 생성합니다. 목록이 여러 페이지면 입력에 모두 넣습니다.

```powershell
python src/crawling/part_a_discovery.py nowfresh --nowfresh-locale en catalog/page-1.html --output catalog/nowfresh.csv
python src/crawling/part_a_catalog.py nowfresh --nowfresh-locale en --manifest catalog/nowfresh.csv --output-dir data/interim/part_a/catalog
```

후보 CSV에서 `kind`를 검토합니다. 반려견 건식 주식은 `dry`로, 제외 대상은 `wet`, `treat`, `prescription`, `cat`, `supplement`, `sample`, `bundle` 중 맞는 값으로 표시합니다. 용량만 다른 상품에는 동일한 `recipe_id`를 지정하고 대표 옵션을 먼저 배치합니다. `html_path`와 그 밖의 파일 경로는 CSV가 있는 폴더 기준입니다. 공식 근거가 있는 생애주기는 `life_stage`와 `life_stage_evidence`에, 네츄럴코어 가격·중량의 옵션 일치가 확인된 경우 `price_option_verified`에 `yes`를 기록합니다.

NOW FRESH와 네츄럴코어는 사이트 약관상 이용 범위에서만 공통 목록 스크립트의 `--list-url`과 상세 스크립트의 `--fetch`를 사용합니다. 목록 페이지가 여러 개면 `--list-url`을 페이지별로 지정합니다. `--fetch`는 검토한 후보 중 `html_path`가 비어 있는 상세 페이지를 요청하고 로컬 캐시에 저장합니다. 네츄럴코어에는 `--chromium` 옵션으로 Playwright Chromium을 지정할 수 있습니다. 차단 응답에서는 해당 사이트 요청을 중단합니다. 로얄캐닌은 아래의 전용 스크립트 또는 공통 로컬 HTML 처리 경로를 사용합니다.

`--cached`는 해당 URL의 로컬 HTML을 사용해 네트워크 요청 없이 RAW를 다시 생성합니다. NOW FRESH 목록의 Next.js 내장 상품 데이터에서 일반 건식과 Good Gravy 봉지 제품을 읽습니다. 최종 국제판 수집에는 목록과 상세 명령 모두 `--nowfresh-locale en`을 지정합니다. 공식 목록 주소는 `https://nowfresh.com/en/dog-food/dry`입니다. 기존 미국판 대표 노트북 재현은 원래 첨부 자료의 `/en-us`를 사용합니다.

네츄럴코어의 `--ocr`은 로컬 `image_path`를 읽습니다. `ingredient_crop`과 선택적인 `nutrition_crop`은 `left,top,right,bottom` 순서의 상대 좌표입니다. `ocr_lang`은 `korean` 또는 `en`을 지원합니다. OCR 결과는 로그에서 원본과 대조한 후 전사본 파일을 `ingredients_verified_path`에 지정합니다. 검증된 원재료가 없는 행은 실패 로그에 기록합니다. 이미지에서 대조한 영양성분은 `nutrition_verified_path`의 JSON 배열로 전달합니다. 예를 들어 `[{"field":"calcium","value":0.9,"original":"칼슘 0.9% 이상","unit":"%","condition":"MIN","basis":"Unknown"}]`를 사용합니다. 공식 HTML 보증치가 있으면 이를 우선합니다.

네츄럴코어 상세 로그에서 `__image_candidate__`를 확인할 수 있습니다. 현행 정책이 허용하는 경우 검토한 후보 URL을 `image_url`에 기록하고 `--fetch --ocr`로 실행하면 이미지 호스트 접근 규칙 확인과 파일 검증 후 로컬 이미지 캐시에 저장합니다.

네츄럴코어의 사전 선별 후보를 공식 목록과 대조하고 상세 HTML을 확보하려면 다음 명령을 실행합니다. 첫 실행에서는 HTML에서 확인한 값과 이미지 후보를 기록합니다. 나머지 목록의 품목 범위, 용량별 중복 여부 및 이미지 원문을 대조한 후 최종 RAW를 확정합니다.

```powershell
$catalog = 'data/interim/part_a/naturalcore_catalog'
python src/crawling/naturalcore_candidates.py --reviewed ../SkillBridge/src/naturalcore_target_products.csv --output "$catalog/naturalcore_reviewed_candidates.csv"
python src/crawling/part_a_catalog.py naturalcore --manifest "$catalog/naturalcore_reviewed_candidates.csv" --fetch --output-dir $catalog
```

첨부 원본과 현재 라벨의 일치 여부는 `naturalcore_label_audit.py`로 확인합니다. 해시가 다르면 이미지의 RGB 픽셀을 비교합니다. 한 제품의 상세 이미지가 여러 장이면 첨부 원본에 해당하는 일치 행을 찾습니다. 불일치 행과 사전 원본이 없는 제품은 라벨 대조가 필요합니다.

```powershell
python src/crawling/naturalcore_label_audit.py --collection-log "$catalog/naturalcore_collection_log.csv" --original-dir ../SkillBridge/src --output "$catalog/naturalcore_label_audit.csv"
```

HTML 보증성분이 없는 제품은 위 대조 명령에 `--missing-nutrition`을 추가합니다. `naturalcore_nutrition_review.py`는 이미지 목록과 `data/reference/naturalcore_nutrition_crops.json` 좌표로 라벨 크롭 및 OCR 초안을 생성합니다. 육안 대조가 끝난 수치는 `data/reference/naturalcore_nutrition_label_review.json`에 기록하고 `--reviewed` 및 `--review-log` 옵션으로 검증 로그를 저장합니다.

원재료는 같은 스크립트에 `--field ingredients`를 지정해 크롭과 OCR 초안을 생성합니다. 제품별 좌표는 `naturalcore_ingredient_crops.json`, 공식 원본 전사는 `naturalcore_ingredient_review.json`에 보관합니다. 이미 대조한 원본 5종은 파일 일치 검증 기록을 통해 재사용합니다. 아래 명령은 원문과 연결된 제품만 출력하고, 전성분을 찾지 못한 제품 및 전체 목록의 제외 근거를 로그에 남깁니다.

```powershell
python src/crawling/naturalcore_finalize.py --reviews data/reference/naturalcore_ingredient_review.json --unavailable data/reference/naturalcore_ingredient_unavailable.json --output-dir data/interim/part_a/naturalcore_final_check
```

### 로얄캐닌 한국 공식 사이트맵

수업의 수집 허용 범위와 사이트에서 적용되는 약관을 구분합니다. [Mars 공통 약관](https://www.mars.com/legal)의 한국 상품 페이지 적용 여부는 미확인입니다. 적용되는 사이트 정책을 확인한 범위에서 아래 명령으로 사이트맵 수집을 실행할 수 있습니다. 기존 대표 RAW를 보존할 별도 출력 경로를 지정합니다.

```powershell
python src/crawling/royalcanin.py --live --interval 5 --output-dir data/interim/part_a/royalcanin_sitemap
```

한국 사이트맵에서 일반 반려견 상품 상세 후보를 추출합니다. 상품 머리말의 공식 건식 표기와 제외 표시를 확인하고, 유형이 불명확한 후보는 검토 로그로 보냅니다. 제품명에서 용량을 제외하고 원재료와 등록성분 수치·조건이 일치하는 경우에 중복으로 기록합니다. 파싱 실패, 수집 중단 및 제외 사유는 별도 로그에 남습니다. 403·429에서는 후속 요청을 보내지 않습니다. 서버가 같은 상품 주소의 퍼센트 인코딩 대소문자만 바꾸도록 안내한 경우에 한해 robots 규칙과 요청 간격을 적용해 `curl.exe`로 해당 표기를 한 번 요청합니다. 노트북의 라이브 셀은 기본값이 꺼져 있습니다.

중단된 실행을 이어서 처리할 때는 기존 RAW·로그 폴더를 `--resume-dir`로, 새 저장 위치를 `--output-dir`로 지정합니다. `--retry-review`를 함께 사용하면 파서 개선 후 기존 검토 항목을 다시 확인합니다.
