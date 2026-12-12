# 🐶 PetSafe Pick

> 반려견의 알레르기 및 영양성분을 고려한 맞춤형 사료 추천 시스템

2026학년도 2학기 데이터 크롤링 기말 프로젝트

## 📌 프로젝트 소개

PetSafe Pick은 국내외 반려견 사료 브랜드의 공식 홈페이지에서
원재료 및 영양성분 데이터를 수집하고, 이를 분석하여 반려견의
특성과 알레르기 정보를 고려한 맞춤형 사료 추천을 제공하는 프로젝트입니다.

브랜드별로 상이한 데이터 구조와 영양성분 표기 방식을 표준화하고,
다양한 분석 및 추천 알고리즘을 비교하여 적합한 추천 방식을 선정하는
것을 목표로 합니다.

## 🎯 프로젝트 목표

- 국내외 반려견 사료 데이터 수집
- 공통 RAW 스키마 기반 데이터 통합 및 전처리
- 원재료 명칭 표준화 및 알레르기 정보 구축
- 탐색적 데이터 분석(EDA)
- 군집 분석을 통한 사료별 영양 특성 파악
- 4가지 추천 시스템 구현 및 비교
- 최종 추천 방식 선정
- Streamlit 기반 맞춤형 사료 추천 서비스 구현

## 📊 데이터 수집 범위

### 수집 대상

- 반려견 건식 주식 사료
- 생애주기별 사료 (퍼피, 어덜트, 시니어)
- 원재료 및 영양성분 정보가 제공되는 제품

### 제외 대상

- 고양이 사료
- 습식 사료
- 간식 및 영양제
- 세트 및 혼합 상품
- 동일 레시피의 용량별 중복 상품
- 처방식 사료 (일반 추천 대상에서 제외)

## 🔄 프로젝트 진행 과정

1. 데이터 수집 사이트 선정 및 사전 검증
2. 브랜드별 데이터 크롤링
3. 공통 RAW 스키마 기반 데이터 통합
4. 데이터 전처리 및 원재료 표준화
5. 탐색적 데이터 분석 및 시각화
6. 군집 분석 모델 구현 및 비교
7. 추천 시스템 구현 및 비교
8. 최종 분석 및 추천 방식 선정
9. Streamlit 웹 서비스 구현
10. 최종 테스트 및 결과 발표

## 🛠️ 기술 스택

| 분야 | 기술 |
| --- | --- |
| Language | Python 3.11 |
| Crawling | Requests, BeautifulSoup, Playwright |
| OCR | PaddleOCR, PaddlePaddle, Pillow |
| Data Processing | Pandas, NumPy |
| Data Analysis | Scikit-learn, SciPy |
| Visualization | Matplotlib, Seaborn |
| Web Application | Streamlit |
| Development | VSCode, Jupyter Notebook, Anaconda |
| Collaboration | GitHub, Notion |

※ 기술 스택은 프로젝트 진행 과정에서 변경 및 추가될 수 있습니다.

## 👥 팀원 및 역할

| 팀원 | 파트 | 주요 담당 업무 |
| --- | --- | --- |
| 이민서 | A | 데이터 수집, 데이터 통합, 전처리, 원재료 표준화, Streamlit 구현 |
| 이서윤 | B | 데이터 수집, EDA, 시각화, 군집 분석 |
| 이윤지 | C | 데이터 수집, 추천 시스템 구현 및 비교 |

## 📅 프로젝트 일정

| 일정 | 주요 작업 |
| --- | --- |
| ~ 2026.12.02 | 데이터 수집, 전처리 및 사전 모델 테스트 |
| 2026.12.03 ~ 2026.12.13 | 데이터 분석, 군집 분석, 추천 시스템 구현 및 비교 |
| 2026.12.14 ~ 2026.12.15 | Streamlit 연동 및 최종 테스트 |
| 2026.12.16 | 최종 발표 |

## 📂 프로젝트 폴더 구조

```text
PetSafe-Pick/
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   └── issue.md
│   └── PULL_REQUEST_TEMPLATE.md
├── data/
│   ├── raw/
│   ├── interim/
│   ├── processed/
│   └── reference/
├── notebooks/
│   ├── crawling/
│   ├── preprocessing/
│   ├── analysis/
│   └── recommendation/
├── src/
│   ├── crawling/
│   ├── preprocessing/
│   ├── analysis/
│   └── recommendation/
├── app/
│   ├── app.py
│   └── assets/
├── outputs/
│   ├── figures/
│   ├── models/
│   └── reports/
├── docs/
├── tests/
├── .gitignore
├── requirements.txt
├── requirements-ocr.txt
└── README.md
```

## 💻 개발 환경 설정

### 1. Repository Clone

```bash
git clone <Repository URL>
cd PetSafe-Pick
```

### 2. Conda 가상환경 생성

```bash
conda create -n petsafe python=3.11 -y
conda activate petsafe
```

### 3. 웹 실행 의존성 설치

```bash
pip install -r requirements.txt
```

### 4. Streamlit 실행

프로젝트 루트에서 실행합니다. 첫 추천 모델 준비 시 Hugging Face에서 다국어 MiniLM 모델을 내려받을 수 있도록 인터넷 연결이 필요합니다.

```bash
streamlit run app/app.py
```

현재 먹는 사료를 선택하고, 필요하면 피하고 싶은 원료를 선택합니다. R3는 현재 사료와 원재료·영양성분이 비슷하고 제품에 표시된 생애주기가 일치하는 후보에 높은 점수를 부여해 최대 3개를 보여줍니다.

### 5. Playwright 브라우저 설치 (크롤링 시)

```bash
python -m playwright install chromium
```

### 6. OCR 라이브러리 설치 (필요 시)

```bash
pip install -r requirements-ocr.txt
```

## 🤝 협업 규칙

- 작업 시작 전 Issue를 생성합니다.
- 작업 유형에 맞는 Label을 지정합니다.
- Issue 단위로 작업 브랜치를 생성합니다.
- 작업 완료 후 Pull Request를 생성합니다.
- 팀원 리뷰를 거친 후 main 브랜치에 병합합니다.
- main 브랜치에 직접 Push하지 않습니다.
- 공통 RAW 스키마 및 Git 컨벤션을 준수합니다.
- 프로젝트 일정 및 회의록은 Notion에서 관리합니다.

## 📝 프로젝트 관련 문서

| 문서 | 설명 |
| --- | --- |
| [RAW Schema](docs/raw_schema.txt) | 공통 데이터 스키마 및 수집 규칙 |
| [Crawling Strategy](docs/crawling_strategy.md) | 브랜드별 크롤링 전략 |
| [Git Convention](docs/convention.md) | 브랜치 및 커밋 컨벤션 |

※ 세부 문서는 프로젝트 진행에 따라 업데이트됩니다.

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

## ⚠️ 데이터 수집 및 검증 원칙

- 데이터 수집 전 robots.txt 및 이용약관을 확인합니다.
- 웹사이트에 과도한 요청을 보내지 않습니다.
- 데이터의 출처 및 수집 일시를 기록합니다.
- 제공되지 않는 값은 임의로 추정하지 않습니다.
- OCR 결과는 원본 이미지와 대조하여 검증합니다.
- 데이터의 중복, 결측치 및 단위를 확인합니다.
- 원재료 정보가 불완전한 제품은 알레르기 안전 추천에서 제외합니다.

---

본 프로젝트는 교육 및 데이터 분석 실습을 목적으로 진행되며,
사료 추천 결과는 전문적인 수의학적 진단이나 처방을 대체하지 않습니다.
