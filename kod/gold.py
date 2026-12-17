"""Liczy dzienne zmiany cen i ranking spółek.
Powstają dwa pliki:
    dane_dzienne.csv  każda sesja ze zmianą procentową do poprzedniej i miesiącem
    ranking.csv       wiersz na spółkę: zmiana za cały okres i najbardziej zmienny pełny miesiąc

Zmienność miesiąca to odchylenie standardowe dziennych zmian. Pierwszy i ostatni miesiąc danych
oraz miesiące krótsze niż MIN_DNI odpadają, bo kilka sesji nie daje porównywalnego wyniku.

Uruchamia go cron na EC2 po silver.py. Przy GOLD_DO_S3=1 wysyła oba pliki do S3, gdzie czytają je tabele w Athenie.
"""
import pandas as pd
import os
import boto3
from config import BUCKET
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_DNI = 15
def dodaj_zmiany(gold):
    """Dopisuje zmianę procentową do poprzedniej sesji tej samej spółki i miesiąc."""
    gold["zmiana_proc"] = (gold.groupby("spolka")["cena"].pct_change())*100
    gold["miesiac"] = gold["data"].dt.to_period("M")
    return gold
def licz_caly_okres(gold):
    """Zwraca wiersz na spółkę: pierwsza cena, ostatnia cena i zmiana między nimi w procentach."""
    calk_zmiana = gold.groupby("spolka")["cena"].agg(["first", "last"]).reset_index()
    calk_zmiana["calk_roznica"] = ((calk_zmiana["last"]-calk_zmiana["first"])/calk_zmiana["first"])*100
    return calk_zmiana
def licz_miesiace(gold):
    """Zwraca wiersz na spółkę i miesiąc: zmienność, liczba zmian oraz pierwszy i ostatni miesiąc spółki."""
    zmiana_msc = gold.groupby(["spolka", "miesiac"])["zmiana_proc"].agg(["std", "count"]).reset_index()
    zakres = gold.groupby("spolka")["miesiac"].agg(["min", "max"]).rename(columns={"min": "pierwszy_miesiac", "max": "ostatni_miesiac"}).reset_index()
    return zmiana_msc.merge(zakres, on="spolka")
def wybierz_pelne(zmiana_msc, min_dni):
    """Zostawia pełne miesiące: bez pierwszego, ostatniego i krótszych niż min_dni."""
    return zmiana_msc[(zmiana_msc["miesiac"] != zmiana_msc["pierwszy_miesiac"]) & (zmiana_msc["miesiac"] != zmiana_msc["ostatni_miesiac"]) & (zmiana_msc["count"] >= min_dni)]
def zbuduj_ranking(pelne, calk_zmiana):
    """Łączy najbardziej zmienny pełny miesiąc każdej spółki z jej zmianą za cały okres."""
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
