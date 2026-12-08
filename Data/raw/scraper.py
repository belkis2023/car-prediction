"""
Scraper automobile.tn (Occasion) -> cars_raw.csv
- Sauvegarde chaque annonce des qu'elle est lue (rien n'est perdu en cas de crash)
- Reprise automatique : relancer le script saute les annonces deja enregistrees
- S'arrete proprement en cas de blocage (403) : on NE contourne PAS

Etape 1 (test)  : MAX_LISTINGS = 30  -> verifier cars_raw.csv
Etape 2 (reel)  : MAX_LISTINGS = 3000 -> relancer (il continue apres les 30 premieres)

Installation : pip install requests beautifulsoup4 lxml
Lancement    : python scraper_full.py
"""
import csv
import json
import os
import re
import time

import requests
from bs4 import BeautifulSoup

# ----------------------------- REGLAGES -----------------------------
MAX_LISTINGS = 3000     
START_PAGE = 1
MAX_PAGES = 400
DELAY = 2              # secondes entre deux requetes (ne pas descendre sous 1)
OUT_CSV = "cars_raw.csv"
FAILED_TXT = "failed_urls.txt"
# ---------------------------------------------------------------------

BASE = "https://www.automobile.tn"
RESULTS_URL = BASE + "/fr/occasion/s="
HEADERS = {
    "User-Agent": "Mozilla/5.0 (projet etudiant ML - collecte limitee)",
    "Accept-Language": "fr-FR,fr;q=0.9",
}

COLUMNS = [
    "listing_url", "brand", "model", "registration_date", "mileage_km", "fuel",
    "gearbox", "power_cv", "body_type", "governorate", "condition",
    "previous_owners", "equipments", "price_tnd",
    # optionnelles
    "ad_date", "color_ext", "color_int", "upholstery", "seats", "doors",
    "engine_cc", "transmission", "trim", "power_hp",
]

LABELS = {
    "brand": ["marque"],
    "model": ["modèle", "modele"],
    "registration_date": ["mise en circulation"],
    "mileage_km": ["kilométrage", "kilometrage"],
    "fuel": ["énergie", "energie"],
    "gearbox": ["boite vitesse", "boîte vitesse", "boite de vitesse"],
    "power_cv": ["puissance fiscale"],
    "body_type": ["carrosserie"],
    "governorate": ["gouvernorat"],
    "condition": ["état général", "etat general"],
    "previous_owners": ["anciens propriétaires", "anciens proprietaires"],
    "ad_date": ["date de l'annonce"],
    "color_ext": ["couleur extérieure", "couleur exterieure"],
    "color_int": ["couleur intérieure", "couleur interieure"],
    "upholstery": ["sellerie"],
    "seats": ["nombre de places"],
    "doors": ["nombre de portes"],
    "engine_cc": ["cylindrée", "cylindree"],
    "transmission": ["transmission"],
    "power_hp": ["puissance thermique", "puissance"],
}


class Blocked(Exception):
    pass


session = requests.Session()
session.headers.update(HEADERS)


def norm(s):
    s = s.replace("\u2019", "'").replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip().casefold()


