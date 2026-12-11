"""사례 비교: 같은 '현재 사료'에 대해 R0(TF-IDF)와 R3(최종 후보)의 Top-5를 나란히 출력한다.

보고서·발표에서 "왜 R3를 골랐는가"를 사례로 보여 주기 위한 스크립트.
  - 브랜드별로 제품 1개씩, 원재료가 파싱되어 있고 생애주기가 있는 제품을 사례로 고른다.
  - 현재 사료에 닭이 없으면 chicken을 회피 성분으로 넣고, 있으면 회피 없음으로 둔다.
  - 두 방식에 같은 회피 조건을 적용한다.
실행: python src/recommendation/case_compare.py   (프로젝트 폴더에서)
옵션: python src/recommendation/case_compare.py 4   (사례 개수, 기본 4)
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import recsys as R

OUT = "outputs/recommendation/case_compare.csv"
ALPHA, BETA, TOP_N, SEED = 0.5, 0.2, 5, 42


def pick_cases(df, n):
    ok = df[(df["ingredient_parse_status"] == "parsed") & df["life_stage"].notna()]
    ok = ok.sample(frac=1, random_state=SEED).drop_duplicates("brand")
    return ok.head(n)["product_id"].tolist()


def summarize(df, rec, cur_row, ko):
    lang = df.set_index("product_id")["ingredients_raw"].str.contains("[가-힣]")
    return {
        "같은브랜드": (rec["brand"] == cur_row["brand"]).sum(),
        "같은언어": (lang.loc[rec["product_id"]].values == ko).sum(),
        "생애주기일치": (rec["life_stage"] == cur_row["life_stage"]).sum(),
    }


def main(encode_fn=None):
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    df = R.load_data()
    nut, cnt = R.nutrition_sim(df)
    st = R.stage_match(df)
    s0, s1 = R.sim_r0(df), R.sim_r1(df, encode_fn=encode_fn)
    S = {
        "R0 TF-IDF": s0,
        f"R3 a={ALPHA} b={BETA}": R.score_matrix("R3", df, s1, nut, st, alpha=ALPHA, beta=BETA),
    }
    rows = []
    for pid in pick_cases(df, n):
        cur = df[df["product_id"] == pid].iloc[0]
        avoid = () if "chicken" in cur["declared_allergens"] else ("chicken",)
        ko = bool(pd.Series([cur["ingredients_raw"]]).str.contains("[가-힣]").iloc[0])
        print("=" * 100)
        print(f"현재 사료: [{cur['brand']}] {cur['product_name']}  (생애주기: {cur['life_stage']}, "
              f"원재료 표기: {'한글 포함' if ko else '영문'})")
        print(f"선언 알레르기: {list(cur['declared_allergens'])}  / 회피 조건: {list(avoid) or '없음'}")
        for name, M in S.items():
            rec = R.recommend(df, M, pid, avoid, TOP_N, cnt)
            s = summarize(df, rec, cur, ko)
            print(f"\n[{name}]  같은브랜드 {s['같은브랜드']}/{len(rec)}  같은언어 {s['같은언어']}/{len(rec)}  "
                  f"생애주기일치 {s['생애주기일치']}/{len(rec)}")
            show = rec[["brand", "product_name", "life_stage", "score", "공통원료", "영양근거"]].copy()
            show["product_name"] = show["product_name"].str.slice(0, 40)
            print(show.to_string(index=False))
            r = rec.copy()
            r.insert(0, "방식", name)
            r.insert(0, "현재 사료", f"[{cur['brand']}] {cur['product_name']}")
            r.insert(2, "회피", ",".join(avoid))
            rows.append(r)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    pd.concat(rows).to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"\n저장: {OUT}")


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    main()
