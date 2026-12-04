"""R0 vs R1: Top-N 이웃 중 '같은 언어' 비율 비교 (낮을수록 언어 장벽이 약함)."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import recommendation as r
import r1_sbert as r1


def same_lang_ratio(df, sim, top_n=5):
    ko = df["ingredients_raw"].str.contains("[가-힣]").values
    S = sim.copy()
    np.fill_diagonal(S, -np.inf)
    top = np.argsort(-S, axis=1)[:, :top_n]
    same = ko[top] == ko[:, None]
    return same.mean(), same[ko].mean(), same[~ko].mean()


if __name__ == "__main__":
    df = r.load_data()
    _, _, sim0 = r.build_model(df)
    _, sim1 = r1.build_r1(df)
    _, sim2 = r1.build_r1(df, center_langs=True)
    print(f"제품 {len(df)}개 (한글 원재료 {df['ingredients_raw'].str.contains('[가-힣]').sum()}개)")
    print("방식 | 전체 | 한글 제품 | 영어 제품  (Top-5 중 같은 언어 비율)")
    for name, s in [("R0 TF-IDF        ", sim0), ("R1 SBERT         ", sim1), ("R1 + 언어평균 제거", sim2)]:
        a, k, e = same_lang_ratio(df, s)
        print(f"{name} | {a:5.1%} | {k:5.1%} | {e:5.1%}")
