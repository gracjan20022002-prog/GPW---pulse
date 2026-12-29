"""
====================================================================================================
🥉 GPW Pulse · Compaction: finished months to the Bronze layer
Moves prices from many small JSON files (live) to one Parquet file per company (bronze).
====================================================================================================
The order is important:
- Backup: downloads the current bronze files before anything changes.
- Reading: asks Athena for all days before the current month.
- Checking: stops when one day has two different prices, a price is empty or a company is missing.
- Comparing: stops when there are fewer rows than before, because Athena can return only part of the data
  without any error.
- Saving: only now it overwrites bronze in S3.
- Cleaning up: deletes from live/ only the files whose days are all in bronze already.

How it runs: by hand, once a month and only locally. Saving Parquet needs the pyarrow library, which is
not installed on EC2.
====================================================================================================
"""
from datetime import date
import os
import sys
import pandas as pd
from pyathena import connect
from config import ticker, WYNIKI_ATHENY, REGION, BAZA, BUCKET
from silver import sprawdz_notowania, jeden_wiersz_na_dzien
import boto3
from botocore.exceptions import ClientError
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
granica = date.today()
granica = granica.replace(day=1)
con = connect(
    s3_staging_dir=WYNIKI_ATHENY,
    region_name=REGION,
    schema_name=BAZA
)
os.makedirs(os.path.join(BASE_DIR, "bronze"), exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "bronze/poprzedni"), exist_ok=True)
s3 = boto3.client("s3")
poprzedni = {}
for t in ticker:
    kopia = os.path.join(BASE_DIR, "bronze", "poprzedni", f"{t}.parquet")
    try:
        s3.download_file(BUCKET, f"bronze/spolka={t}/{t}.parquet", kopia)
        poprzedni[t] = len(pd.read_parquet(kopia))
    except ClientError as e:
        kod = e.response["Error"]["Code"]
        # a missing file means a new company, any other error stops the script
        if kod == "404":
            poprzedni[t] = 0
        else:
            raise
df = pd.read_sql(f"SELECT data, cena, spolka FROM bronze WHERE data < '{granica}' UNION SELECT data, cena, spolka FROM live WHERE data < '{granica}'", con)
df["dzien"] = df["data"].str[:10]
problemy = sprawdz_notowania(df, ticker)
if problemy:
    sys.exit("Kompakcja: problem - " + "; ".join(problemy))
dane = jeden_wiersz_na_dzien(df)
nowe = dane.groupby("spolka").size()
for spolka in ticker:
    stara_ilosc = poprzedni.get(spolka, 0)
    nowa_ilosc = nowe.get(spolka, 0)
    assert nowa_ilosc >= stara_ilosc, f"{spolka}: stara ilosc: {stara_ilosc}, nowa_ilosc: {nowa_ilosc} - przerywam dzialanie przed zapisem"
    print(f"{spolka}: stara ilosc: {stara_ilosc}, nowa_ilosc: {nowa_ilosc}")
for t in ticker:
    wybrana = dane[dane["spolka"] == t]
    wybrana = wybrana.drop(columns=["spolka"]) 
    sciezka = os.path.join(BASE_DIR, "bronze", f"{t}.parquet")
    wybrana.to_parquet(sciezka, index=False)
    s3.upload_file(sciezka, BUCKET, f"bronze/spolka={t}/{t}.parquet")
# delete only the files from live/ whose days are all in bronze already
sprawdzenie = pd.read_sql(f"""SELECT "$path" AS plik, MAX(data) AS ostatni
FROM live
GROUP BY "$path"
HAVING MAX(data) < '{granica}'""", con)
licznik = 0
for adres in sprawdzenie["plik"]:
    nazwa = adres.split("/", 3)[3]
    s3.delete_object(Bucket=BUCKET, Key=nazwa)
    licznik += 1
print(f"Usunięto {licznik} plików")
