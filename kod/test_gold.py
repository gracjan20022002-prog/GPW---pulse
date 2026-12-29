"""
====================================================================================================
🧪 GPW Pulse · Tests: calculations of the Gold layer
Seven days and two companies, with prices that make the result easy to calculate by hand.
====================================================================================================
The tests cover:
- Daily changes and the change over the whole period.
- Full months: without the first, the last and too short ones.
- Ranking: the most volatile month of each company.
- Columns: names and order, because the Athena tables read them by position.
====================================================================================================
"""
import pandas as pd
import pytest
from config import ticker
from gold import dodaj_zmiany, licz_caly_okres, licz_miesiace, wybierz_pelne, zbuduj_ranking
DNI = ["2026-01-29", "2026-01-30", "2026-02-02", "2026-02-03", "2026-03-02", "2026-03-03", "2026-04-01"]
@pytest.fixture
def dane():
    tabela = pd.DataFrame({
        "data": pd.to_datetime(DNI * 2),
        "cena": [100.0, 110.0, 99.0, 198.0, 198.0, 99.0, 150.0,
                 10.0, 10.0, 10.0, 10.0, 20.0, 10.0, 20.0],
        "spolka": [ticker[0]] * 7 + [ticker[1]] * 7
    })
    return dodaj_zmiany(tabela)
def test_zmiana_procentowa(dane):
    assert dane["zmiana_proc"].round(2).tolist()[1:4] == [10.0, -10.0, 100.0]
def test_pierwszy_dzien_bez_zmiany(dane):
    puste = dane[dane["zmiana_proc"].isna()]
    assert puste["spolka"].tolist() == [ticker[0], ticker[1]]
def test_kolumny_danych_dziennych(dane):
    assert list(dane.columns) == ["data", "cena", "spolka", "zmiana_proc", "miesiac"]
def test_caly_okres(dane):
    wynik = licz_caly_okres(dane)
    assert wynik["spolka"].tolist() == [ticker[0], ticker[1]]
    assert wynik["calk_roznica"].round(2).tolist() == [50.0, 100.0]
def test_bez_pierwszego_i_ostatniego_miesiaca(dane):
    pelne = wybierz_pelne(licz_miesiace(dane), 1)
    assert pelne["miesiac"].astype(str).tolist() == ["2026-02", "2026-03"] * 2
def test_za_krotkie_miesiace(dane):
    pelne = wybierz_pelne(licz_miesiace(dane), 3)
    assert len(pelne) == 0
def test_ranking_najbardziej_zmienny_miesiac(dane):
    pelne = wybierz_pelne(licz_miesiace(dane), 2)
    ranking = zbuduj_ranking(pelne, licz_caly_okres(dane))
    assert ranking["spolka"].tolist() == [ticker[0], ticker[1]]
    assert ranking["miesiac"].astype(str).tolist() == ["2026-02", "2026-03"]
def test_kolumny_rankingu(dane):
    pelne = wybierz_pelne(licz_miesiace(dane), 2)
    ranking = zbuduj_ranking(pelne, licz_caly_okres(dane))
    assert list(ranking.columns) == ["spolka", "miesiac", "odchylenie_standardowe", "dni", "pierwsza_cena", "ostatnia_cena", "zmiana_caly_okres"]
