"""PetSafe Pick 추천 R0~R3 (A의 전처리 데이터 data/processed/dogfood_processed.csv 기반).

R0: TF-IDF + 코사인          (원재료 텍스트)
R1: Sentence-BERT           (원재료 의미)
R2: R1 + 영양 유사도
R3: R2 + 생애주기 일치
공통: 회피 알레르기 필터(declared_allergens)를 먼저 적용한다.
"""
import json
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

PATH = "data/processed/dogfood_processed.csv"
ALLERGENS = ["beef", "chicken", "duck", "turkey", "lamb", "pork", "fish", "shellfish",
             "egg", "dairy", "wheat", "corn", "soy"]
NUTRI_COLS = ["crude_protein", "crude_fat", "crude_fiber", "crude_ash", "moisture"]
MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"


def load_data(path=PATH):
    d = pd.read_csv(path, encoding="utf-8-sig")
    for c in ("ingredient_tokens", "ingredient_standardized", "declared_allergens"):
        d[c] = d[c].apply(json.loads)
    d = d[d["ingredients_raw"].notna()].reset_index(drop=True)   # 원재료 없는 제품은 후보 제외
    d["doc"] = [make_doc(t, s) for t, s in zip(d["ingredient_tokens"], d["ingredient_standardized"])]
    return d


def _clean(t):
    t = re.sub(r"\(?\s*\d+(\.\d+)?\s*%\s*\)?", " ", t)       # 함량 제거
    return re.sub(r"\s+", " ", t).strip().lower()


def make_doc(tokens, standardized):
    """표준 이름이 있으면 그것을, 없으면 정리한 원본 토큰을 쓴다."""
    return [s if s else _clean(t) for t, s in zip(tokens, standardized) if (s or _clean(t))]


# ---------- 텍스트 유사도 ----------
def sim_r0(df):
    X = TfidfVectorizer(analyzer=lambda x: x).fit_transform(df["doc"])
    return cosine_similarity(X)


def sim_r1(df, encode_fn=None, position_decay=0.0):
    vocab = sorted({t for doc in df["doc"] for t in doc})
    if encode_fn is None:
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer(MODEL_NAME)
        encode_fn = lambda xs: m.encode(xs, batch_size=64, show_progress_bar=True,
                                        normalize_embeddings=True)
    V = np.asarray(encode_fn(vocab))
    idx = {t: i for i, t in enumerate(vocab)}
    P = np.zeros((len(df), V.shape[1]))
    for r, doc in enumerate(df["doc"]):
        w = np.exp(-position_decay * np.arange(len(doc)))
        P[r] = (V[[idx[t] for t in doc]] * w[:, None]).sum(0) / w.sum()
    return cosine_similarity(P)


# ---------- 영양 / 생애주기 ----------
def nutrition_sim(df, cols=NUTRI_COLS, min_shared=2):
    X = df[cols].apply(pd.to_numeric, errors="coerce").values.astype(float)
    sd = np.nanstd(X, axis=0)
    Z = (X - np.nanmean(X, axis=0)) / np.where(sd == 0, 1, sd)
    n = len(df); sq = np.zeros((n, n)); cnt = np.zeros((n, n))
    for k in range(Z.shape[1]):
        z = Z[:, k]; both = ~np.isnan(z)[:, None] & ~np.isnan(z)[None, :]
        sq += np.where(both, (z[:, None] - z[None, :]) ** 2, 0.0); cnt += both
    with np.errstate(invalid="ignore", divide="ignore"):
        sim = np.exp(-np.sqrt(sq / cnt))
    sim[cnt < min_shared] = np.nan
    return sim, cnt


def stage_match(df):
    """생애주기 일치(1), 한쪽이 all(0.5), 다름(0), 한쪽이라도 결측이면 중립(0.5)."""
    s = df["life_stage"].values
    M = np.full((len(df), len(df)), 0.5)
    for i in range(len(df)):
        for j in range(len(df)):
            a, b = s[i], s[j]
            if pd.isna(a) or pd.isna(b) or a == "all" or b == "all":
                M[i, j] = 0.5
            else:
                M[i, j] = 1.0 if a == b else 0.0
    return M


def _norm(S):
    m = ~np.eye(len(S), dtype=bool) & ~np.isnan(S)
    return (S - S[m].min()) / (S[m].max() - S[m].min())


def combine(text, nutri, alpha=0.5):
    """텍스트와 영양을 0~1로 맞춰 합친다. 영양 점수가 없는 쌍은 중앙값(중립)을 넣는다."""
    T, N = _norm(text), _norm(nutri)
    off = ~np.eye(len(N), dtype=bool) & ~np.isnan(N)
    N = np.where(np.isnan(N), np.median(N[off]), N)
    return alpha * T + (1 - alpha) * N


def score_matrix(method, df, text_sim, nutri=None, stage=None, alpha=0.5, beta=0.2):
    if method in ("R0", "R1"):
        return text_sim
    S = combine(text_sim, nutri, alpha)
    return S if method == "R2" else S + beta * stage


# ---------- 추천 ----------
def allowed(df, avoid):
    """회피 알레르기를 하나도 포함하지 않는 제품만 True."""
    return ~df["declared_allergens"].apply(lambda L: bool(set(L) & set(avoid))).values


def recommend(df, S, current_id, avoid=(), top_n=5, cnt=None):
    i = df.index[df["product_id"] == current_id][0]
    s = pd.Series(S[i], index=df.index).drop(i)
    s = s[allowed(df, avoid)[s.index]]
    top = s.sort_values(ascending=False).head(top_n)
    cur = set(df.loc[i, "ingredient_standardized"]) - {None}
    out = df.loc[top.index, ["product_id", "brand", "product_name", "life_stage"]].copy()
    out["score"] = top.round(3).values
    out["공통원료"] = [", ".join(sorted(cur & (set(df.loc[j, "ingredient_standardized"]) - {None}))[:4])
                    for j in top.index]
    out["원재료파싱"] = df.loc[top.index, "ingredient_parse_status"].values
    if cnt is not None:
        out["영양근거"] = cnt[i, top.index].astype(int)
    return out.reset_index(drop=True)


def violation_rate(df, S, avoid, top_n=5):
    """모든 제품을 '현재 사료'로 넣었을 때 추천 결과에 회피 알레르기가 섞인 비율."""
    bad = tot = 0
    for pid in df["product_id"]:
        r = recommend(df, S, pid, avoid, top_n)
        for p in r["product_id"]:
            tot += 1
            bad += bool(set(df.loc[df["product_id"] == p, "declared_allergens"].iloc[0]) & set(avoid))
    return bad, tot
