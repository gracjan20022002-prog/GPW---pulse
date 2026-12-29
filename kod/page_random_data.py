"""
====================================================================================================
🎲 GPW Pulse · Demo Website: made-up prices and events
Creates data for three made-up companies, so that the website can be shown in public.
====================================================================================================
The script does the following, in this order:
- Session days: working days without the stock exchange holidays listed in SWIETA.
- Prices: random changes with a fixed seed, so every run gives the same prices for the same days.
- Calculations: the same functions from gold.py and data_stream.py that process the real companies.
- Events: made-up reports and dividends, and real days off on the stock exchange.

Output:
- pokaz/dane.js

The list SWIETA ends in 2028. After that the script stops and reports that the new dates are missing.

How it runs: GitHub Actions (strona.yml) or by hand. It does not need access to AWS.
====================================================================================================
"""
import os
import sys
import numpy as np
import pandas as pd
from datetime import date, timedelta
from gold import dodaj_zmiany, licz_caly_okres, licz_miesiace, wybierz_pelne, zbuduj_ranking, MIN_DNI
from data_stream import sprawdz_pliki, zbuduj_dane, zapisz_js
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POCZATEK = "2023-08-14"
KONIEC = str(date.today())
ZIARNO = 2026
SPOLKI = {"ALFA": "Alfa", "BETA": "Beta", "GAMMA": "Gamma"}
START = {"ALFA": 48.0, "BETA": 120.0, "GAMMA": 22.0}
SWIETA = ["2023-08-15", "2023-11-01", "2023-12-25", "2023-12-26", "2024-01-01", "2024-03-29", "2024-04-01",
          "2024-05-01", "2024-05-03", "2024-05-30", "2024-08-15", "2024-11-01", "2024-11-11", "2024-12-24",
          "2024-12-25", "2024-12-26", "2024-12-31", "2025-01-01", "2025-01-06", "2025-04-18", "2025-04-21",
          "2025-05-01", "2025-06-19", "2025-08-15", "2025-11-11", "2025-12-24", "2025-12-25", "2025-12-26",
          "2025-12-31", "2026-01-01", "2026-01-06", "2026-04-03", "2026-04-06", "2026-05-01", "2026-06-04",
          "2026-11-11", "2026-12-24", "2026-12-25", "2026-12-31", "2027-01-01", "2027-01-06", "2027-03-26",
          "2027-03-29", "2027-05-03", "2027-05-27", "2027-11-01", "2027-11-11", "2027-12-24", "2027-12-31",
          "2028-01-06", "2028-04-14", "2028-04-17", "2028-05-01", "2028-05-03", "2028-06-15", "2028-08-15",
          "2028-11-01", "2028-12-25", "2028-12-26"]
KALENDARZ = [
             (3, "raport", "Raport roczny", "styczeń-grudzień", -1),
             (5, "raport", "Raport kwartalny", "styczeń-marzec", 0),
             (6, "dyw", "Dzień dywidendy", "za rok", -1),
             (8, "raport", "Raport półroczny", "styczeń-czerwiec", 0),
             (11, "raport", "Raport kwartalny", "lipiec-wrzesień", 0)]
def dni_sesji(od, do, swieta):
    """Returns working days between two dates, without stock exchange holidays."""
    dni = pd.bdate_range(od, do).strftime("%Y-%m-%d").tolist()
    return [d for d in dni if d not in swieta]
def wymysl_ceny(dni, start, ziarno):
    """Draws random daily changes and builds the prices of each company from them, starting from START."""
    tabele = []
    for i, t in enumerate(start):
        rng = np.random.default_rng(ziarno + i)
        zmiany = rng.normal(0.0005, 0.023, len(dni))
        zmiany[0] = 0
        ceny = np.round(start[t] * np.cumprod(1 + zmiany), 2)
        tabele.append(pd.DataFrame({"data": [d + " 17:00:00" for d in dni], "cena": ceny, "spolka": t}))
    return pd.concat(tabele, ignore_index=True)
def policz_gold(ceny):
    """Calculates the daily table and the ranking with functions from gold.py, in the same shape as the real files."""
    gold = ceny.copy()
    gold["data"] = pd.to_datetime(gold["data"])
    gold = dodaj_zmiany(gold)
    calk_zmiana = licz_caly_okres(gold)
    pelne = wybierz_pelne(licz_miesiace(gold), MIN_DNI)
    ranking = zbuduj_ranking(pelne, calk_zmiana)
    ranking["miesiac"] = ranking["miesiac"].astype(str)
    gold["dzien"] = gold["data"].dt.strftime("%Y-%m-%d")
    return gold, ranking
def dzien_roboczy(d):
    """Moves a date from a weekend to the next Monday."""
    while d.weekday() >= 5:
        d = d + timedelta(days=1)
    return d
def wymysl_wydarzenia(spolki, od, koniec, swieta):
    """Builds the calendar: days off on the stock exchange, and reports and dividends of each company."""
    wydarzenia = [{"d": d, "t": "GPW", "typ": "wolne", "tyt": "Brak sesji", "op": "dzień wolny na giełdzie"} for d in swieta]
    for i, t in enumerate(spolki):
        for rok in range(int(od[:4]), int(koniec[:4]) + 2):
            for miesiac, typ, tyt, okres, przes in KALENDARZ:
                d = str(dzien_roboczy(date(rok, miesiac, 10+4*i)))
                if d < od:
                    continue
                st = "minione" if d <= koniec else "zapowiedziane"
                wydarzenia.append({
                    "d": d,
                    "t": t,
                    "typ": typ,
                    "tyt": tyt,
                    "op": f"{okres} {rok + przes}",
                    "st": st
                })
    return sorted(wydarzenia, key=lambda w: w["d"])
if __name__ == "__main__":
    if KONIEC[:4] > SWIETA[-1][:4]:
        sys.exit(f"Pokaz: problem - brak dni wolnych GPW na rok {KONIEC[:4]}")
    dni = dni_sesji(POCZATEK, KONIEC, SWIETA)
    gold, ranking = policz_gold(wymysl_ceny(dni, START, ZIARNO))
    problemy = sprawdz_pliki(gold, ranking, list(SPOLKI), KONIEC, 0)
    if problemy:
        sys.exit("Pokaz: problem - "+"; ".join(problemy))
    dane = zbuduj_dane(gold, ranking, list(SPOLKI))
    dane["pokaz"] = True
    dane["spolki"] = [{"t": t, "nazwa": n} for t, n in SPOLKI.items()]
    dane["wydarzenia"] = wymysl_wydarzenia(SPOLKI, POCZATEK, KONIEC, SWIETA)
    os.makedirs(os.path.join(BASE_DIR, "pokaz"), exist_ok=True)
    zapisz_js(dane, os.path.join(BASE_DIR, "pokaz", "dane.js"))
    ostatnie = ", ".join([f"{t} {dane['ceny'][t][-1]}" for t in dane["ceny"]])
    print(f"Pokaz: {len(dane['daty'])} sesji ({dane['daty'][0]} - {dane['daty'][-1]}), {len(dane['wydarzenia'])} wydarzeń, ostatnie: {ostatnie}")