def clean(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def value_after_label(soup, aliases):
    aliases = {norm(a) for a in aliases}
    for node in soup.find_all(string=lambda s: s and norm(s) in aliases):
        el = node.parent
        for _ in range(3):
            if el is None:
                break
            sib = el.find_next_sibling()
            if sib is not None:
                txt = clean(sib.get_text(" ", strip=True))
                if txt:
                    return txt
            el = el.parent
    return ""


def get_jsonld_car(soup):
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(data, dict) and data.get("@type") == "Car":
            return data
    return {}


def get_equipments(soup):
    """Coches du bloc Equipements uniquement, separees par ';'."""
    sel = ".equipments-wrapper .checked-specs li .spec-value"
    items = [clean(el.get_text(" ", strip=True)) for el in soup.select(sel)]
    return ";".join(dict.fromkeys(i for i in items if i))


def get_trim(soup):
    h1 = soup.select_one("h1.occasion-title")
    if not h1:
        return ""
    for sp in h1.find_all("span", recursive=False):
        if "h5" not in (sp.get("class") or []):
            return clean(sp.get_text(" ", strip=True))
    return ""


def parse_listing(url, html):
    soup = BeautifulSoup(html, "lxml")
    ld = get_jsonld_car(soup)
    # ne garder que l'annonce : retirer la fenetre "cote" et les annonces similaires
    for junk in soup.select("#coteModal, .carousel-occasions-widget"):
        junk.decompose()
    row = {c: "" for c in COLUMNS}

    canon = soup.find("link", rel="canonical")
    row["listing_url"] = canon["href"] if canon and canon.get("href") else url

    for col, aliases in LABELS.items():
        row[col] = value_after_label(soup, aliases)

    fallbacks = {
        "brand": (ld.get("brand") or {}).get("name", ""),
        "registration_date": ld.get("dateVehicleFirstRegistered", ""),
        "mileage_km": (ld.get("mileageFromOdometer") or {}).get("value", ""),
        "fuel": ld.get("fuelType", ""),
        "body_type": ld.get("bodyType", ""),
        "color_ext": ld.get("color", ""),
        "transmission": ld.get("vehicleTransmission", ""),
    }
    for col, val in fallbacks.items():
        if not row[col] and val != "":
            row[col] = str(val)

    if not row["governorate"] and soup.title and soup.title.string:
        m = re.search(r"\bà\s+(.+)$", clean(soup.title.string))
        if m:
            row["governorate"] = m.group(1)

    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        m = re.search(r"prix\s*:\s*(.+)$", meta["content"], flags=re.I)
        if m:
            row["price_tnd"] = clean(m.group(1))
    if not row["price_tnd"]:
        price = (ld.get("offers") or {}).get("price", "")
        row["price_tnd"] = f"{price} DT" if price != "" else ""

    row["equipments"] = get_equipments(soup)
    row["trim"] = get_trim(soup)
    if "ch" not in row["power_hp"].lower():   # garde-fou : ex. "75 ch dyn"
        row["power_hp"] = ""
    return row


def fetch(url, tries=3, allow_redirects=True):
    for attempt in range(1, tries + 1):
        try:
            r = session.get(url, timeout=30, allow_redirects=allow_redirects)
        except requests.RequestException as e:
            wait = 5 * attempt
            print(f"   erreur reseau ({e.__class__.__name__}), pause {wait}s")
            time.sleep(wait)
            continue
        if r.status_code == 200:
            r.encoding = "utf-8"
            return r.text
        if r.status_code in (429, 503):
            wait = 30 * attempt
            print(f"   site surcharge ({r.status_code}), pause {wait}s")
            time.sleep(wait)
            continue
        if r.status_code == 403:
            raise Blocked(url)
        if r.status_code == 404:
            return None
        if 300 <= r.status_code < 400 and not allow_redirects:
            return None
        print(f"   statut {r.status_code}, nouvel essai")
        time.sleep(5)
    return None


LISTING_RE = re.compile(r"/fr/occasion/(?:s=/(?:\d+/)?)?([a-z0-9\-]+)/([a-z0-9\-]+)/(\d+)")


def extract_listing_links(html):
    soup = BeautifulSoup(html, "lxml")
    links = {}
    for a in soup.find_all("a", href=True):
        m = LISTING_RE.search(a["href"])
        if m:
            brand, model, ad_id = m.groups()
            links[ad_id] = f"{BASE}/fr/occasion/{brand}/{model}/{ad_id}"
    return list(links.values())


def listing_id(url):
    m = re.search(r"/(\d+)/?$", url)
    return m.group(1) if m else url


def page_url(n):
    return RESULTS_URL if n == 1 else f"{RESULTS_URL}/{n}"


def load_done():
    done = set()
    if os.path.exists(OUT_CSV):
        with open(OUT_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                done.add(listing_id(row["listing_url"]))
    return done


def log_failed(url):
    with open(FAILED_TXT, "a", encoding="utf-8") as f:
        f.write(url + "\n")


def main():
    done = load_done()
    count = len(done)
    print(f"{count} annonces deja dans {OUT_CSV} | objectif : {MAX_LISTINGS}")
    new_file = not os.path.exists(OUT_CSV)

    with open(OUT_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if new_file:
            w.writeheader()
        try:
            for page in range(START_PAGE, MAX_PAGES + 1):
                if count >= MAX_LISTINGS:
                    break
                html = fetch(page_url(page))
                time.sleep(DELAY)
                links = extract_listing_links(html) if html else []
                if not links:
                    print(f"[page {page}] aucune annonce -> fin")
                    break
                new = [l for l in links if listing_id(l) not in done]
                print(f"[page {page}] {len(links)} annonces, {len(new)} nouvelles")
                for url in new:
                    if count >= MAX_LISTINGS:
                        break
                    html = fetch(url)
                    time.sleep(DELAY)
                    if not html:
                        log_failed(url)
                        print("   ECHEC :", url)
                        continue
                    row = parse_listing(url, html)
                    w.writerow(row)
                    f.flush()
                    done.add(listing_id(url))
                    count += 1
                    n_eq = len(row["equipments"].split(";")) if row["equipments"] else 0
                    print(f"   {count}/{MAX_LISTINGS} {row['brand']} {row['model']}"
                          f" | {row['price_tnd']} | equip={n_eq}")
        except Blocked as e:
            print(f"\nBLOQUE (403) sur {e}. Arret propre : les donnees deja"
                  f" recoltees sont dans {OUT_CSV}. Previens Islem, ne pas contourner.")
        except KeyboardInterrupt:
            print("\nArret manuel : donnees sauvegardees, relancer pour reprendre.")

    print(f"\nTermine : {count} annonces dans {OUT_CSV}")


if __name__ == "__main__":
    main()