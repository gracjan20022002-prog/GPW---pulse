"""Kontrola po biegu: sprawdza log i dane, a wynik zgłasza do healthchecks.io.

W logu szuka dowodu, że każdy krok się udał, a nie słowa „error”. W Athenie sprawdza daty, używając
funkcji z path.py. Przy awarii wysyła listę problemów razem z logiem biegu.

Brak zgłoszenia też kończy się alarmem po stronie healthchecks.io, więc wiadomo także o serwerze,
który nie działa.

Uruchamia ją cron na EC2 jako ostatni krok. Zmienne środowiskowe:
    STROZ_URL                     tajny adres zgłoszeń, bez niego wynik trafia tylko do logu
    KONTROLA_LOG, KONTROLA_DATA   inny log i inna data, do ręcznych prób
"""
from config import ticker
import os
import sys
import requests
from datetime import date
from path import sprawdz_daty, pobierz_dane
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sprawdz_blok(blok, spolki, dzis):
    """Zwraca listę problemów w logu jednego biegu. Pusta lista oznacza udany bieg."""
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
    """Wycina z całego logu ostatni bieg, bez linii dopisanych przez samą kontrolę."""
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
        # awaria idzie na adres /fail razem z logiem, sukces to zwykłe zgłoszenie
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