"""
====================================================================================================
🛡️ GPW Pulse · Control Script: log, data and notification
The last step of the pipeline. Checks if the run was successful and reports to healthchecks.io.
====================================================================================================
1. Run log:
   - Looks for proof that every step worked: each company saved, messages read from Kafka and two files
     sent to S3. It does not rely on searching for the word "error".
   - Reports held back days and unhandled errors (Traceback) as a failure.

2. Data in Athena:
   - Checks the dates in the gold table with functions from path.py.

3. Notification:
   - On failure it sends the list of problems together with the run log.
   - No notification also raises an alarm in healthchecks.io, so a server that is down is noticed too.

Environment variables:
- STROZ_URL: secret address for notifications. Without it the result goes only to the log.
- KONTROLA_LOG, KONTROLA_DATA: a different log and date, for manual checks.

How it runs: cron on EC2, after the Gold layer.
====================================================================================================
"""
from config import ticker
import os
import sys
import requests
from datetime import date
from path import sprawdz_daty, pobierz_dane
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sprawdz_blok(blok, spolki, dzis):
    """Returns a list of problems found in the log of one run. An empty list means a successful run."""
    bledy = []
    if f"Data pomiaru Producenta: {dzis}" not in blok:
        bledy.append(f"Brak pomiaru producenta z {dzis}")
    zapisane = [linia.split(":")[0] for linia in blok.splitlines() if "stan: zapisane" in linia]
    for spolka in spolki:
        if spolka not in zapisane:
            bledy.append(f"{spolka}: brak 'stan: zapisane'")
    wstrzymane = [linia.split(":")[0] for linia in blok.splitlines() if "wstrzymane" in linia]
    for spolka in spolki:
        if spolka in wstrzymane:
            bledy.append(f"{spolka}: wstrzymane dni")
    if "Odebrano" not in blok:
        bledy.append("Konsument nie ukończył zadania: Brak linii 'Odebrano'")
    ile = blok.count("S3: wysłano")
    if ile != 2:
        bledy.append(f"S3: wysłano {ile} razy")
    if "Traceback" in blok:
        bledy.append("Wystąpił błąd: Traceback")
    return bledy
def wytnij_blok(tekst):
    """Cuts the last run out of the whole log, without the lines added by the control script itself."""
    linie = tekst.splitlines()
    start = None
    for i in range(len(linie)):
        if linie[i].startswith("=== Data pomiaru Producenta"):
            start = i
    if start is None:
        return ""
    dzisiejsze = [linia for linia in linie[start:] if not linia.startswith("Kontrola:")]
    return "\n".join(dzisiejsze)
if __name__ == "__main__":
    try:
        KONTROLA_LOG = os.environ.get("KONTROLA_LOG", os.path.join(BASE_DIR, "companies", "errors.txt"))
        KONTROLA_DATA = os.environ.get("KONTROLA_DATA", str(date.today()))
        STROZ_URL = os.environ.get("STROZ_URL")
        with open(KONTROLA_LOG, encoding = "utf-8") as plik:
            raport = plik.read()
        blok = wytnij_blok(raport)
        blad = sprawdz_blok(blok, ticker, KONTROLA_DATA)
        dzis = date.fromisoformat(KONTROLA_DATA)
        try:
            dane = pobierz_dane()
            print(f"Kontrola: Dane {len(dane)} wierszy")
            blad = blad + sprawdz_daty(dane, ticker, dzis)
        except Exception as e:
            blad.append(f"Athena: Błąd - {e}")
        if blad:
            tekst = "Kontrola: AWARIA - " + "; ".join(blad)
        else:
            tekst = "Kontrola: OK"
        print(tekst)
        # a failure goes to the /fail address together with the log, a success is a plain request
        if STROZ_URL:
            if blad:
                odp = requests.post(STROZ_URL + "/fail", data=(tekst + "\n\n" + blok).encode("utf-8"), timeout=10)
            else:
                odp = requests.get(STROZ_URL, timeout=10)
            if odp.status_code != 200:
                print(f"Kontrola: bramka E-mail odpowiedziała: {odp.status_code}")
                sys.exit(1)
        else:
            print("Kontrola: brak adresu stróża")
    except Exception as e:
        print(f"Kontrola: Błąd skryptu - {e}")
        sys.exit(1)