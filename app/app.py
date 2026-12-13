import logging
from pathlib import Path
import sys
from urllib.parse import urlsplit

import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # Streamlit adds the script directory, not the project root.

from src.recommendation.recsys import ALLERGENS, build_model, get_recommendations


DATA_PATH = ROOT / "data" / "processed" / "dogfood_processed.csv"
TOP_N = 3
ALLERGEN_LABELS = {
    "beef": "소고기", "chicken": "닭고기", "duck": "오리고기",
    "turkey": "칠면조", "lamb": "양고기", "pork": "돼지고기",
    "fish": "어류", "shellfish": "갑각류·조개류", "egg": "달걀",
    "dairy": "유제품", "wheat": "밀", "corn": "옥수수", "soy": "대두",
}
STAGE_LABELS = {
    "puppy": "퍼피용", "adult": "성견용", "senior": "시니어용", "all": "전연령용",
}


@st.cache_resource(show_spinner=False)
def load_model(path: Path, data_version: int):
    return build_model(path=path)


def render_results(results):
    st.header("추천 사료")
    if results.empty:
        st.info("선택한 조건에 맞는 추천 후보가 없어요.")
        return

    if len(results) < TOP_N:
        st.info(f"선택한 조건에서 추천 후보 {len(results)}개를 찾았어요.")

    for item in results.to_dict("records"):
        with st.container(border=True):
            st.subheader(item["product_name"], anchor=False)
            life_stage = STAGE_LABELS.get(item["life_stage"], "생애주기 미확인")
            st.caption(f"{item['brand']} · {life_stage}")
            common = item["공통원료"] or "표시할 공통 원료 없음"
            st.text(f"공통 원료  {common}")
            st.text(f"영양 비교  {item['영양근거']}개 항목")
            st.caption(f"데이터 검토 상태 · {item['신뢰도']}")

            url = item["url"]
            if isinstance(url, str):
                url = url.strip()
                try:
                    address = urlsplit(url)
                except ValueError:
                    continue
                if address.scheme in {"https", "http"} and address.hostname:
                    st.link_button("제품 상세 보기", url)


def reset_product_selection():
    st.session_state.pop("current_product", None)
    st.session_state.pop("recommendations", None)


def main():
    st.set_page_config(page_title="PetSafe Pick", page_icon="🐾", layout="centered")
    st.title("PetSafe Pick")
    st.markdown("**지금 먹는 사료와 비슷한 대체 사료를 찾아보세요.**")

    try:
        with st.spinner("사료 데이터와 추천 모델을 준비하고 있어요…", show_time=True):
            model = load_model(DATA_PATH, DATA_PATH.stat().st_mtime_ns)
    except Exception:
        logging.getLogger(__name__).exception("Failed to initialize the recommendation model")
        st.error("추천 모델을 준비하지 못했어요. 데이터 파일과 모델 다운로드 연결을 확인해 주세요.")
        return

    catalog = model["df"].sort_values(["brand", "product_name", "product_id"])
    all_brands = "전체 브랜드"
    brand = st.selectbox(
        "현재 사료 브랜드",
        [all_brands, *catalog["brand"].dropna().unique()],
        key="current_brand",
        on_change=reset_product_selection,
    )
    if brand != all_brands:
        catalog = catalog[catalog["brand"] == brand]

    labels = (catalog["brand"] + " · " + catalog["product_name"]).copy()
    duplicate_labels = labels.duplicated(keep=False)
    labels.loc[duplicate_labels] += " (" + catalog.loc[duplicate_labels, "product_id"] + ")"
    product_labels = dict(zip(catalog["product_id"], labels))

    with st.form("recommendation_query", border=True):
        product_id = st.selectbox(
            "현재 먹는 사료 (필수)", list(product_labels),
            index=None, placeholder="브랜드나 제품명으로 검색", format_func=product_labels.__getitem__,
            key="current_product",
        )
        avoid = st.multiselect(
            "피하고 싶은 원료 (선택)", ALLERGENS,
            placeholder="피하고 싶은 원료를 선택하세요", format_func=ALLERGEN_LABELS.__getitem__,
        )
        st.caption("회피 원료는 제품에 명시된 정보를 기준으로 확인하며, 미함유를 보증하지 않습니다.")
        submitted = st.form_submit_button("사료 추천 받기", type="primary", width="stretch")

    if submitted:
        st.session_state.pop("recommendations", None)
        if product_id is None:
            st.warning("현재 먹는 사료를 선택해 주세요.")
        else:
            with st.spinner("비슷한 사료를 찾고 있어요…"):
                st.session_state.recommendations = get_recommendations(
                    model, product_id=product_id, avoid=avoid, top_n=TOP_N,
                )

    if "recommendations" in st.session_state:
        render_results(st.session_state.recommendations)


if __name__ == "__main__":
    main()
