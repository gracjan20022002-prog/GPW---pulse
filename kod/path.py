"""
====================================================================================================
🔎 GPW Pulse · Date Check: the end of the pipeline in Athena
Checks if the table gold_dane_dzienne has all the dates it should have. Used by control.py.
====================================================================================================
The script looks for four problems:
- No session for today on a working day.
- A date from the future.
- A different number of days between companies.
- A company that is missing from the table.

How it runs: as part of control.py or on its own, then it prints the result on the screen. The variable
DROGA_DATA lets you check a different day.
====================================================================================================
"""
import pandas as pd
from datetime import date
from config import ticker, WYNIKI_ATHENY, REGION, BAZA
from pyathena import connect
import os
def sprawdz_daty(df, spolki, dzis):
    """Returns a list of problems: no session today, a date from the future, different number of days, missing company.

    It knows the days of the week but not the stock exchange calendar, so a holiday on a working day
    is reported as a missing session.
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
    """Downloads companies and dates from the table gold_dane_dzienne in Athena."""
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