"""R0 baseline: TF-IDF + 코사인 유사도 추천 (원재료 텍스트 기반).

입력: data/raw/*_raw.csv (이후 A의 통합 파일로 교체 예정)
흐름: 원재료 토큰화 -> TF-IDF -> 코사인 유사도 -> 회피 성분 필터 -> Top-N
"""
import glob
import re

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# 데이터 경로 (처음에는 내 브랜드만, 나중에 전체로 바꿔 쓴다)
FILES = sorted(glob.glob("data/raw/*_raw.csv"))
# FILES = ["data/raw/anf_raw.csv", "data/raw/acana_raw.csv"]

# 임시 회피 성분 사전. A의 ingredient_dictionary가 나오면 교체한다.
# 한 성분 아래에 한글·영어 표기를 함께 둔다 (데이터가 두 언어로 섞여 있음).
AVOID_KEYWORDS = {
    "닭": ["닭", "계육", "chicken"],
    "소고기": ["소고기", "쇠고기", "소기름", "소간", "beef"],
    "연어": ["연어", "salmon"],
    "오리": ["오리", "duck"],
    "양고기": ["양고기", "lamb"],
    "돼지고기": ["돼지", "pork"],
    "칠면조": ["칠면조", "turkey"],
    "계란": ["계란", "달걀", "egg"],
    "밀": ["밀", "소맥", "wheat"],
    "옥수수": ["옥수수", "corn"],
    "대두": ["대두", "콩단백", "soy"],
}


def load_data(files=FILES):
    df = pd.concat(
        [pd.read_csv(f, encoding="utf-8-sig") for f in files], ignore_index=True
    )
    df = df.dropna(subset=["ingredients_raw"]).reset_index(drop=True)
    return df


def tokenize(text):
    """원재료 문자열을 원료 토큰 리스트로 바꾼다.

    - 함량(17.5%) 제거
    - 괄호 안의 하위 원료도 별도 토큰으로 살림 (예: 동물성단백질(소, 연어, 닭))
    - 쉼표/괄호로 분리, 공백 정리, 소문자 통일
    """
    text = re.sub(r"\(?\s*\d+(\.\d+)?\s*%\s*\)?", " ", text)   # 함량 제거
    parts = re.split(r"[,()\[\]·/&]|\s{2,}", text)
    tokens = [re.sub(r"\s+", " ", p).strip().lower() for p in parts]
    return [t for t in tokens if t and len(t) > 1]


def build_model(df):
    vec = TfidfVectorizer(tokenizer=tokenize, lowercase=False, token_pattern=None)
    X = vec.fit_transform(df["ingredients_raw"])
    sim = cosine_similarity(X)
    return vec, X, sim


def contains_avoid(text, avoid):
    """회피 성분 포함 여부.

    한국어는 '정제닭기름', '가수분해닭고기분'처럼 글자가 붙어 쓰이므로 토큰 시작
    일치로는 놓친다. 그래서 키워드가 원문에 들어 있는지(부분 일치)로 판정한다.
    대신 '소'처럼 짧아서 '정제소금'에 걸리는 키워드는 사전에서 쓰지 않는다.
    """
    low = text.lower()
    for name in avoid:
        for kw in AVOID_KEYWORDS.get(name, [name]):
            if kw.lower() in low:
                return True
    return False


def recommend(df, sim, current_id, avoid=(), top_n=5):
    i = df.index[df["product_id"] == current_id][0]
    scores = pd.Series(sim[i], index=df.index).drop(i)
    ok = ~df.loc[scores.index, "ingredients_raw"].apply(lambda t: contains_avoid(t, avoid))
    top = scores[ok].sort_values(ascending=False).head(top_n)
    out = df.loc[top.index, ["product_id", "brand", "product_name"]].copy()
    out["score"] = top.round(3).values
    return out


if __name__ == "__main__":
    df = load_data()
    vec, X, sim = build_model(df)
    print("제품 수:", len(df), "| 어휘 수:", len(vec.vocabulary_))
    cur = df["product_id"].iloc[0]
    print("\n현재 사료:", cur)
    print(recommend(df, sim, cur, avoid=["닭"]).to_string(index=False))
