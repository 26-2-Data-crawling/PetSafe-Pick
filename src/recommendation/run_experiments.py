"""R0~R3 비교 실험. 정답 라벨이 없으므로 라벨 없이 계산 가능한 지표로 비교한다.

모든 제품을 한 번씩 '현재 사료'로 넣고 Top-N 추천을 모아 계산한다.
  알레르기위반율 : 회피 알레르기가 섞인 추천 비율 (필터 점검, 목표 0%)
  같은언어       : 이웃이 같은 언어 원재료인 비율 (낮을수록 언어 장벽이 약함)
  같은브랜드     : 이웃이 같은 브랜드인 비율 (높으면 브랜드 편향)
  같은군집       : B의 영양 군집이 같은 비율 (영양 반영 정도)
  생애주기일치   : 둘 다 생애주기가 있고 같은 비율
  영양근거컬럼수 : 추천에 쓰인 영양 비교 컬럼 수 평균
  평균점수       : 추천된 후보의 평균 점수 (같은 방식끼리 비교할 때만 의미 있음)
브랜드 상한(cap): 한 브랜드에서 최대 cap개까지만 추천. 같은브랜드 비율은 구조상 낮아지므로
                  평균점수·같은군집·생애주기일치가 얼마나 손해를 보는지를 함께 본다.
실행: python src/recommendation/run_experiments.py   (프로젝트 폴더에서)
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import recsys as R

CLUSTER_PATH = "outputs/analysis/dogfood_clusters.csv"
OUT = "outputs/recommendation/comparison.csv"


def top_neighbors(S, n=5, brand=None, cap=None):
    S = S.copy()
    np.fill_diagonal(S, -np.inf)
    order = np.argsort(-S, axis=1)[:, : len(S) - 1]      # 자기 자신(-inf)은 맨 뒤라 제외
    if cap is None:
        return order[:, :n]
    return np.array([R.select_top(o, brand, n, cap) for o in order])


def metrics(df, S, cnt, cluster, ko, n=5, cap=None):
    top = top_neighbors(S, n, df["brand"].values, cap)
    rows, nb = np.repeat(np.arange(len(df)), n), top.ravel()
    brand, st = df["brand"].values, df["life_stage"].values
    both = pd.notna(st[rows]) & pd.notna(st[nb])
    c0, c1 = cluster[rows], cluster[nb]
    ok = ~np.isnan(c0) & ~np.isnan(c1)
    out = {
        "같은언어": (ko[rows] == ko[nb]).mean(),
        "같은브랜드": (brand[rows] == brand[nb]).mean(),
        "같은군집": (c0[ok] == c1[ok]).mean() if ok.any() else np.nan,
        "생애주기일치": (st[rows][both] == st[nb][both]).mean() if both.any() else np.nan,
        "영양근거컬럼수": cnt[rows, nb].mean(),
        "평균점수": S[rows, nb].mean(),
    }
    bad = tot = 0
    for i, pid in enumerate(df["product_id"]):
        avoid = df.loc[i, "declared_allergens"][:1]       # 제품이 가진 알레르기 하나를 회피로 설정
        if not avoid:
            continue
        for p in R.recommend(df, S, pid, avoid, n, max_per_brand=cap)["product_id"]:
            tot += 1
            bad += bool(set(df.loc[df["product_id"] == p, "declared_allergens"].iloc[0]) & set(avoid))
    out["알레르기위반율"] = bad / tot if tot else np.nan
    return out


def run(encode_fn=None, alphas=(0.3, 0.5, 0.7), beta=0.2, caps=(2, 3), save=True):
    df = R.load_data()
    ko = df["ingredients_raw"].str.contains("[가-힣]").values
    cl = pd.read_csv(CLUSTER_PATH, encoding="utf-8-sig").set_index("product_id")["cluster"]
    cluster = df["product_id"].map(cl).values.astype(float)
    nut, cnt = R.nutrition_sim(df)
    st = R.stage_match(df)
    s0, s1 = R.sim_r0(df), R.sim_r1(df, encode_fn=encode_fn)
    exps = {"R0 TF-IDF": s0, "R1 SBERT": s1}
    for a in alphas:
        exps[f"R2 alpha={a}"] = R.score_matrix("R2", df, s1, nut, st, alpha=a)
        exps[f"R3 alpha={a} beta={beta}"] = R.score_matrix("R3", df, s1, nut, st, alpha=a, beta=beta)
    exps = {k: (S, None) for k, S in exps.items()}
    base = f"R3 alpha=0.5 beta={beta}"
    S_final = R.score_matrix("R3", df, s1, nut, st, alpha=0.5, beta=beta)
    for c in caps:
        exps[f"{base} + 브랜드최대{c}"] = (S_final, c)
    res = pd.DataFrame({k: metrics(df, S, cnt, cluster, ko, cap=c) for k, (S, c) in exps.items()}).T
    if save:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        res.to_csv(OUT, encoding="utf-8-sig")
    return res


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    print(run().round(3).to_string())
