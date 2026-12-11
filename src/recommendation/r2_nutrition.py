"""R2: 텍스트 유사도(R1) + 영양 유사도.

영양 데이터는 브랜드마다 비어 있는 컬럼이 달라서(예: 로얄캐닌은 거의 없음)
'두 제품이 공통으로 값을 가진 컬럼'만으로 거리를 계산한다.
공통 컬럼이 MIN_SHARED개 미만이면 영양 유사도는 계산하지 않고(NaN),
그 쌍은 텍스트 유사도만 사용한다. 값을 추정해서 채우지 않는다.
"""
import numpy as np
import pandas as pd

NUTRI_COLS = ["crude_protein", "crude_fat", "crude_fiber", "crude_ash", "moisture"]
MIN_SHARED = 2


def nutrition_similarity(df, cols=NUTRI_COLS, min_shared=MIN_SHARED):
    """(n,n) 영양 유사도(0~1)와 (n,n) 공통 컬럼 수를 돌려준다."""
    X = df[cols].apply(pd.to_numeric, errors="coerce").values.astype(float)
    mu, sd = np.nanmean(X, axis=0), np.nanstd(X, axis=0)
    Z = (X - mu) / np.where(sd == 0, 1, sd)            # 컬럼별 z-score (결측은 NaN 유지)
    n = len(df)
    sq = np.zeros((n, n))
    cnt = np.zeros((n, n))
    for k in range(Z.shape[1]):
        z = Z[:, k]
        both = ~np.isnan(z)[:, None] & ~np.isnan(z)[None, :]
        d = np.where(both, (z[:, None] - z[None, :]) ** 2, 0.0)
        sq += d
        cnt += both
    with np.errstate(invalid="ignore", divide="ignore"):
        dist = np.sqrt(sq / cnt)                         # 공통 컬럼 평균 거리
    sim = np.exp(-dist)
    sim[cnt < min_shared] = np.nan
    return sim, cnt


def _minmax_offdiag(S):
    S = S.copy()
    mask = ~np.eye(len(S), dtype=bool) & ~np.isnan(S)
    lo, hi = S[mask].min(), S[mask].max()
    return (S - lo) / (hi - lo)


def combine(text_sim, nutri_sim, alpha=0.5, missing="neutral"):
    """텍스트/영양 유사도를 0~1로 맞춘 뒤 alpha:(1-alpha)로 합친다.

    영양 유사도가 NaN인 쌍(공통 컬럼 부족)의 처리:
      - "neutral": 영양 점수가 있는 쌍들의 중앙값을 넣는다. 영양 정보가 없다는 이유로
                   유리하거나 불리해지지 않게 하기 위함 (기본값).
      - "drop"   : 영양 점수를 비교할 수 없는 쌍은 -inf로 두어 순위에서 뺀다.
    (텍스트 점수만 쓰면 영양이 있는 쌍은 영양 차이로 점수가 깎이므로, 영양 정보가
     없는 제품이 항상 상위에 오르는 편향이 생긴다.)
    """
    T = _minmax_offdiag(text_sim)
    N = _minmax_offdiag(nutri_sim)
    if missing == "drop" and alpha < 1.0:
        return np.where(np.isnan(N), -np.inf, alpha * T + (1 - alpha) * N)
    off = ~np.eye(len(N), dtype=bool) & ~np.isnan(N)
    N = np.where(np.isnan(N), np.median(N[off]), N)
    return alpha * T + (1 - alpha) * N


def recommend2(df, score, cnt, current_id, avoid=(), top_n=5):
    from recommendation import contains_avoid
    i = df.index[df["product_id"] == current_id][0]
    s = pd.Series(score[i], index=df.index).drop(i)
    ok = ~df.loc[s.index, "ingredients_raw"].apply(lambda t: contains_avoid(t, avoid))
    top = s[ok].sort_values(ascending=False).head(top_n)
    out = df.loc[top.index, ["product_id", "brand", "product_name"]].copy()
    out["score"] = top.round(3).values
    out["영양근거(컬럼수)"] = cnt[i, top.index].astype(int)
    return out


if __name__ == "__main__":
    import recommendation as r
    import r1_sbert as r1
    df = r.load_data()
    _, text_sim = r1.build_r1(df)
    nut, cnt = nutrition_similarity(df)
    print("영양 유사도 계산 가능한 쌍 비율: %.0f%%" % (100 * np.mean(~np.isnan(nut))))
    cur = "acana_ap-ds-aca-freshwater-fish"
    for a in (1.0, 0.5, 0.0):
        print(f"\n[alpha={a}] 텍스트 {a:.0%} : 영양 {1-a:.0%}")
        print(recommend2(df, combine(text_sim, nut, a), cnt, cur, avoid=["닭"]).to_string(index=False))
