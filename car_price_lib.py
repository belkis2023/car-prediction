"""
car_price_lib.py  --  shared building blocks for the improved pipeline (Notebook 4).
IMPORTANT: the saved model (final_model_v2.joblib) contains objects defined in THIS file,
so your Streamlit app must be able to `import car_price_lib` (keep this file next to app.py).
"""
import numpy as np, pandas as pd, warnings
import re
import unicodedata
warnings.filterwarnings("ignore")
from sklearn.base import BaseEstimator, TransformerMixin, RegressorMixin, clone
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler, OneHotEncoder, TargetEncoder, PolynomialFeatures
from sklearn.experimental import enable_iterative_imputer          # noqa  (unlocks IterativeImputer)
from sklearn.impute import IterativeImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from xgboost import XGBRegressor
from catboost import CatBoostRegressor

RANDOM_STATE = 42
REFERENCE_YEAR = 2026

# ---------- columns ----------------------------------------------------------------------------
NUM_RAW = ["car_age","mileage_km","mileage_log","km_per_year","previous_owners","seats","doors","is_recent","is_old",
           "is_electric_or_hybrid","is_premium","engine_cc_missing","power_hp_missing"]
# these 4 are replaced by their "_f" (filled) version created by GroupFill  (+ model_popularity, rebuilt from train only)
NUM_FILLED = ["power_hp_f","engine_cc_f","power_cv_f","hp_per_litre_f","model_popularity"]
NUM = NUM_RAW + NUM_FILLED
CAT = ["brand","fuel_group","gearbox","body_type","transmission","brand_origin"]
TE  = ["brand_model"]
NEEDED_INPUT_COLUMNS = NUM_RAW + ["power_hp","engine_cc","power_cv"] + CAT + TE

BRAND_ORIGIN = {
    "german": ["bmw", "mercedes", "mercedes-benz", "audi", "volkswagen", "opel", "porsche",
               "mini", "smart", "seat", "cupra", "skoda"],
    "french": ["peugeot", "renault", "citroen", "dacia", "ds"],
    "italian": ["fiat", "alfa romeo", "lancia", "iveco"],
    "japanese": ["toyota", "nissan", "mazda", "honda", "suzuki", "mitsubishi", "isuzu", "lexus"],
    "korean": ["hyundai", "kia", "ssangyong"],
    "american": ["ford", "jeep", "chevrolet", "hummer", "tesla"],
    "chinese": ["mg", "chery", "geely", "byd", "gwm", "haval", "jac", "dfsk", "baic",
                "jetour", "dongfeng", "soueast", "gac", "lynk & co"],
    "indian": ["mahindra", "tata"],
    "british": ["land rover", "range rover", "jaguar"],
}
PREMIUM_BRANDS = {
    "bmw", "mercedes", "mercedes-benz", "audi", "porsche", "land rover",
    "range rover", "volvo", "lexus", "jaguar", "mini", "alfa romeo",
    "ds", "maserati",
}


def normalize_category(value):
    """Match the lowercase, accent-free categories produced during cleaning."""
    if value is None or pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text.strip().lower())


def _optional_float(value, *, allow_zero=False):
    if value is None or pd.isna(value):
        return np.nan
    result = float(value)
    if not np.isfinite(result) or result < 0:
        raise ValueError("Numeric inputs must be finite and non-negative.")
    if result == 0 and not allow_zero:
        return np.nan
    return result


