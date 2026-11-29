import pandas as pd
df = pd.read_csv("cars_raw.csv", dtype=str)
print(len(df), df["listing_url"].nunique())
