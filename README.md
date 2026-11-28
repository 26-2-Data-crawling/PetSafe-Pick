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

### 3. 공통 라이브러리 설치

```bash
pip install -r requirements.txt
```

### 4. Playwright 브라우저 설치 (필요 시)

```bash
python -m playwright install chromium
```

### 5. OCR 라이브러리 설치 (필요 시)

```bash
pip install -r requirements-ocr.txt
```

### 6. Streamlit 실행 (구현 완료 후)

```bash
streamlit run app/app.py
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
| [RAW Schema](docs/raw_schema.md) | 공통 데이터 스키마 및 수집 규칙 |
| [Crawling Strategy](docs/crawling_strategy.md) | 브랜드별 크롤링 전략 |
| [Git Convention](docs/convention.md) | 브랜치 및 커밋 컨벤션 |

※ 세부 문서는 프로젝트 진행에 따라 업데이트됩니다.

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
