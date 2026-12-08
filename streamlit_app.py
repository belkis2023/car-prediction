from pathlib import Path
import json

import joblib
import streamlit as st

from Data.raw import scraper
from car_price_lib import (
    REFERENCE_YEAR,
    add_interval,
    build_prediction_input,
    fitted_model_popularity,
    risk_flags,
)
from listing_import import ListingImportError, fetch_listing


ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "outputs" / "final_model_v2.joblib"
METADATA_PATH = ROOT / "outputs" / "final_model_v2_meta.json"

st.set_page_config(page_title="Used-car price estimate", page_icon="🚗", layout="centered")
st.title("Used-car price estimate")
st.caption("Indicative asking-price estimate for the Tunisian used-car market.")

if not MODEL_PATH.is_file() or not METADATA_PATH.is_file():
    st.error(
        "The trained model or its metadata is missing. Run Notebook 4's final save cell "
        "to create outputs/final_model_v2.joblib and outputs/final_model_v2_meta.json."
    )
    st.stop()


@st.cache_resource
def load_artifacts(model_path, metadata_path):
    with open(metadata_path, encoding="utf-8") as file:
        metadata = json.load(file)
    return joblib.load(model_path), metadata


model, metadata = load_artifacts(str(MODEL_PATH), str(METADATA_PATH))

FORM_DEFAULTS = {
    "brand": "Toyota",
    "model_name": "Corolla",
    "year": min(2020, REFERENCE_YEAR),
    "has_mileage": True,
    "mileage": 80_000,
    "has_hp": True,
    "power_hp": 110,
    "has_engine": True,
    "engine_cc": 1_600,
    "has_fiscal": True,
    "power_cv": 6,
    "fuel_group": "essence",
    "gearbox": "manuelle",
    "body_type": "citadine",
    "transmission": "traction",
    "previous_owners": None,
    "seats": 5,
    "doors": 5,
}
for key, default in FORM_DEFAULTS.items():
    st.session_state.setdefault(key, default)
st.session_state.setdefault("listing_url", "")
st.session_state.setdefault("loaded_listing_url", "")
st.session_state.setdefault("listing_import_error", "")
st.session_state.setdefault("listing_import_notes", [])


@st.cache_data(ttl=300, max_entries=20, show_spinner=False)
def cached_listing_import(url):
    return fetch_listing(url)


st.subheader("Prefill from a listing")
st.text_input(
    "automobile.tn listing URL",
    key="listing_url",
    placeholder="https://www.automobile.tn/fr/occasion/brand/model/123456",
)
if st.button("Load listing details", key="load_listing"):
    try:
        imported_values, import_notes, canonical_url = cached_listing_import(
            st.session_state["listing_url"]
        )
    except scraper.Blocked:
        st.session_state["listing_import_error"] = (
            "The site refused the request (403). Import stopped; please try again later "
            "or enter the car details manually."
        )
        st.session_state["loaded_listing_url"] = ""
        st.session_state["listing_import_notes"] = []
    except ListingImportError as error:
        st.session_state["listing_import_error"] = str(error)
        st.session_state["loaded_listing_url"] = ""
        st.session_state["listing_import_notes"] = []
    else:
        for key, default in FORM_DEFAULTS.items():
            st.session_state[key] = default
        st.session_state.update(imported_values)
        st.session_state["loaded_listing_url"] = canonical_url
        st.session_state["listing_import_error"] = ""
        st.session_state["listing_import_notes"] = import_notes

if st.session_state["listing_import_error"]:
    st.error(st.session_state["listing_import_error"])

loaded_url = st.session_state["loaded_listing_url"]
if loaded_url:
    st.success("Listing details loaded. Review and edit the fields below before estimating.")
    st.caption(f"Source: {loaded_url}")
    for note in st.session_state["listing_import_notes"]:
        st.warning(note)

