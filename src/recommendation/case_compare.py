"""사례 비교: 같은 '현재 사료'에 대해 R0(TF-IDF)와 R3(최종 후보)의 Top-5를 나란히 출력한다.

보고서·발표에서 "왜 R3를 골랐는가"를 사례로 보여 주기 위한 스크립트.
  - 브랜드별로 제품 1개씩, 원재료가 파싱되어 있고 생애주기가 있는 제품을 사례로 고른다.
  - 현재 사료에 닭이 없으면 chicken을 회피 성분으로 넣고, 있으면 회피 없음으로 둔다.
  - 세 가지 결과를 같은 사례로 비교한다.
      1) R0 TF-IDF                 : 방식 비교용(브랜드 상한 없음)
      2) R3 a=0.5 b=0.2            : 방식 비교용(브랜드 상한 없음)
      3) R3 a=0.5 b=0.2 + 상한     : 앱 최종 설정(브랜드당 최대 FINAL_MAX_PER_BRAND개)
  - 마지막에 '닭 회피 필터 사례'를 따로 보여 준다. 닭을 포함한 현재 사료에 chicken 회피를 걸었을 때
    필터 전 Top-5에는 닭 제품이 몇 개이고, 필터 후에는 0개임을 확인한다.
실행: python src/recommendation/case_compare.py   (프로젝트 폴더에서)
옵션: python src/recommendation/case_compare.py 4   (사례 개수, 기본 4)
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import recsys as R

OUT = "outputs/recommendation/case_compare.csv"
OUT_FILTER = "outputs/recommendation/case_filter_demo.csv"
ALPHA, BETA, TOP_N, SEED = R.FINAL_ALPHA, R.FINAL_BETA, 5, 42
CAP = R.FINAL_MAX_PER_BRAND
CMP_NOTE = "방식 비교용(브랜드 상한 없음)"
APP_NOTE = f"앱 최종 설정(브랜드 상한 {CAP})"
STAGE_NOTE = ("※ 생애주기일치: 현재 사료와 추천 제품 둘 다 값이 있고 all이 아닌 경우만 비교한다"
              "(일치 수/비교 가능 수). all·결측은 비교에서 뺀다.")


def pick_cases(df, n):
    ok = df[(df["ingredient_parse_status"] == "parsed") & df["life_stage"].notna()]
    ok = ok.sample(frac=1, random_state=SEED).drop_duplicates("brand")
    return ok.head(n)["product_id"].tolist()


def pick_filter_case(df):
    """닭을 선언한 제품 중 원재료가 파싱된 첫 제품(고정 시드). 필터 전 Top-5에 닭 제품이 섞이기 쉬운 사례."""
    ok = df[(df["ingredient_parse_status"] == "parsed")
            & df["declared_allergens"].map(lambda a: "chicken" in a)]
    return ok.sample(frac=1, random_state=SEED).iloc[0]["product_id"]


def _has_stage(s):
    return pd.notna(s) and s != "all"


def stage_count(rec, cur_stage):
    """(일치 수, 비교 가능 수). 현재 사료가 all/결측이면 (None, 0)."""
    if not _has_stage(cur_stage):
        return None, 0
    comp = rec[rec["life_stage"].map(_has_stage)]
    return int((comp["life_stage"] == cur_stage).sum()), len(comp)


def summarize(df, rec, cur_row, ko):
    lang = df.set_index("product_id")["ingredients_raw"].str.contains("[가-힣]")
    hit, comp = stage_count(rec, cur_row["life_stage"])
    return {
        "같은브랜드": int((rec["brand"] == cur_row["brand"]).sum()),
        "같은언어": int((lang.loc[rec["product_id"]].values == ko).sum()),
        "생애주기일치": "비교 불가(현재 사료가 all/결측)" if hit is None else f"{hit}/{comp}",
    }


def n_with(df, rec, group):
    """추천 결과 중 선언 알레르기에 group이 들어 있는 제품 수."""
    d = df.set_index("product_id")["declared_allergens"]
    return sum(group in d.loc[p] for p in rec["product_id"])


def filter_demo(df, S3, cnt, pid, group="chicken"):
    cur = df[df["product_id"] == pid].iloc[0]
    before = R.recommend(df, S3, pid, (), TOP_N, cnt, CAP)
    after = R.recommend(df, S3, pid, (group,), TOP_N, cnt, CAP)
    print("=" * 100)
    print(f"[닭 회피 필터 사례] 현재 사료: [{cur['brand']}] {cur['product_name'][:40]}")
    print(f"선언 알레르기: {list(cur['declared_allergens'])}  / 회피 조건: {group}  / {APP_NOTE}")
    for tag, rec in (("필터 없음", before), (f"{group} 회피 적용", after)):
        print(f"\n[{tag}]  {group} 포함 제품 {n_with(df, rec, group)}/{len(rec)}")
        show = rec[["brand", "product_name", "score"]].copy()
        show["product_name"] = show["product_name"].str.slice(0, 40)
        show.insert(2, f"{group}포함", ["O" if group in df.set_index("product_id")["declared_allergens"].loc[p] else "-"
                                      for p in rec["product_id"]])
        print(show.to_string(index=False))
    bad, tot = R.violation_rate(df, S3, (group,), TOP_N)
    print(f"\n전체 {df['product_id'].nunique()}개 제품을 현재 사료로 넣고 {group}를 회피했을 때: "
          f"추천 {tot}건 중 {group} 포함 {bad}건")
    print("※ 선언된 원재료 기준이며 미함유를 보증하지 않는다.")
    out = pd.concat([before.assign(필터="없음"), after.assign(필터=f"{group} 회피")])
    out.insert(0, "현재 사료", f"[{cur['brand']}] {cur['product_name']}")
    return out, (bad, tot)


def main(encode_fn=None):
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    df = R.load_data()
    nut, cnt = R.nutrition_sim(df)
    st = R.stage_match(df)
    s0, s1 = R.sim_r0(df), R.sim_r1(df, encode_fn=encode_fn)
    S3 = R.score_matrix("R3", df, s1, nut, st, alpha=ALPHA, beta=BETA)
    variants = [
        ("R0 TF-IDF", s0, None, CMP_NOTE),
        (f"R3 a={ALPHA} b={BETA}", S3, None, CMP_NOTE),
        (f"R3 a={ALPHA} b={BETA}", S3, CAP, APP_NOTE),
    ]
    rows = []
    for pid in pick_cases(df, n):
        cur = df[df["product_id"] == pid].iloc[0]
        avoid = () if "chicken" in cur["declared_allergens"] else ("chicken",)
        ko = bool(pd.Series([cur["ingredients_raw"]]).str.contains("[가-힣]").iloc[0])
        print("=" * 100)
        print(f"현재 사료: [{cur['brand']}] {cur['product_name']}  (생애주기: {cur['life_stage']}, "
              f"원재료 표기: {'한글 포함' if ko else '영문'})")
        print(f"선언 알레르기: {list(cur['declared_allergens'])}  / 회피 조건: {list(avoid) or '없음'}")
        for name, M, cap, note in variants:
            rec = R.recommend(df, M, pid, avoid, TOP_N, cnt, cap)
            s = summarize(df, rec, cur, ko)
            print(f"\n[{name} | {note}]  같은브랜드 {s['같은브랜드']}/{len(rec)}  같은언어 {s['같은언어']}/{len(rec)}  "
                  f"생애주기일치 {s['생애주기일치']}")
            show = rec[["brand", "product_name", "life_stage", "score", "공통원료", "영양근거"]].copy()
            show["product_name"] = show["product_name"].str.slice(0, 40)
            print(show.to_string(index=False))
            r = rec.copy()
            r.insert(0, "조건", note)
            r.insert(0, "방식", name)
            r.insert(0, "현재 사료", f"[{cur['brand']}] {cur['product_name']}")
            r.insert(3, "회피", ",".join(avoid))
            rows.append(r)
    print("\n" + STAGE_NOTE)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    pd.concat(rows).to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"저장: {OUT}")

    demo, _ = filter_demo(df, S3, cnt, pick_filter_case(df))
    demo.to_csv(OUT_FILTER, index=False, encoding="utf-8-sig")
    print(f"저장: {OUT_FILTER}")


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    main()
