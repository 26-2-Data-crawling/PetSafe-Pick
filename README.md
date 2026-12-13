# 🐶 PetSafe Pick

**현재 먹는 사료와 비슷한 반려견 건식 사료를 최대 3개 추천합니다.**

2026학년도 2학기 데이터 크롤링 기말 프로젝트입니다. 8개 브랜드의 공식 페이지에서 모은 원재료와 영양성분을 통합하고, 영양성분 군집 분석과 추천 방식 비교를 거쳐 Streamlit 앱을 구현했습니다.

## 웹 실행

Python 3.11 환경을 기준으로 프로젝트 루트에서 실행합니다.

```bash
git clone https://github.com/26-2-Data-crawling/PetSafe-Pick.git
cd PetSafe-Pick
python -m pip install -r requirements.txt
python -m streamlit run app/app.py
```

브라우저에서 터미널에 표시된 주소를 엽니다. 기본 주소는 [localhost:8501](http://localhost:8501)입니다. 첫 실행 시 다국어 MiniLM 모델을 다운로드하므로 인터넷 연결이 필요하며, 모델과 추천 점수표를 준비하는 데 시간이 걸릴 수 있습니다.

1. 브랜드 버튼으로 제품 목록을 좁히거나 상품명을 검색해 **현재 먹는 사료**를 선택합니다.
2. 필요하면 닭고기, 달걀 등 **피하고 싶은 원료**를 여러 개 선택합니다.
3. **사료 추천 받기**를 누르면 최대 3개 제품과 공통원료, 추천 이유를 볼 수 있습니다. URL이 있는 제품은 상세 페이지로 바로 이동할 수 있습니다.

## 데이터와 분석 결과

| 구분 | 규모 | 설명 |
| --- | ---: | --- |
| 통합 RAW | 212개 제품 | 8개 브랜드의 반려견 건식 주식 사료 |
| 최종 전처리 | 205개 제품 | 영양성분이 모두 누락된 7개 제품 제외 |
| 웹 추천 목록 | 187개 제품 | 원재료 원문이 없는 18개 제품 제외 |
| 최종 군집 분석 | 164개 제품 · 7개 브랜드 | 최종 분석에 사용한 영양성분 5개가 모두 있는 제품 |

수집 범위는 ANF, 아카나, 하림펫푸드, 힐스 사이언스 다이어트, 오리젠, 로얄캐닌, 나우 프레쉬, 네츄럴코어의 일반 반려견 건식 주식 사료입니다. 습식, 간식, 영양제, 처방식, 고양이 사료 및 용량만 다른 중복 제품은 수집 범위에서 제외했습니다.

로얄캐닌은 한국 사이트맵에서 상품 상세 페이지를 찾아 원재료와 영양성분을 추출했습니다. 나우 프레쉬는 상세 HTML에서 원재료와 보증성분을 읽었습니다. 네츄럴코어는 이미지로 제공된 제품 라벨을 OCR로 읽고 원본과 대조했습니다. [브랜드별 수집 노트북](notebooks/crawling)

**영양성분 군집 분석**은 조단백, 조지방, 조섬유, 칼슘, 인을 표준화한 뒤 PCA 4차원과 K-means(`k=3`)를 적용했습니다. 군집은 일반·저미네랄형 115개, 고단백·고지방·고미네랄형 28개, 고섬유·저지방형 21개입니다. 이 결과는 사료의 영양 특성을 해석하고 추천 결과를 비교할 때 참고했습니다. [최종 분석 노트북](notebooks/analysis/dogfood_clustering_final.ipynb) · [군집 요약](outputs/analysis/cluster_summary.csv)

## 추천 방식

| 방식 | 순위에 반영한 요소 |
| --- | --- |
| R0 | TF-IDF 기반 원재료 유사도 |
| R1 | 다국어 Sentence-BERT 기반 원재료 의미 유사도 |
| R2 | R1의 원재료 유사도와 영양성분 유사도 |
| **R3** | **R2의 유사도와 제품에 표시된 생애주기 일치 점수** |

웹은 **R3**를 사용합니다. 현재 사료를 기준으로 다른 사료의 원재료·영양성분을 비교하고, 제품에 표시된 생애주기의 일치 정도를 점수에 반영합니다. 현재 먹는 사료와 선택한 회피 원료가 제품 정보에 명시된 후보를 제외한 뒤, 높은 점수순으로 최대 3개를 표시합니다.

상위 5개 후보를 사용한 비교 실험에서는 R3에 브랜드 상한 3개를 적용했을 때 현재 사료와 같은 브랜드의 비율이 **68.8%에서 51.6%로** 줄었습니다. 이 수치는 상위 5개 실험의 결과이며, 웹의 상위 3개에는 같은 브랜드가 모두 나올 수 있습니다. 비교는 브랜드 편중과 생애주기 일치 등의 지표를 바탕으로 했으며, 실제 급여 결과를 이용한 추천 정확도는 측정 범위 밖입니다. [추천 비교표](outputs/recommendation/comparison.csv)

> 회피 원료 필터는 제품에 명시된 원재료를 기준으로 적용됩니다. 원료가 표기에 없거나 수집 정보가 불완전한 경우, 제조사 공식 정보와 포장 라벨에서 확인해 주세요. 영양성분의 표시 기준과 결측 상태도 제품에 따라 다릅니다. 본 앱은 교육용입니다.

## 폴더 구조

```text
PetSafe-Pick/
├── app/                   # Streamlit 웹 앱
├── .streamlit/            # 웹 테마 설정
├── data/
│   ├── raw/               # 브랜드별 수집 원본과 수집 로그
│   ├── interim/           # 브랜드별 데이터를 합친 중간 결과
│   ├── processed/         # 분석과 추천에 사용하는 전처리 데이터
│   └── reference/         # 원재료·알레르기 사전과 검증 자료
├── src/
│   ├── crawling/          # 브랜드별 사료 수집 스크립트
│   ├── preprocessing/     # 데이터 통합과 표준화 코드
│   └── recommendation/    # R0~R3 구현과 비교 실험 코드
├── notebooks/
│   ├── crawling/          # 브랜드별 수집 재현 노트북
│   ├── preprocessing/     # 전처리 및 검증 노트북
│   └── analysis/          # 탐색적 분석과 최종 군집 분석 노트북
├── outputs/
│   ├── analysis/          # 군집 분석 결과표와 시각화
│   └── recommendation/    # 추천 방식 비교 결과표
├── docs/                  # RAW·전처리 데이터 스키마
└── tests/                 # 수집 및 데이터 처리 검증 테스트
```

## 주요 파일

| 위치 | 내용 |
| --- | --- |
| [`app/app.py`](app/app.py) | Streamlit 입력 화면, R3 호출, 추천 카드 |
| [`src/recommendation/recsys.py`](src/recommendation/recsys.py) | R0~R3 구현 및 최종 추천 함수 |
| [`data/processed/dogfood_processed.csv`](data/processed/dogfood_processed.csv) | 분석·추천용 전처리 데이터 |
| [`outputs/analysis/dogfood_clusters.csv`](outputs/analysis/dogfood_clusters.csv) | 제품별 최종 군집 |
| [`outputs/recommendation/comparison.csv`](outputs/recommendation/comparison.csv) | 추천 방식 비교 결과 |
| [RAW 스키마](docs/raw_schema.txt) · [전처리 스키마](docs/processed_schema.md) | 데이터 구조, 원재료 표준화, 결측 및 검증 기준 |

주요 기술은 Python, Pandas, scikit-learn, Sentence Transformers, Streamlit입니다. 수집 단계에서는 Requests, BeautifulSoup, Playwright와 PaddleOCR을 사용했습니다.

## 팀원

| 이름 | 담당 |
| --- | --- |
| 이민서 | 데이터 수집·통합·전처리, 원재료 표준화, Streamlit 구현 |
| 이서윤 | 데이터 수집, 탐색적 데이터 분석·시각화, 영양성분 군집 분석 |
| 이윤지 | 데이터 수집, 추천 방식 구현·비교 |
