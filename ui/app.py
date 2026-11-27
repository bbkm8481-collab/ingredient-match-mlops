"""Streamlit front end: calls the FastAPI service and renders an explainable comparison."""

import logging
import os

import pandas as pd
import requests
import streamlit as st

LOGGER = logging.getLogger(__name__)
API_URL = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")


def api_message(response: requests.Response) -> str:
    """Return a readable API error without assuming the response body shape."""
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    return detail if isinstance(detail, str) else "The request was not accepted. Check the ingredient."


st.set_page_config(page_title="IngredientMatch", layout="wide")
st.title("IngredientMatch")
st.write("Find foods with similar macronutrient profiles using public USDA FoodData Central data.")
st.caption("Nutrition similarity is not a cooking substitution, allergy, or medical recommendation.")

with st.form("search"):
    ingredient = st.text_input("Ingredient", value="apple", max_chars=200)
    top_k = st.slider("Number of alternatives", 1, 10, 5)
    submitted = st.form_submit_button("Find similar foods", type="primary")

if submitted:
    if not ingredient.strip():
        st.warning("Enter an ingredient first.")
        st.stop()
    try:
        with st.spinner("Finding matches. The first request may wait for a cold start..."):
            response = requests.post(
                f"{API_URL}/similar",
                json={"ingredient": ingredient.strip(), "top_k": top_k},
                timeout=(10, 90),
            )
    except requests.RequestException:
        LOGGER.exception("API connection failed")
        st.error("Cannot reach the API. Check API_URL or wait for the service to start.")
        st.stop()
    if response.status_code in (404, 422):
        st.warning(api_message(response))
        st.stop()
    if not response.ok:
        LOGGER.warning("API returned status=%s", response.status_code)
        st.error("The API returned an error. Please try again shortly.")
        st.stop()

    result = response.json()
    st.subheader(f"Matched: {result['matched_food']['description']}")
    st.caption(
        f"Model {result['model_version']} | {result['basis']} | Name-match score: {result['name_match_score']:.2f}"
    )
    for match in result["matches"]:
        with st.expander(f"{match['food']['description']} | nutrition cosine {match['similarity']:.3f}"):
            table = pd.DataFrame([{"nutrient": name, **values} for name, values in match["comparison"].items()])
            st.dataframe(table, hide_index=True, use_container_width=True)
            st.caption("Delta = alternative minus source. Empty cells are unavailable values, not zero.")
            st.write("Similarity contributions (scaled protein, fat, carbohydrate):")
            contributions = pd.DataFrame(
                {"contribution": list(match["feature_contributions"].values())},
                index=list(match["feature_contributions"].keys()),
            )
            st.bar_chart(contributions)
            st.link_button(
                "View USDA record",
                f"https://fdc.nal.usda.gov/food-details/{match['food']['fdc_id']}/nutrients",
            )
    st.caption("Energy is shown for comparison only and is not used for ranking.")
