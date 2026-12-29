"""
====================================================================================================
🥈 GPW Pulse · Silver Layer: one clean table of prices
Joins the history (bronze) with new prices (live) and keeps one row per company and day.
====================================================================================================
The script does the following, in this order:
- Joining: Athena does it, with one query to both tables.
- Types: changes dates and prices from text to the right types.
- Checking: stops and prints the problem when one day has two different prices, a price is empty or the
  list of companies differs from config.py. The previous result stays and gold.py does not start.
- Duplicates: removes the second row for the same day if the price is the same.

Output:
- silver/clean_data.csv on the server.

How it runs: cron on EC2. Both functions are also used by compaction.py.
====================================================================================================
"""
import pandas as pd
import os
import sys
from config import ticker, WYNIKI_ATHENY, REGION, BAZA
from pyathena import connect
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sprawdz_notowania(df, spolki):
    """Returns a list of problems with the data. An empty list means it can be saved."""
    problemy = []
    if set(df["spolka"]) != set(spolki):
        problemy.append(f"Spółki w danych: {sorted(set(df['spolka']))}")
    puste = df[df["cena"].isna()]
    for s, d in zip(puste["spolka"], puste["dzien"]):
        problemy.append(f"{s} {d}: pusta cena")
    ceny = df.dropna(subset=["cena"])
    # a difference below 0.01 PLN comes from number precision, it is not a different price
    ceny["cena"] = ceny["cena"].round(2)
    for (s, d), lista in ceny.groupby(["spolka", "dzien"])["cena"].unique().items():
        if len(lista) > 1:
            problemy.append(f"{s} {d}: różne ceny {sorted(lista.tolist())}")
    return problemy
def jeden_wiersz_na_dzien(df):
    """Sorts the data and keeps one row per company and day, without the helper column dzien."""
    dane = df.sort_values(["spolka", "data"])
    # the same day can arrive twice, for example when Kafka messages are read again
    dane = dane.drop_duplicates(subset=["dzien", "spolka"], keep = "first")
    dane = dane.drop(columns=["dzien"])
    return dane
if __name__ == "__main__":
    con = connect(
        s3_staging_dir=WYNIKI_ATHENY,
        region_name=REGION,
        schema_name=BAZA
    )
    df = pd.read_sql("SELECT data, cena, spolka FROM bronze UNION SELECT data, cena, spolka FROM live", con)
    df["data"] = pd.to_datetime(df["data"])
    df["cena"] = pd.to_numeric(df["cena"], errors="coerce")
    df["dzien"] = df["data"].dt.date
    problemy = sprawdz_notowania(df, ticker)
    if problemy:
        sys.exit("Silver: problem - " + "; ".join(problemy))
    dane = jeden_wiersz_na_dzien(df)
    print(dane.shape)
    dane.to_csv(os.path.join(BASE_DIR, "silver", "clean_data.csv"), index=False)
