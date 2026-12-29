"""
====================================================================================================
🧪 GPW Pulse · Tests: checking prices in the Silver layer
A small table with three companies and two sessions, broken one thing at a time.
====================================================================================================
The tests cover:
- Checks: different prices for the same day, an empty price, a missing company.
- No false alarm: a duplicate with the same price and a difference below 0.01 PLN.
- Result: one row per company and day.
====================================================================================================
"""
import pandas as pd
import pytest
from config import ticker
from silver import sprawdz_notowania, jeden_wiersz_na_dzien
@pytest.fixture
def notowania():
    return pd.DataFrame({
        "data": ["2026-10-22 17:00:00"] * 3 + ["2026-10-23 17:00:00"] * 3,
        "cena": [100.0, 200.0, 300.0, 101.0, 202.0, 303.0],
        "spolka": ticker * 2,
        "dzien": ["2026-10-22"] * 3 + ["2026-10-23"] * 3
    })
def test_komplet(notowania):
    assert sprawdz_notowania(notowania, ticker) == []
def test_rozne_ceny(notowania):
    notowania["dzien"] = ["2026-10-22", "2026-10-22", "2026-10-22", "2026-10-23", "2026-10-22", "2026-10-23"]
    wynik = sprawdz_notowania(notowania, ticker)
    assert wynik == [f"{ticker[1]} 2026-10-22: różne ceny [200.0, 202.0]"]
def test_powtorka_z_ta_sama_cena(notowania):
    notowania["dzien"] = ["2026-10-22", "2026-10-22", "2026-10-22", "2026-10-23", "2026-10-22", "2026-10-23"]
    notowania["cena"] = [100.0, 200.0, 300.0, 101.0, 200.0, 303.0]
    assert sprawdz_notowania(notowania, ticker) == []
def test_roznica_mniejsza_od_grosza(notowania):
    notowania["dzien"] = ["2026-10-22", "2026-10-22", "2026-10-22", "2026-10-23", "2026-10-22", "2026-10-23"]
    notowania["cena"] = [100.0, 200.0, 300.0, 101.0, 200.00001, 303.0]
    assert sprawdz_notowania(notowania, ticker) == []
def test_pusta_cena(notowania):
    notowania["cena"] = [100.0, None, 300.0, 101.0, 202.0, 303.0]
    assert sprawdz_notowania(notowania, ticker) == [f"{ticker[1]} 2026-10-22: pusta cena"]
def test_brak_spolki(notowania):
    bez_jednej = notowania[notowania["spolka"] != ticker[0]]
    wynik = sprawdz_notowania(bez_jednej, ticker)
    assert len(wynik) == 1
    assert "Spółki" in wynik[0]
def test_jeden_wiersz_na_dzien(notowania):
    notowania["dzien"] = ["2026-10-22", "2026-10-22", "2026-10-22", "2026-10-23", "2026-10-22", "2026-10-23"]
    wynik = jeden_wiersz_na_dzien(notowania)
    assert len(wynik) == 5
    assert list(wynik.columns) == ["data", "cena", "spolka"]
