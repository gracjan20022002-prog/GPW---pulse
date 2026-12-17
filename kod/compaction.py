"""Kompakcja: przepisuje zakończone miesiące z live/ (JSON) do bronze/ (Parquet).

Uruchamiana ręcznie i tylko lokalnie, bo zapis Parquetu wymaga biblioteki pyarrow, której na EC2
nie ma. Serwer czyta Parquet przez Athenę i tej biblioteki nie potrzebuje.

Kolejność jest celowa: najpierw kopia obecnego bronze, potem zapytanie do Atheny i porównanie
liczby wierszy, a na końcu zapis i kasowanie plików z live/. Athena potrafi bez błędu zwrócić część
danych, dlatego spadek liczby wierszy przerywa skrypt, zanim cokolwiek zostanie nadpisane. Tak samo
działa kontrola z silver.py: dwie różne ceny tego samego dnia, pusta cena albo brak spółki.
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
        # brak pliku oznacza nową spółkę, każdy inny błąd zatrzymuje skrypt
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
# kasujemy tylko te pliki z live/, których wszystkie dni są już w bronze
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