with st.form("car_details"):
    st.subheader("Car details")
    brand = st.text_input("Brand", key="brand").strip()
    model_name = st.text_input("Model", key="model_name").strip()
    year = st.number_input(
        "Year",
        min_value=1950,
        max_value=REFERENCE_YEAR,
        step=1,
        key="year",
    )

    left, right = st.columns(2)
    with left:
        has_mileage = st.checkbox("Mileage known", key="has_mileage")
        mileage = st.number_input(
            "Mileage (km)", min_value=0, max_value=600_000, step=1_000,
            disabled=not has_mileage, key="mileage",
        )
        has_hp = st.checkbox("Engine power known (hp)", key="has_hp")
        power_hp = st.number_input(
            "Engine power (hp)", min_value=30, max_value=800, step=1,
            disabled=not has_hp, key="power_hp",
        )
        has_engine = st.checkbox("Engine size known", key="has_engine")
        engine_cc = st.number_input(
            "Engine size (cc)", min_value=600, max_value=7_000, step=100,
            disabled=not has_engine, key="engine_cc",
        )
        has_fiscal = st.checkbox("Fiscal horsepower known", key="has_fiscal")
        power_cv = st.number_input(
            "Fiscal horsepower (CV)", min_value=1, max_value=50, step=1,
            disabled=not has_fiscal, key="power_cv",
        )
    with right:
        fuel_group = st.selectbox(
            "Fuel", ["essence", "diesel", "hybride", "electrique", "other"],
            key="fuel_group",
        )
        gearbox = st.selectbox(
            "Gearbox", ["manuelle", "automatique", "other"], key="gearbox"
        )
        body_type = st.selectbox(
            "Body type",
            ["citadine", "berline", "compacte", "suv", "coupe", "monospace",
             "pick up", "utilitaire", "autres", "other"],
            key="body_type",
        )
        transmission = st.selectbox(
            "Transmission", ["traction", "propulsion", "integrale", "other"],
            key="transmission",
        )
        previous_owners = st.selectbox(
            "Previous owners",
            [None, *range(1, 21)],
            format_func=lambda value: "Not provided" if value is None else str(value),
            key="previous_owners",
        )
        seats = st.selectbox(
            "Seats",
            [None, 2, 3, 4, 5, 6, 7, 8, 9],
            format_func=lambda value: "Not provided" if value is None else str(value),
            key="seats",
        )
        doors = st.selectbox(
            "Doors",
            [None, 2, 3, 4, 5],
            format_func=lambda value: "Not provided" if value is None else str(value),
            key="doors",
        )

    submitted = st.form_submit_button("Estimate price", type="primary")

if submitted:
    try:
        row = build_prediction_input(
            brand=brand,
            model=model_name,
            year=year,
            mileage_km=mileage if has_mileage else None,
            power_hp=power_hp if has_hp else None,
            power_cv=power_cv if has_fiscal else None,
            engine_cc=engine_cc if has_engine else None,
            previous_owners=previous_owners,
            seats=seats,
            doors=doors,
            fuel_group=fuel_group,
            gearbox=gearbox,
            body_type=body_type,
            transmission=transmission,
        )
    except ValueError as error:
        st.error(str(error))
    else:
        estimate = float(model.predict(row)[0])
        interval = metadata.get("interval_log_quantiles", {}).get("80%")
        st.subheader(f"Estimated asking price: {estimate:,.0f} TND")
        if interval and len(interval) == 2:
            low, high = add_interval(estimate, float(interval[0]), float(interval[1]))
            st.write(f"Indicative 80% prediction range: **{low:,.0f}–{high:,.0f} TND**")
        st.caption(
            "This is an estimate of advertised prices, not a guaranteed sale price. "
            "Actual value can vary with condition, options, negotiation, and market changes."
        )

        popularity = fitted_model_popularity(model, row.loc[0, "brand_model"])
        for warning in risk_flags(row.iloc[0], model_popularity=popularity):
            st.warning(warning)

st.divider()
st.caption(
    f"Model trained on {metadata.get('n_train_for_final_fit', '—')} Tunisian car listings. "
    "Predictions are less reliable for rare models, electric cars, and cars with missing details."
)
