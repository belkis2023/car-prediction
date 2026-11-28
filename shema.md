# Data contract: used cars (automobile.tn, "Occasion" only)

Raw file:   data/raw/cars_raw.csv     (Amani)
Clean file: data/clean/cars_clean.csv (Islem)
Format: UTF-8, comma-separated, one row per listing.

## Core columns (should exist on every listing)
| column            | example                | source on the page            |
|-------------------|------------------------|-------------------------------|
| listing_url       | https://...            | address of the ad             |
| brand             | Mercedes-Benz          | Marque                        |
| model             | CLE Coupé              | Modèle                        |
| registration_date | 07.2001                | Mise en circulation (raw)     |
| mileage_km        | 350 000 KM             | Kilométrage (raw)             |
| fuel              | Essence                | Énergie                       |
| gearbox           | Manuelle               | Boite vitesse                 |
| power_cv          | 11 CV                  | Puissance fiscale             |
| body_type         | Coupé                  | Carrosserie                   |
| governorate       | Ben Arous              | Gouvernorat                   |
| condition         | Très bon               | État général                  |
| previous_owners   | 1ère main              | Anciens propriétaires         |
| equipments        | ABS;Climatisation;...  | all checkmarks of Équipements |
| price_tnd         | 24 500 DT              | TARGET (raw)                  |

## Optional columns (empty cell if missing)
ad_date, color_ext, color_int, upholstery, seats, doors, engine_cc,
transmission, seller_type

## Rules
- Amani saves RAW text exactly as shown ("350 000 KM", "24 500 DT"). Islem cleans.
- `equipments`: ONE cell, items separated by `;` (semicolon), site's wording.
  Empty if the listing has no equipment block.
- Missing value = empty cell (never "N/A", "-" or 0).
- If the price is missing or says "à débattre", leave price_tnd empty.
- Do NOT scrape "La cote automobile.tn" (data leakage).
- No filter on car age: old cars are kept. Islem only removes invalid
  values (fake prices, impossible mileage) during cleaning.
- Do not rename/add/remove columns without telling the others.