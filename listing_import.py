"""Safe automobile.tn listing import helpers for the Streamlit form."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote, urlsplit

import numpy as np

from Data.raw import scraper
from cleaning import fuel_group as normalize_fuel_group
from cleaning import parse_year, to_num
from car_price_lib import REFERENCE_YEAR, normalize_category


_LISTING_PATH = re.compile(
    r"^/fr/occasion/([a-z0-9-]+)/([a-z0-9-]+)/(\d+)/?$",
    flags=re.IGNORECASE,
)
_ALLOWED_HOSTS = {"automobile.tn", "www.automobile.tn"}
_CATEGORIES = {
    "gearbox": {"automatique", "manuelle", "other"},
    "body_type": {
        "autres", "berline", "citadine", "compacte", "coupe", "monospace",
        "other", "pick up", "suv", "utilitaire",
    },
    "transmission": {"integrale", "propulsion", "traction", "other"},
    "fuel_group": {"diesel", "electrique", "essence", "hybride", "other"},
}


class ListingImportError(ValueError):
    """A listing could not be validated, fetched, or converted to form inputs."""


def validate_listing_url(value: str) -> tuple[str, str, str]:
    """Return a canonical listing URL and its brand/model slugs."""
    if not isinstance(value, str) or not value.strip():
        raise ListingImportError("Paste an automobile.tn used-car listing URL.")

    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except ValueError as error:
        raise ListingImportError("That URL is not valid.") from error
    if (
        parsed.scheme.lower() != "https"
        or parsed.hostname is None
        or parsed.hostname.lower() not in _ALLOWED_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
    ):
        raise ListingImportError("Only HTTPS links from automobile.tn are supported.")

    path = unquote(parsed.path)
    match = _LISTING_PATH.fullmatch(path)
    if match is None:
        raise ListingImportError(
            "That URL does not look like an automobile.tn car-ad page."
        )

    brand_slug, model_slug, _listing_id = match.groups()
    canonical_url = f"{scraper.BASE}{path.rstrip('/')}"
    return canonical_url, brand_slug, model_slug


def _parsed_number(value: Any) -> float | None:
    number = to_num(value)
    if pd_is_missing(number):
        return None
    return float(number)


def pd_is_missing(value: Any) -> bool:
    return value is None or bool(np.isnan(value))


def _category(value: Any, field: str, aliases: dict[str, str] | None = None) -> str:
    normalized = normalize_category(value)
    normalized = (aliases or {}).get(normalized, normalized)
    if not normalized:
        return ""
    if field == "fuel_group":
        normalized = normalize_fuel_group(normalized)
        normalized = normalize_category(normalized)
        return normalized if normalized in _CATEGORIES[field] else "other"
    return normalized if normalized in _CATEGORIES[field] else "other"


def listing_to_form_values(
    listing: dict[str, Any],
    brand_slug: str,
    model_slug: str,
) -> tuple[dict[str, Any], list[str]]:
    """Convert scraper output into editable Streamlit widget values."""
    notes: list[str] = []
    scraped_brand = normalize_category(listing.get("brand"))
    scraped_model = normalize_category(listing.get("model"))
    brand = scraped_brand or normalize_category(brand_slug.replace("-", " "))
    model = scraped_model or normalize_category(model_slug.replace("-", " "))
    year_value = parse_year(listing.get("registration_date"))
    values: dict[str, Any] = {"brand": brand, "model_name": model}

    if year_value is None or pd_is_missing(year_value):
        notes.append("Registration year was not found; please enter it manually.")
    elif not 1950 <= int(year_value) <= REFERENCE_YEAR:
        notes.append("The scraped year is outside the model's supported range; enter it manually.")
    else:
        values["year"] = int(year_value)

    numeric_fields = (
        ("mileage_km", "mileage", "has_mileage", 0, 600_000),
        ("power_hp", "power_hp", "has_hp", 30, 800),
        ("engine_cc", "engine_cc", "has_engine", 600, 7_000),
        ("power_cv", "power_cv", "has_fiscal", 1, 50),
        ("previous_owners", "previous_owners", None, 1, 20),
        ("seats", "seats", None, 1, 9),
        ("doors", "doors", None, 1, 6),
    )
    for source, target, known_key, lower, upper in numeric_fields:
        number = _parsed_number(listing.get(source))
        if number is None:
            if known_key:
                values[known_key] = False
            continue
        if not lower <= number <= upper:
            notes.append(f"{source.replace('_', ' ').capitalize()} was outside the supported range and was left blank.")
            if known_key:
                values[known_key] = False
            continue
        values[target] = int(number)
        if known_key:
            values[known_key] = True

    category_fields = (
        ("fuel", "fuel_group", {"gpl": "other", "autre": "other"}),
        ("gearbox", "gearbox", {"manual": "manuelle", "automatic": "automatique"}),
        ("body_type", "body_type", {"pick-up": "pick up", "pickup": "pick up"}),
        ("transmission", "transmission", {}),
    )
    for source, target, aliases in category_fields:
        raw_value = listing.get(source)
        if raw_value:
            category = _category(raw_value, target, aliases)
            values[target] = category
            if category == "other":
                notes.append(
                    f"{source.replace('_', ' ').capitalize()} '{raw_value}' was not a known training category; "
                    "the form uses 'other'."
                )

    if not values["brand"] or not values["model_name"]:
        raise ListingImportError("Could not identify the brand and model from that listing.")
    return values, notes


def fetch_listing(url: str) -> tuple[dict[str, Any], list[str], str]:
    """Fetch one validated ad with the existing scraper and return form values."""
    canonical_url, brand_slug, model_slug = validate_listing_url(url)
    html = scraper.fetch(canonical_url, allow_redirects=False)
    if html is None:
        raise ListingImportError(
            "The listing could not be fetched (it may be unavailable). You can still enter the details manually."
        )
    listing = scraper.parse_listing(canonical_url, html)
    values, notes = listing_to_form_values(listing, brand_slug, model_slug)
    return values, notes, canonical_url
