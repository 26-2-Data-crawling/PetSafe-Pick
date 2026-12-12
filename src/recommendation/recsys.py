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


def _base_name(name):
    """제품명에서 생산일 표기와 용량 표기를 뺀 이름."""
    n = re.sub(r"\[\s*\d+\s*/\s*\d+\s*생산\s*\]", "", str(name))
    n = re.sub(r"\d+(\.\d+)?\s*(kg|g)\b", "", n, flags=re.I)
    return re.sub(r"\s+", " ", n).strip().lower()


def drop_same_product(d):
    """같은 제품이 생산일·용량 표기만 달리 여러 줄로 있는 경우 한 줄만 남긴다.
    같은 브랜드에서 생산일·용량을 뺀 제품명이 같을 때만 같은 제품으로 본다. 이름이 다르면 별개 제품이다.
    생산일 표기가 없는 이름을 대표로 남기고, 합쳐진 개수는 '동일제품수'에 기록한다."""
    key = d["brand"].fillna("") + "#" + d["product_name"].map(_base_name)
    d = d.assign(_k=key, 동일제품수=key.groupby(key).transform("size"))
    dated = d["product_name"].str.contains(r"\[\s*\d+\s*/\s*\d+\s*생산\s*\]").astype(int)
    keep = d.assign(_d=dated).sort_values("_d", kind="stable").drop_duplicates("_k").index
    return d.loc[sorted(keep)].drop(columns="_k")


def load_data(path=PATH, dedupe=True):
    d = pd.read_csv(path, encoding="utf-8-sig")
    for c in ("ingredient_tokens", "ingredient_standardized", "declared_allergens"):
        d[c] = d[c].apply(json.loads)
    d = d[d["ingredients_raw"].notna()]                      # 원재료 없는 제품은 후보 제외
    if dedupe:
        d = drop_same_product(d)
    d = d.reset_index(drop=True)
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


# 공통 원료 설명에서 뺄 첨가물·영양강화제 (비타민, 미네랄, 아미노산, 보존·항산화제, 유산균 등)
ADDITIVE_PAT = re.compile(
    r"비타민|vitamin|미네랄|mineral|광물|메티오닌|methionine|라이신|lysine|카르니틴|carnitine|타우린|taurine|"
    r"글루코사민|glucosamine|콘드로이틴|chondroitin|추출물|extract|토코페롤|tocopherol|항산화|antioxidant|"
    r"소금|천일염|해염|\bsalt\b|염화|chloride|인산|phosphate|황산|sulfate|sulphate|산화|oxide|탄산|carbonate|킬레이트|chelate|"
    r"프로테이네이트|proteinate|요오드|iodide|iodate|셀레|selen|비오틴|biotin|엽산|folic|콜린|choline|"
    r"유산균|lactobacillus|bifidobacterium|enterococcus|발효물|효소|enzyme|향미|flavor|flavour|보존|preserv|"
    r"색소|ascorbic|아스코르브|구연산|citric|아연|zinc|구리|copper|망간|manganese|철분|\biron\b|"
    r"^(dl|l)-|^\d+[a-z]\d+"
)


def is_additive(name):
    return bool(ADDITIVE_PAT.search(str(name).lower()))


def main_common(cur_doc, cand_doc, k=4):
    """현재 사료의 원재료 순서(앞쪽=함량이 큰 원료)를 따라, 첨가물을 뺀 공통 원료를 최대 k개 돌려준다."""
    cand = set(cand_doc)
    out = []
    for t in cur_doc:
        if t in cand and t not in out and not is_additive(t):
            out.append(t)
        if len(out) == k:
            break
    return out


