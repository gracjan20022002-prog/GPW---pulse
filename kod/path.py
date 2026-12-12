"""Sprawdzenie końca potoku: czy tabela gold w Athenie ma komplet dat.

Używa go control.py. Uruchomiony osobno wypisuje wynik na ekran, a zmienna DROGA_DATA pozwala
sprawdzić inny dzień niż dzisiejszy.
"""
import pandas as pd
from datetime import date
from config import ticker, WYNIKI_ATHENY, REGION, BAZA
from pyathena import connect
import os
def sprawdz_daty(df, spolki, dzis):
    """Zwraca listę problemów: brak dzisiejszej sesji, data z przyszłości, różna liczba dni, brak spółki.

    Zna dni tygodnia, ale nie kalendarz giełdy, więc święto w dzień roboczy zgłosi jako brak sesji.
    """
    problemy = []
    df["dzien"] = pd.to_datetime(df["data"]).dt.date
    if dzis.weekday() < 5:
        for t in spolki:
            dobre_dni = df[df["spolka"] == t]["dzien"].tolist()
            if dzis not in dobre_dni:
                problemy.append(f"{t} brak wpisu z: {dzis}")
    przyszle = df[df["dzien"] > dzis]
    for spolka in przyszle["spolka"].unique():
        przyszle_daty = przyszle[przyszle["spolka"] == spolka]["dzien"].max()
        problemy.append(f"{spolka}: wpis z przyszłości: {przyszle_daty}, dziś jest: {dzis}")
    ile = df.groupby("spolka")["dzien"].nunique()
    if ile.nunique() > 1:
        problemy.append(f"Różna liczba dni między spółkami: {ile.to_dict()}")
    obecne = df["spolka"].tolist()    
    for t in spolki:
        if t not in obecne:
            problemy.append(f"{t}: Brak w tabeli")
    return problemy
def pobierz_dane():
    """Pobiera spółki i daty z tabeli gold_dane_dzienne w Athenie."""
    con = connect(
        s3_staging_dir=WYNIKI_ATHENY,
        region_name=REGION,
        schema_name=BAZA
    )
    df = pd.read_sql("SELECT spolka, data FROM gold_dane_dzienne", con)
    return df
if __name__ == "__main__":
    df = pobierz_dane()
    print(len(df))
    wynik = sprawdz_daty(df, ticker, date.fromisoformat(os.environ.get("DROGA_DATA", str(date.today()))))
    if wynik:
        print("Dane: Problem - "+"; ".join(wynik))
    else: 
        print("Dane: OK")