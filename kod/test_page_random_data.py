"""
====================================================================================================
🧪 GPW Pulse · Tests: demo website data
They check that made-up data can be repeated and has the same shape as the real data.
====================================================================================================
The tests cover:
- Session days: no weekends and no holidays.
- Prices: the same seed gives the same prices, and a longer period does not change the beginning.
- Format: the data passes the same checks as the real data and has no real companies in it.
- Events: a weekend moves to Monday, and the status depends on the date.
====================================================================================================
"""
import pytest
from datetime import date
from data_stream import sprawdz_pliki, zbuduj_dane, zapisz_js
from page_random_data import dni_sesji, wymysl_ceny, policz_gold, dzien_roboczy, wymysl_wydarzenia, SPOLKI, START, SWIETA
OSTATNIE = {"ALFA": 33.34, "BETA": 112.95, "GAMMA": 22.55}
@pytest.fixture
def dni():
    return dni_sesji("2026-11-02", "2026-12-18", SWIETA)
def test_dni_bez_weekendow_i_swiat():
    assert dni_sesji("2026-11-09", "2026-11-15", SWIETA) == ["2026-11-09", "2026-11-10", "2026-11-12", "2026-11-13"]
def test_to_samo_ziarno(dni):
    assert wymysl_ceny(dni, START, 7).equals(wymysl_ceny(dni, START, 7))
    assert not wymysl_ceny(dni, START, 7).equals(wymysl_ceny(dni, START, 8))
def test_poczatek(dni):
    krotkie = wymysl_ceny(dni[:10], START, 7)
    dlugie = wymysl_ceny(dni, START, 7)
    assert krotkie["cena"].tolist() == dlugie[dlugie["data"] < dni[10]]["cena"].tolist()
def test_pierwsza_cena(dni):
    ceny = wymysl_ceny(dni, START, 7)
    assert ceny.groupby("spolka")["cena"].first().to_dict() == START
def test_znane_ceny(dni):
    ceny = wymysl_ceny(dni, START, 7)
    assert ceny.groupby("spolka")["cena"].last().to_dict() == OSTATNIE
def test_plik_check(dni, tmp_path):
    gold, ranking = policz_gold(wymysl_ceny(dni, START, 7))
    assert sprawdz_pliki(gold, ranking, list(START), "2026-12-18", 0) == []
    zapisz_js(zbuduj_dane(gold, ranking, list(START)), tmp_path / "dane.js")
    assert (tmp_path / "dane.js").exists()
def test_brak_prawdz_spolek():
    assert set(SPOLKI) == set(START)
    assert not set(SPOLKI) & {"CBF", "SNT", "XTB", "CBF.WA", "SNT.WA", "XTB.WA"} 
def test_weekend_przes_na_pon():
    assert dzien_roboczy(date(2026, 3, 14)) == date(2026, 3, 16)
    assert dzien_roboczy(date(2026, 3, 16)) == date(2026, 3, 16)
def test_status_wydarzen():
    wyd = [w for w in wymysl_wydarzenia(SPOLKI, "2026-01-01", "2026-05-11", []) if w["t"] == "ALFA"]
    assert [(w["d"], w["st"]) for w in wyd][:3] == [("2026-03-10", "minione"), ("2026-05-11", "minione"), ("2026-06-10", "zapowiedziane")]