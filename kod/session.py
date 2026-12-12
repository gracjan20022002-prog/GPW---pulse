"""Reguły sesji: od kiedy cena jest ostateczna i które dni wolno wysłać do Kafki."""
from datetime import datetime, time
from zoneinfo import ZoneInfo
STREFA = ZoneInfo("Europe/Warsaw")
PROG = time(17, 55)
def dzien_do_pominiecia(teraz: datetime):
    """Zwraca dzisiejszą datę, jeśli sesja może jeszcze trwać, a po godzinie PROG zwraca None.

    Liczy w czasie polskim, więc działa tak samo na serwerze w UTC, latem i zimą.
    """
    polska = teraz.astimezone(STREFA)
    if polska.time() < PROG:
        return polska.date()
    return None

def podziel_daty(nowe_daty, dzis, nadrob):
    """Dzieli nowe dni na wysyłane (tylko dzisiejszy) i wstrzymane. Przy nadrob=True wysyła wszystkie."""
    if nadrob:
        return sorted(nowe_daty), []
    do_wyslania = [d for d in nowe_daty if d == dzis]
    wstrzymane = sorted([d for d in nowe_daty if d != dzis])
    return do_wyslania, wstrzymane

