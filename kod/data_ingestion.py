"""
====================================================================================================
📥 GPW Pulse · Producer: prices from Yahoo Finance to Kafka
The first step of the pipeline. Sends today's closing price to Kafka, one message per company.
====================================================================================================
For each company the script does the following, in this order:
- Reading memory: the file companies/<company>.txt lists the days that were already sent.
- Downloading prices: asks Yahoo Finance for three years of data and skips a session that is still open.
- Splitting days: sends only today's session. Earlier missing days are held back and written to the log,
  because Yahoo can return wrong prices for past days. The control script reports them as a failure.
- Sending: waits for the broker to confirm every message.
- Saving memory: only after all messages are confirmed. Otherwise the file stays unchanged and the day
  still counts as not sent.

Environment variables:
- KAFKA_BOOTSTRAP: broker address, required.
- NADROB=1: also sends the missing days. Only by hand, after checking the prices in the GPW archive.
- PRODUCENT_DATA: pretends that today is a different date. Only for tests.

How it runs: cron on EC2. The consumer starts right after it.
====================================================================================================
"""
import requests
from datetime import datetime
import logging
import os
import sys
from config import ticker
from session import dzien_do_pominiecia, STREFA, PROG, podziel_daty
from kafka import KafkaProducer
from json import dumps
from kafka.errors import KafkaError
print(f"=== Data pomiaru Producenta: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===", flush=True)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
logging.basicConfig(
    level = logging.ERROR,
    format = "%(asctime)s - %(levelname)s - %(message)s"
)
BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP")
if not BOOTSTRAP:
    sys.exit("Brak zmiennej KAFKA_BOOTSTRAP (adres brokera Kafki).")
try:
    producer = KafkaProducer(
        bootstrap_servers=[BOOTSTRAP],
        value_serializer=lambda x: dumps(x).encode('utf-8')
)
except KafkaError:
    logging.error(f"Wystąpił błąd łączenia z brokerem: {BOOTSTRAP}.")
    producer = None

wynik = []
pomin = dzien_do_pominiecia(datetime.now(STREFA))
dzis = os.environ.get("PRODUCENT_DATA", str(datetime.now(STREFA).date()))
nadrob = os.environ.get("NADROB") == "1"
for tick in ticker:
    dane = {}
    pominiete = False         
    wynik.append(f"{tick}: Brak odczytu")               
    try:                              
        with open(os.path.join(BASE_DIR, "companies", f"{tick}.txt"), "r", encoding="utf-8") as plik:
            for linia in plik:
                linia = linia.strip()
                if linia:
                    data_str, cena_str = linia.split(", ")
                    data_str = data_str.split(" ")[0]
                    try:
                        dane[data_str] = float(cena_str)
                    except ValueError:
                        pass
    except FileNotFoundError:
        pass
    stare_daty = set(dane.keys())
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{tick}"
        params = {"range": "3y", "interval": "1d"}
        headers = {"User-Agent": "Chrome/5.0"}
        response = requests.get(url, params = params, headers = headers, timeout = (10, 30))
        if response.status_code == 200:
            head = response.json()["chart"]["result"][0]
            timestamp = head["timestamp"]
            close = head["indicators"]["quote"][0]["close"]
            con = list(zip(timestamp, close))   
            for t, c in con:
                if t and c is not None:
                    data = datetime.fromtimestamp(t).date()
                    # the session is still open, so this is not a closing price
                    if data == pomin:
                        pominiete = True
                        continue
                    dane[str(data)] = c
            nowe_daty = set(dane.keys()) - stare_daty
            do_wyslania, wstrzymane = podziel_daty(nowe_daty, dzis, nadrob)
            posortowane = [d for d in sorted(dane.keys()) if d not in wstrzymane]
            wyslane = 0
            flaga = True
            if producer is None:
                flaga = False
            else:
                for data in do_wyslania:
                    try:
                        # get() waits for the broker to confirm, send() alone returns immediately
                        producer.send('gpw_tracker', value={"spółka":f"{tick}", "data": f"{data} 17:00:00", "cena": dane[data]}).get(timeout=10)
                        wyslane += 1
                    except KafkaError:
                        logging.error(f"{data} Wystąpił błąd w dostarczeniu danych o spółce {tick} ")
                        flaga = False
            # save the memory only after all messages are confirmed
            if flaga:
                with open(os.path.join(BASE_DIR, "companies", f"{tick}.txt"), "w", encoding = "utf-8") as plik:
                    for data in posortowane:
                        plik.write(f"{data} 17:00:00, {dane[data]}\n")
            stan = "zapisane" if flaga else "nietknięte"
            wynik[-1] = f"{tick}: nowych dni: {len(nowe_daty)}, wysłane: {wyslane}, stan: {stan}"
            if pominiete:
                wynik[-1] += f", dziś pominięte (przed {PROG.strftime('%H:%M')})"
            if wstrzymane:
                ostatnie = ", ".join([f"{d} {round(dane[d], 2)}" for d in wstrzymane[-5:]])
                wynik[-1] += f", wstrzymane: {len(wstrzymane)} (ostatnie: {ostatnie})"
        else:
            logging.error(f"Wystąpił błąd przy pobieraniu danych spółki {tick}. Status błędu: {response.status_code}")
    except (requests.exceptions.RequestException, TypeError, KeyError):
        logging.error(f"Wystąpił błąd przy pobieraniu danych spółki {tick}")
if producer is not None:
    producer.flush()
for wiersz in wynik:
    print(wiersz)