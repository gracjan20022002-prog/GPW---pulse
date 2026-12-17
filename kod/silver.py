"""Silver: łączy historię (bronze) z nowymi notowaniami (live) i czyści wynik.

Łączenie wykonuje Athena, a pandas poprawia typy i zostawia jeden wiersz na spółkę i dzień.
Skrypt zatrzymuje się i wypisuje problem, gdy ten sam dzień ma dwie różne ceny, cena jest pusta albo
zestaw spółek jest inny niż w config.py. Poprzedni wynik zostaje wtedy nietknięty, a gold.py nie rusza.

Z obu funkcji korzysta też compaction.py.

Wynik: silver/clean_data.csv na serwerze. Uruchamia go cron na EC2.
"""
import pandas as pd
import os
import sys
from config import ticker, WYNIKI_ATHENY, REGION, BAZA
from pyathena import connect
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sprawdz_notowania(df, spolki):
    """Zwraca listę problemów z danymi. Pusta lista znaczy, że można zapisywać."""
    problemy = []
    if set(df["spolka"]) != set(spolki):
        problemy.append(f"Spółki w danych: {sorted(set(df['spolka']))}")
    puste = df[df["cena"].isna()]
    for s, d in zip(puste["spolka"], puste["dzien"]):
        problemy.append(f"{s} {d}: pusta cena")
    ceny = df.dropna(subset=["cena"])
    # różnica poniżej grosza to dokładność zapisu liczby, a nie inna cena
    ceny["cena"] = ceny["cena"].round(2)
    for (s, d), lista in ceny.groupby(["spolka", "dzien"])["cena"].unique().items():
        if len(lista) > 1:
            problemy.append(f"{s} {d}: różne ceny {sorted(lista.tolist())}")
    return problemy
def jeden_wiersz_na_dzien(df):
    """Sortuje dane i zostawia jeden wiersz na spółkę i dzień, bez pomocniczej kolumny dzien."""
    dane = df.sort_values(["spolka", "data"])
    # ten sam dzień może przyjść dwa razy, np. po powtórnym odczycie z Kafki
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