def build_prediction_input(
    *,
    brand,
    model,
    year,
    mileage_km=None,
    power_hp=None,
    power_cv=None,
    engine_cc=None,
    previous_owners=None,
    seats=None,
    doors=None,
    fuel_group="essence",
    gearbox="manuelle",
    body_type="citadine",
    transmission="traction",
    reference_year=REFERENCE_YEAR,
):
    """Build the exact single-row feature schema expected by the saved model."""
    brand = normalize_category(brand)
    model = normalize_category(model)
    fuel_group = normalize_category(fuel_group)
    gearbox = normalize_category(gearbox)
    body_type = normalize_category(body_type)
    transmission = normalize_category(transmission)
    year = int(year)
    reference_year = int(reference_year)
    if not brand or not model:
        raise ValueError("Brand and model are required.")
    if year < 1950 or year > reference_year:
        raise ValueError(f"Year must be between 1950 and {reference_year}.")

    mileage = _optional_float(mileage_km, allow_zero=True)
    if not np.isnan(mileage) and mileage > 600_000:
        raise ValueError("Mileage must be at most 600,000 km.")

    hp = _optional_float(power_hp)
    cc = _optional_float(engine_cc)
    cv = _optional_float(power_cv)
    if not np.isnan(hp) and not 30 <= hp <= 800:
        raise ValueError("Engine power must be between 30 and 800 hp.")
    if not np.isnan(cc) and not 600 <= cc <= 7_000:
        raise ValueError("Engine size must be between 600 and 7,000 cc.")

    age = reference_year - year
    numeric = {
        "car_age": age,
        "mileage_km": mileage,
        "mileage_log": np.log1p(mileage) if not np.isnan(mileage) else np.nan,
        "km_per_year": mileage / max(age, 1) if not np.isnan(mileage) else np.nan,
        "previous_owners": _optional_float(previous_owners),
        "seats": _optional_float(seats),
        "doors": _optional_float(doors),
        "is_recent": int(age <= 3),
        "is_old": int(age >= 15),
        "is_electric_or_hybrid": int("hybr" in fuel_group or "elect" in fuel_group),
        "is_premium": int(brand in PREMIUM_BRANDS),
        "engine_cc_missing": int(np.isnan(cc)),
        "power_hp_missing": int(np.isnan(hp)),
        "power_hp": hp,
        "engine_cc": cc,
        "power_cv": cv,
    }
    origins = {name: set(brands) for name, brands in BRAND_ORIGIN.items()}
    brand_origin = next((name for name, brands in origins.items() if brand in brands), "other")
    row = {
        **numeric,
        "brand": brand,
        "fuel_group": fuel_group,
        "gearbox": gearbox,
        "body_type": body_type,
        "transmission": transmission,
        "brand_origin": brand_origin,
        "brand_model": f"{brand} {model}",
    }
    return pd.DataFrame([{column: row[column] for column in NEEDED_INPUT_COLUMNS}])

# ---------- step 1: model-aware filling, learned on the TRAIN fold only ------------------------------
class GroupFill(BaseEstimator, TransformerMixin):
    """Fills power_hp / engine_cc / power_cv from the median of the same brand_model (else same brand, else global)
    and rebuilds model_popularity from TRAIN counts only (the old version used all rows = mild leakage)."""
    def __init__(self, cols=("power_hp","engine_cc","power_cv"), min_n=2): self.cols = cols; self.min_n = min_n
    def fit(self, X, y=None):
        self.med_bm_, self.med_b_, self.med_g_ = {}, {}, {}
        for c in self.cols:
            g = X.groupby("brand_model")[c]
            self.med_bm_[c] = g.median()[g.count() >= self.min_n]
            self.med_b_[c]  = X.groupby("brand")[c].median()
            self.med_g_[c]  = X[c].median()
        self.pop_ = X["brand_model"].value_counts(); return self
    def transform(self, X):
        X = X.copy()
        for c in self.cols:
            fill = X["brand_model"].map(self.med_bm_[c]).fillna(X["brand"].map(self.med_b_[c])).fillna(self.med_g_[c])
            X[c + "_f"] = X[c].fillna(fill)
        X["hp_per_litre_f"] = X["power_hp_f"] / (X["engine_cc_f"] / 1000)
        X["model_popularity"] = X["brand_model"].map(self.pop_).fillna(0)
        return X

# ---------- step 2: scaling + remaining imputation + encoding ---------------------------------------
def preprocessor():
    return ColumnTransformer([
        ("num", Pipeline([("sc", StandardScaler()), ("imp", IterativeImputer(max_iter=10, random_state=0))]), NUM),
        ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=5, sparse_output=False), CAT),
        ("te",  TargetEncoder(target_type="continuous", smooth="auto", random_state=0), TE)], remainder="drop")

