# Data contract: used cars (automobile.tn, "Occasion" only)

Raw file:   data/raw/cars_raw.csv     (Amani, produit par scraper_full.py)
Clean file: data/clean/cars_clean.csv (Islem)
Format: UTF-8, comma-separated, one row per listing, same column order as below.

## Core columns (should exist on every listing)
| column            | real example (raw)         | source on the page            |
|-------------------|----------------------------|-------------------------------|
| listing_url       | https://www.automobile.tn/fr/occasion/hyundai/tucson/131335 | canonical link |
| brand             | Hyundai                    | Marque                        |
| model             | Tucson                     | Modèle                        |
| registration_date | 02.2020                    | Mise en circulation           |
| mileage_km        | 143 000 km                 | Kilométrage                   |
| fuel              | Hybride léger diesel       | Énergie                       |
| gearbox           | Automatique                | Boite vitesse                 |
| power_cv          | 7 cv                       | Puissance fiscale             |
| body_type         | SUV                        | Carrosserie                   |
| governorate       | Nabeul                     | Gouvernorat                   |
| condition         | Très bon                   | État général                  |
| previous_owners   | 1ère main                  | Anciens propriétaires         |
| equipments        | ABS;Airbags frontaux;...   | checkmarks of Équipements     |
| price_tnd         | 70 000 DT                  | TARGET (raw)                  |

## Optional columns (empty cell if missing)
| column       | real example      | source on the page              |
|--------------|-------------------|---------------------------------|
| ad_date      | 28.11.2026        | Date de l'annonce               |
| color_ext    | Blanc             | Couleur extérieure              |
| color_int    | Noir              | Couleur intérieure              |
| upholstery   | Tissu             | Sellerie                        |
| seats        | 5                 | Nombre de places                |
| doors        | 4                 | Nombre de portes                |
| engine_cc    | 1598 cm³          | Cylindrée                       |
| transmission | Traction          | Transmission                    |
| trim         | N Line            | Finition (title of the ad)      |
| power_hp     | 136 ch dyn        | Puissance / Puissance thermique |

## Rules
- Amani saves RAW text exactly as shown ("143 000 km", "70 000 DT"). Islem cleans.
- `equipments`: ONE cell, items separated by `;`, in the site's wording.
  Empty if the listing has no Équipements block (= "not listed", not "none").
- Missing value = empty cell (never "N/A", "-" or 0).
- If the price is missing or says "à débattre", leave price_tnd empty.
- Do NOT scrape "La cote automobile.tn" (data leakage).
- No filter on car age: old cars are kept. Islem only removes invalid
  values (fake prices, impossible mileage/engine size) during cleaning.
- Do not rename/add/remove columns without telling the others.

## Changes in this version
- Removed: seller_type (not shown on the ad page).
- Added (optional): trim, power_hp.
- equipments now contains only the real equipment items.

## Known data quality issues (handled by Islem in cleaning)
- engine_cc is entered by sellers and can be wrong (e.g. 4000 cm³ for a 1.4 engine).
- ad_date was identical (28.11.2026) on all test listings, so it is not a reliable feature.
- registration_date format is MM.YYYY (the year is extracted in cleaning).