"""Konsument: przenosi wiadomości z Kafki do S3, do warstwy live/.

Czyta temat, dopóki przez 5 sekund nie przyjdzie nic nowego, i zapisuje jeden plik JSON na spółkę.
Offset zatwierdza dopiero po zapisie. Awaria w połowie drogi oznacza więc ponowne odczytanie
wiadomości, a nie ich utratę. Powtórki usuwa silver.py.

Uruchamia go cron na EC2, zaraz po producencie. Wymaga zmiennej KAFKA_BOOTSTRAP.
"""
from kafka import KafkaConsumer
from json import loads, dumps
from datetime import datetime
import boto3
from config import BUCKET
import os
import sys
BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP")
if not BOOTSTRAP:
    sys.exit("Brak zmiennej KAFKA_BOOTSTRAP (adres brokera Kafki).")
consumer = KafkaConsumer(
    bootstrap_servers=[BOOTSTRAP],
    group_id='gpw_consumer',
    auto_offset_reset='earliest',
    enable_auto_commit=False,
    value_deserializer=lambda x: loads(x.decode('utf-8')),
    consumer_timeout_ms=5000
)
consumer.subscribe(["gpw_tracker"])
odebrane = {}
for wiadomosc in consumer:
    dane = wiadomosc.value
    tick = dane["spółka"]
    if tick not in odebrane:
        odebrane[tick] = []
    odebrane[tick].append(dane)
if odebrane:
    s3 = boto3.client("s3")
    for tick, wiadomosci in odebrane.items():
        zawartosc = "\n".join(dumps(w) for w in wiadomosci)
        nowy_plik = datetime.now().strftime(f"%Y-%m-%dT%H-%M-%S-{tick}") + ".json"
        s3.put_object(Bucket=BUCKET, Key=f"live/spolka={tick}/{nowy_plik}", Body=zawartosc.encode("utf-8"))
# dopiero teraz, po zapisie do S3, offset idzie do przodu
consumer.commit()
print(f"Odebrano {sum(len(w) for w in odebrane.values())} wiadomości")
consumer.close()
