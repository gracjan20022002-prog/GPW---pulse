"""
====================================================================================================
📤 GPW Pulse · Consumer: messages from Kafka to S3
The second step of the pipeline. Moves new prices to the live/ layer as JSON files.
====================================================================================================
The script does the following, in this order:
- Reading: reads the topic until nothing new arrives for 5 seconds.
- Saving: creates one file per company in S3.
- Committing: moves the offset only after the files are saved. If the script fails halfway, the messages
  are read again instead of being lost. Duplicates are removed by silver.py.

Environment variables:
- KAFKA_BOOTSTRAP: broker address, required.

How it runs: cron on EC2, right after the producer.
====================================================================================================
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
# the offset moves forward only now, after saving to S3
consumer.commit()
print(f"Odebrano {sum(len(w) for w in odebrane.values())} wiadomości")
consumer.close()
