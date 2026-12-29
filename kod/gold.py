"""
====================================================================================================
🥇 GPW Pulse · Gold Layer: price changes and company ranking
Turns clean prices into two tables that are ready for reports and for the website.
====================================================================================================
The script calculates:
- Daily change: percentage difference from the previous session of the same company.
- Change over the whole period: from the first to the last price of a company.
- Monthly volatility: standard deviation of the daily changes.
- Ranking: the most volatile full month of each company. The first and the last month of data are left
  out, and so are months shorter than MIN_DNI, because a few sessions do not give a comparable result.

Output:
- dane_dzienne.csv: one row per company and session.
- ranking.csv: one row per company.

How it runs: cron on EC2, after silver.py succeeds. With GOLD_DO_S3=1 both files go to S3, where the
Athena tables read them.
====================================================================================================
"""
import pandas as pd
import os
import boto3
from config import BUCKET
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_DNI = 15
def dodaj_zmiany(gold):
    """Adds the month and the percentage change from the previous session of the same company."""
    gold["zmiana_proc"] = (gold.groupby("spolka")["cena"].pct_change())*100
    gold["miesiac"] = gold["data"].dt.to_period("M")
    return gold
def licz_caly_okres(gold):
    """Returns one row per company: first price, last price and the change between them in percent."""
    calk_zmiana = gold.groupby("spolka")["cena"].agg(["first", "last"]).reset_index()
    calk_zmiana["calk_roznica"] = ((calk_zmiana["last"]-calk_zmiana["first"])/calk_zmiana["first"])*100
    return calk_zmiana
def licz_miesiace(gold):
    """Returns one row per company and month: volatility, number of changes, first and last month of the company."""
    zmiana_msc = gold.groupby(["spolka", "miesiac"])["zmiana_proc"].agg(["std", "count"]).reset_index()
    zakres = gold.groupby("spolka")["miesiac"].agg(["min", "max"]).rename(columns={"min": "pierwszy_miesiac", "max": "ostatni_miesiac"}).reset_index()
    return zmiana_msc.merge(zakres, on="spolka")
def wybierz_pelne(zmiana_msc, min_dni):
    """Keeps only full months: without the first, the last and those shorter than min_dni."""
    return zmiana_msc[(zmiana_msc["miesiac"] != zmiana_msc["pierwszy_miesiac"]) & (zmiana_msc["miesiac"] != zmiana_msc["ostatni_miesiac"]) & (zmiana_msc["count"] >= min_dni)]
def zbuduj_ranking(pelne, calk_zmiana):
    """Joins the most volatile full month of each company with its change over the whole period."""
    calk_zmiana = calk_zmiana.rename(columns={"first":"pierwsza_cena", "last":"ostatnia_cena", "calk_roznica":"zmiana_caly_okres"})
    sp_rank = pelne.sort_values(by="std", ascending=False).groupby("spolka").head(1).merge(calk_zmiana, on="spolka", how="right")
    return sp_rank.rename(columns={"std": "odchylenie_standardowe", "count": "dni"}).drop(columns=["pierwszy_miesiac", "ostatni_miesiac"])
if __name__ == "__main__":
    gold = pd.read_csv(os.path.join(BASE_DIR, "silver", "clean_data.csv"))
    print(gold.shape)
    gold["data"] = pd.to_datetime(gold["data"])
    gold["cena"] = pd.to_numeric(gold["cena"], errors="coerce")
    gold = dodaj_zmiany(gold)
    calk_zmiana = licz_caly_okres(gold)
    print(calk_zmiana.sort_values(by="calk_roznica", ascending=False))
    zmiana_msc = licz_miesiace(gold)
    pelne = wybierz_pelne(zmiana_msc, MIN_DNI)
    print(f"Pełna liczba wierszy tabeli miesięcznej: {len(zmiana_msc)}, Prawidłowa liczba wierszy tabeli miesięcznej: {len(pelne)}")
    sp_rank = zbuduj_ranking(pelne, calk_zmiana)
    print(sp_rank)
    gold.to_csv(os.path.join(BASE_DIR, "gold", "dane_dzienne.csv"), index=False)
    sp_rank.to_csv(os.path.join(BASE_DIR, "gold", "ranking.csv"), index=False)
    if os.environ.get("GOLD_DO_S3") == "1":
        s3 = boto3.client("s3")
        for nazwa in ["dane_dzienne", "ranking"]:
            s3.upload_file(os.path.join(BASE_DIR, "gold", f"{nazwa}.csv"), BUCKET, f"gold/{nazwa}/{nazwa}.csv")
            print(f"S3: wysłano {nazwa}.csv")
    else:
        print("S3: Pominięto, brak GOLD_DO_S3 == 1")
