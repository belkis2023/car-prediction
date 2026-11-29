import os, re, sys
import numpy as np
import pandas as pd

REF_YEAR = 2026
PRICE_MIN, PRICE_MAX = 3_000, 1_000_000
YEAR_MIN = 1980
MILEAGE_MAX = 600_000
POWER_CV_RANGE = (2, 60)
POWER_HP_RANGE = (30, 1500)
ENGINE_CC_RANGE = (500, 8000)
SEATS_RANGE = (1, 9)
DOORS_RANGE = (1, 6)
RARE_MIN = 10

CAT_COLS = ["brand", "model", "trim", "fuel", "fuel_group", "gearbox", "body_type","governorate", "condition", "color_ext", "color_int", "upholstery", "transmission"]
RARE_COLS = ["trim", "color_ext", "color_int", "upholstery", "governorate", "body_type"]
NUM_COLS = ["year", "car_age", "mileage_km", "km_per_year", "power_cv", "power_hp",  "engine_cc", "previous_owners", "seats", "doors"]

EQUIP_FLAGS = {
    "has_abs": r"^abs$",
    "has_airbags": r"^airbags",
    "has_ac": r"^climatisation",
    "has_auto_ac": r"^climatisation automatique",
    "has_power_steering": r"^direction assist",
    "has_electric_windows": r"^vitres électriques",
    "has_central_locking": r"^fermeture centralisée",
    "has_alloy_wheels": r"^jantes en alliage",
    "has_sunroof": r"^toit (ouvrant|panoramique)",
    "has_gps": r"^navigation",
    "has_rear_camera": r"^caméras? (de recul|360)",
    "has_parking_radar": r"^radar de recul",
    "has_cruise_control": r"^régulateur de vitesse",
    "has_bluetooth": r"^bluetooth",
    "has_smartphone_mirroring": r"^(apple carplay|android auto)",
    "has_heated_seats": r"^sièges chauffants",
    "has_electric_seats": r"^sièges électriques",
    "has_keyless": r"^accès sans clé",
    "has_led_lights": r"(feux à led|phares full led)",
    "has_semi_autonomous": r"^conduite semi-autonome",
}
EQ_COLS = ["equipments_listed", "n_equipments", "n_airbag_types"] + list(EQUIP_FLAGS)

NUM_RE = re.compile(r"\d[\d\s\u00a0\u202f]*")

def to_num(x):
    if pd.isna(x):
        return np.nan
    m = NUM_RE.search(str(x))
    if not m:
        return np.nan
    digits = re.sub(r"\D", "", m.group(0))
    return float(digits) if digits else np.nan

def parse_year(x):
    if pd.isna(x):
        return np.nan
    m = re.search(r"(?:19|20)\d{2}", str(x))
    return float(m.group(0)) if m else np.nan

def norm_text(x):
    if pd.isna(x):
        return np.nan
    s = re.sub(r"\s+", " ", str(x).replace("\xa0", " ")).strip().casefold()
    return s if s else np.nan

def fuel_group(f):
    if pd.isna(f):
        return np.nan
    if "hybride" in f:
        return "hybride"
    if "lectrique" in f:
        return "electrique"
    if "diesel" in f:
        return "diesel"
    if "essence" in f:
        return "essence"
    if "gpl" in f:
        return "gpl"
    return "autre"

def in_range(s, lo, hi):
    return s.where(s.between(lo, hi))

def group_rare(s, min_count):
    counts = s.value_counts()
    rare = counts[counts < min_count].index
    return s.where(~s.isin(rare), "other")