def make_model(estimator):
    """GroupFill -> scale/impute/encode -> estimator, trained on log(price), returns TND."""
    pipe = Pipeline([("gf", GroupFill()), ("prep", preprocessor()), ("model", estimator)])
    return TransformedTargetRegressor(regressor=pipe, func=np.log, inverse_func=np.exp)

# ---------- the three ingredients of the blend -------------------------------------------------------
def xgb(**kw):
    p = dict(n_estimators=1200, learning_rate=0.034, max_depth=4, subsample=0.9, colsample_bytree=0.4, min_child_weight=2,
             reg_lambda=5, reg_alpha=0.01, gamma=0, n_jobs=1, random_state=RANDOM_STATE); p.update(kw); return XGBRegressor(**p)
def cat(**kw):
    p = dict(iterations=700, depth=6, learning_rate=0.05, l2_leaf_reg=3, verbose=0, thread_count=1, random_seed=RANDOM_STATE); p.update(kw)
    return CatBoostRegressor(**p)
def poly_ridge(alpha=50.0):
    return Pipeline([("poly", PolynomialFeatures(2, include_bias=False)), ("ridge", Ridge(alpha=alpha))])

class BlendRegressor(BaseEstimator, RegressorMixin):
    """Equal-weight geometric mean of several full pipelines (average in log-price space)."""
    def __init__(self, members=None): self.members = members
    def fit(self, X, y):
        self.fitted_ = [clone(m).fit(X, y) for m in self.members]; return self
    def predict_log(self, X):
        return np.mean([np.log(m.predict(X)) for m in self.fitted_], axis=0)
    def predict(self, X): return np.exp(self.predict_log(X))
    def member_predictions(self, X): return np.column_stack([m.predict(X) for m in self.fitted_])

def default_blend(): return BlendRegressor([make_model(xgb()), make_model(cat()), make_model(poly_ridge())])

# ---------- metrics ----------------------------------------------------------------------------------
def metrics(y_true, y_pred):
    yt, yp = np.asarray(y_true, float), np.asarray(y_pred, float); pct = np.abs(yp - yt) / yt
    return {"MAE": mean_absolute_error(yt, yp), "RMSE": float(np.sqrt(np.mean((yt - yp) ** 2))), "R2": r2_score(yt, yp),
            "MAPE_%": 100 * pct.mean(), "median_err_%": 100 * np.median(pct),
            "within_10%": 100 * (pct <= .10).mean(), "within_20%": 100 * (pct <= .20).mean()}

def add_interval(pred, q_lo, q_hi):
    """pred in TND; q_lo/q_hi = quantiles of the log-residual learned from cross-validation."""
    return pred * np.exp(q_lo), pred * np.exp(q_hi)

def risk_flags(row, model_popularity=None):
    """Plain-language warnings for the app: situations where cross-validation showed the model is LESS reliable."""
    f = []
    if str(row.get("fuel_group")) == "electrique": f.append("Electric car: very few examples in the data (about 1.6%), expect larger errors (~20-25%).")
    if pd.isna(row.get("power_hp")): f.append("Horsepower missing: it was estimated from similar cars, error is typically ~4 points higher.")
    if pd.notna(row.get("car_age")) and row["car_age"] >= 16: f.append("Very old car: old cars are priced by condition/collector value, which the data does not capture (~20% error).")
    if model_popularity is None:
        model_popularity = row.get("model_popularity")
    if pd.notna(model_popularity) and model_popularity < 5:
        f.append("Rare model (fewer than 5 similar ads): the model name carries little information.")
    return f


def fitted_model_popularity(model, brand_model):
    """Return the training-fold count for a model name from a fitted pipeline or blend."""
    members = getattr(model, "fitted_", [model])
    for member in members:
        regressor = getattr(member, "regressor_", None)
        if regressor is None:
            continue
        group_fill = regressor.named_steps.get("gf")
        if group_fill is not None:
            return int(group_fill.pop_.get(brand_model, 0))
    return 0
