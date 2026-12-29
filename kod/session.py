"""
====================================================================================================
🕔 GPW Pulse · Session Rules: which prices are ready to send
Two functions used by the producer. They do not download or save anything.
====================================================================================================
Rules:
- Open session: before the time set in PROG, today's price is not a closing price yet, so it is skipped.
- Splitting days: only today's session goes to Kafka. Earlier missing days are held back.
- Time zone: the time is always checked in Polish time, also on a server that runs in UTC.
====================================================================================================
"""
from datetime import datetime, time
from zoneinfo import ZoneInfo
STREFA = ZoneInfo("Europe/Warsaw")
PROG = time(17, 55)
def dzien_do_pominiecia(teraz: datetime):
    """Returns today's date if the session may still be open, and None after the time set in PROG.

    It uses Polish time, so it works the same on a server in UTC, in summer and in winter.
    """
    polska = teraz.astimezone(STREFA)
    if polska.time() < PROG:
        return polska.date()
    return None

def podziel_daty(nowe_daty, dzis, nadrob):
    """Splits new days into those to send (only today) and those held back. With nadrob=True it sends all of them."""
    if nadrob:
        return sorted(nowe_daty), []
    do_wyslania = [d for d in nowe_daty if d == dzis]
    wstrzymane = sorted([d for d in nowe_daty if d != dzis])
    return do_wyslania, wstrzymane