def clean(raw, rare_min=RARE_MIN, verbose=True):
    if pd.api.types.is_numeric_dtype(raw["registration_date"]):
        raise ValueError('Lire le CSV avec pd.read_csv(path, dtype=str) : '
                         'registration_date a ete converti en nombre.')
    df = raw.copy()
    log = [("lignes brutes", 0, len(df))]

    def keep(mask, label):
        nonlocal df
        removed = int((~mask).sum())
        df = df[mask].copy()
        log.append((label, removed, len(df)))

    keep(~df["listing_url"].duplicated(), "doublons (meme URL)")

    df["price_tnd"] = df["price_tnd"].map(to_num)
    df["mileage_km"] = df["mileage_km"].map(to_num)
    df["year"] = df["registration_date"].map(parse_year)
    df["power_cv"] = df["power_cv"].map(to_num)
    df["power_hp"] = df["power_hp"].map(to_num)
    df["engine_cc"] = df["engine_cc"].map(to_num)
    df["previous_owners"] = df["previous_owners"].map(to_num)
    df["seats"] = df["seats"].map(to_num)
    df["doors"] = df["doors"].map(to_num)

    for c in ["brand", "model", "trim", "fuel", "gearbox", "body_type", "governorate",
              "condition", "color_ext", "color_int", "upholstery", "transmission"]:
        df[c] = df[c].map(norm_text)
    df["fuel_group"] = df["fuel"].map(fuel_group)

    keep(df["brand"].notna() & df["model"].notna(), "marque ou modele manquant")
    keep(df["price_tnd"].notna(), "prix manquant (a debattre...)")
    keep(df["price_tnd"].between(PRICE_MIN, PRICE_MAX),
         f"prix aberrant (<{PRICE_MIN} ou >{PRICE_MAX})")
    keep(df["year"].between(YEAR_MIN, REF_YEAR), "annee manquante ou impossible")
    df["car_age"] = REF_YEAR - df["year"]
    keep(df["mileage_km"].notna() & (df["mileage_km"] <= MILEAGE_MAX),
         f"km manquant ou > {MILEAGE_MAX}")
    keep(~((df["mileage_km"] < 500) & (df["car_age"] >= 3)),
         "km < 500 sur voiture de 3 ans ou plus (faux)")
    keep(~df["price_tnd"].astype(int).astype(str).str.fullmatch(r"(\d)\1{3,}"),
         "prix a chiffres repetes (11111, 99999...) = faux")

    df["power_cv"] = in_range(df["power_cv"], *POWER_CV_RANGE)
    df["power_hp"] = in_range(df["power_hp"], *POWER_HP_RANGE)
    df["engine_cc"] = in_range(df["engine_cc"], *ENGINE_CC_RANGE)
    df["seats"] = in_range(df["seats"], *SEATS_RANGE)
    df["doors"] = in_range(df["doors"], *DOORS_RANGE)

    dup_cols = ["brand", "model", "year", "mileage_km", "price_tnd", "governorate"]
    keep(~df.duplicated(subset=dup_cols), "annonces quasi identiques (republiees)")

    df["km_per_year"] = df["mileage_km"] / df["car_age"].clip(lower=1)

    eq = df["equipments"].fillna("").map(
        lambda s: [i.strip().casefold() for i in str(s).split(";") if i.strip()])
    df["equipments_listed"] = eq.map(lambda l: int(len(l) > 0))
    df["n_equipments"] = eq.map(len)
    df["n_airbag_types"] = eq.map(lambda l: sum(i.startswith("airbags") for i in l))
    for col, pat in EQUIP_FLAGS.items():
        rx = re.compile(pat)
        df[col] = eq.map(lambda l: int(any(rx.search(i) for i in l)))
    # bloc equipements absent = INCONNU (pas "aucun equipement") -> NaN, imputation par Balkis
    unk = df["equipments_listed"] == 0
    for col in ["n_equipments", "n_airbag_types"] + list(EQUIP_FLAGS):
        df[col] = df[col].astype(float).mask(unk)

    for c in RARE_COLS:
        df[c] = group_rare(df[c], rare_min)
    for c in CAT_COLS:
        df[c] = df[c].fillna("unknown")

    out = df[CAT_COLS + NUM_COLS + EQ_COLS + ["price_tnd"]].reset_index(drop=True)
    out["year"] = out["year"].astype(int)
    out["car_age"] = out["car_age"].astype(int)

    if verbose:
        print(f"{'etape':58} {'retirees':>8} {'restantes':>9}")
        for label, removed, remaining in log:
            print(f"{label:58} {removed:8d} {remaining:9d}")
        miss = out[NUM_COLS].isna().mean().mul(100).round(1)
        print("\n% de valeurs manquantes (colonnes numeriques) :")
        print(miss[miss > 0].to_string() if (miss > 0).any() else "aucune")
    return out, log

if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "Data/raw/cars_raw.csv"
    dst = sys.argv[2] if len(sys.argv) > 2 else "Data/clean/cars_clean.csv"
    raw = pd.read_csv(src, dtype=str)
    clean_df, _ = clean(raw)
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    clean_df.to_csv(dst, index=False, encoding="utf-8")
    print(f"\nEcrit : {dst}  ({clean_df.shape[0]} lignes, {clean_df.shape[1]} colonnes)")