def select_top(order, brands, n, cap=None):
    """점수 내림차순 위치 배열 order에서 n개를 고른다.
    cap이 있으면 같은 브랜드를 cap개까지만 담고, 그래도 n개가 안 차면 건너뛴 후보를 순서대로 채운다."""
    if cap is None:
        return list(order[:n])
    pick, skipped, cnt = [], [], {}
    for j in order:
        b = brands[j]
        if cnt.get(b, 0) < cap:
            pick.append(j)
            cnt[b] = cnt.get(b, 0) + 1
            if len(pick) == n:
                return pick
        else:
            skipped.append(j)
    return pick + skipped[: n - len(pick)]


def recommend(df, S, current_id, avoid=(), top_n=5, cnt=None, max_per_brand=None):
    """max_per_brand: 한 브랜드에서 최대 몇 개까지 추천할지 (None이면 제한 없음)."""
    i = df.index[df["product_id"] == current_id][0]
    s = pd.Series(S[i], index=df.index).drop(i)
    s = s[allowed(df, avoid)[s.index]].sort_values(ascending=False)
    picked = select_top(s.index.values, df["brand"].values, top_n, max_per_brand)
    out = df.loc[picked, ["product_id", "brand", "product_name", "life_stage"]].copy()
    out["score"] = s.loc[picked].round(3).values
    out["공통원료"] = [", ".join(main_common(df.at[i, "doc"], df.at[j, "doc"])) for j in picked]
    out["원재료파싱"] = df.loc[picked, "ingredient_parse_status"].values
    if cnt is not None:
        out["영양근거"] = cnt[i, picked].astype(int)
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


# ---------- 최종 추천 함수 (Streamlit 등에서 호출) ----------
FINAL_ALPHA, FINAL_BETA, FINAL_MAX_PER_BRAND = 0.5, 0.2, 3
ALLERGEN_NOTE = "선언된 원재료 기준이며 미함유를 보증하지 않음"


def build_model(encode_fn=None, path=PATH):
    """최종 방식(R3: 원재료 의미 + 영양 + 생애주기)의 점수표를 한 번 만들어 둔다. 앱에서는 캐시해서 쓴다."""
    df = load_data(path)
    nut, cnt = nutrition_sim(df)
    S = score_matrix("R3", df, sim_r1(df, encode_fn=encode_fn), nut, stage_match(df),
                     alpha=FINAL_ALPHA, beta=FINAL_BETA)
    return {"df": df, "S": S, "cnt": cnt}


def _reliability(parse_status, n_nutri):
    notes = []
    if parse_status != "parsed":
        notes.append("원재료 출처 검토 필요")
    if n_nutri < 3:
        notes.append("영양 비교 근거 부족")
    return ", ".join(notes) if notes else "특이사항 없음"


def get_recommendations(model, product_id, avoid=(), top_n=5, max_per_brand=FINAL_MAX_PER_BRAND):
    """현재 사료(product_id)를 대체할 후보를 돌려준다.
    avoid: 회피할 알레르기 그룹 목록 (예: ["chicken", "egg"]). 가능한 값은 ALLERGENS 참고.
    반환 열: product_id, brand, product_name, life_stage, score, 공통원료, 원재료파싱, 영양근거,
             신뢰도, 알레르기안내, url
    후보가 top_n보다 적으면 있는 만큼만 돌려준다."""
    df = model["df"]
    avoid = tuple(avoid)
    bad = [a for a in avoid if a not in ALLERGENS]
    if bad:
        raise ValueError(f"알 수 없는 알레르기 그룹: {bad}. 가능한 값: {ALLERGENS}")
    if product_id not in set(df["product_id"]):
        raise ValueError(f"추천 대상에 없는 제품입니다: {product_id}")
    rec = recommend(df, model["S"], product_id, avoid, top_n, model["cnt"], max_per_brand)
    rec["신뢰도"] = [_reliability(p, n) for p, n in zip(rec["원재료파싱"], rec["영양근거"])]
    rec["알레르기안내"] = ALLERGEN_NOTE
    rec["url"] = rec["product_id"].map(df.set_index("product_id")["url"])
    return rec

