# GPW Pulse — opis techniczny

*To dawny README projektu ze stanem na 27.10.2026, przeniesiony tu 06.11.2026 bez zmian w treści
(poprawione są tylko linki i usunięte dwa wykresy). Krótki opis projektu jest teraz w
[README](../../README.md). Tutaj zostają szczegóły: godziny biegów, `crontab`, testy, sprawdzenia
i pełna lista ograniczeń.*

Codzienny potok danych dla trzech spółek z Giełdy Papierów Wartościowych w Warszawie
(Cyber_Folks `CBF`, XTB `XTB`, Synektik `SNT`). Co wieczór o 18:00 czasu polskiego serwer
w AWS pobiera kursy zamknięcia z Yahoo Finance, przepuszcza je przez Kafkę do S3, a Athena
i pandas liczą z nich zmiany cen i ranking spółek. O 18:30 projekt sprawdza sam siebie
i przy awarii wysyła e-mail.

Projekt do nauki data engineeringu. Stan opisany niżej dotyczy **27.10.2026** (dane do sesji
27.10). Pełna lista wad i kolejność napraw:
[`notatki/plany/Przeglad-2026-10-23-calosc.md`](Przeglad-2026-10-23-calosc.md).
Podsumowanie pierwszego etapu (21.07–27.10: co powstało, liczby, oś czasu, wnioski, co otwarte):
[`notatki/plany/Etap-1-dokumentacja.md`](Etap-1-dokumentacja.md).

---

## Wynik

Całkowita zmiana ceny od 14.08.2023 do 27.10.2026: **SNT +372,6%**, **XTB +267,7%**,
**CBF +156,6%**. Wykresy rysuje się ręcznie na laptopie (`kod/wykresy.py`, `kod/ranking.py`)
z tabel w Athenie; od 06.11.2026 obrazki nie są w repozytorium.

**Strona** (`strona/index.html`, pierwszy etap — na laptopie, nie w internecie — zamknięty 27.10): notowania, wykresy
z pełną historią, ranking, kalendarz wydarzeń, słownik pojęć i opis drogi danych. Dane bierze
z pliku `strona/dane.js`, który robi skrypt `kod/data_stream.py` z plików Golda w S3.

---

## Jak płyną dane

```mermaid
flowchart LR
    Y[Yahoo Finance] -->|18:00 data_ingestion.py| K[(Kafka na EC2<br/>topic gpw_tracker)]
    K -->|kafka_consumer.py| L[S3 live/<br/>JSON]
    B[S3 bronze/<br/>Parquet] --> A[Athena<br/>bronze UNION live]
    L --> A
    A -->|18:10 silver.py| S[silver/clean_data.csv]
    S -->|gold.py| G[gold/*.csv<br/>+ kopia w S3 gold/]
    G --> T[Athena<br/>gold_dane_dzienne<br/>gold_ranking_spolek]
    T -->|18:30 control.py| H[stróż healthchecks.io<br/>e-mail przy awarii]
    T --> W[wykresy.py, ranking.py<br/>laptop]
    G -.->|po 18:15 data_stream.py<br/>laptop, ręcznie| D[strona/dane.js] --> P[strona/index.html]
    L -.->|raz w miesiącu<br/>compaction.py z laptopa| B
```

| Kiedy (czas polski) | Gdzie | Co | Wynik |
|---|---|---|---|
| 18:00 | EC2, `cron` | `data_ingestion.py` wysyła nowe świece do Kafki, zaraz po nim `kafka_consumer.py` zapisuje je do S3 | pliki JSON w `live/spolka=…/` |
| 18:10 | EC2, `cron` | `silver.py`, a gdy się uda — `gold.py` | `silver/clean_data.csv`, `gold/dane_dzienne.csv`, `gold/ranking.csv`; oba pliki Golda także w S3 |
| 18:30 | EC2, `cron` | `control.py` sprawdza log i dane | `Kontrola: OK` albo `Kontrola: AWARIA - …`, zgłoszenie do stróża |
| po 18:15 | laptop, ręcznie | `data_stream.py` pobiera oba pliki Golda z S3, sprawdza je i zapisuje dane dla strony | `strona/dane.js` albo komunikat `Strona: problem - …` i stary plik bez zmian |
| raz w miesiącu | laptop, ręcznie | `compaction.py` przepisuje zakończone miesiące z `live/` do `bronze/` | Parquet w `bronze/`, skasowane pliki w `live/` |
| na żądanie | laptop | `wykresy.py`, `ranking.py` | dwa obrazki w `wykresy/` |

Dlaczego 18:00: sesja na GPW kończy się ok. 17:00, a Yahoo ma świecę zamknięcia dopiero
później (11.09 o 17:45 jeszcze jej nie było, o 18:00 była). `crontab` ma
`CRON_TZ=Europe/Warsaw`, więc bieg zostaje o 18:00 polskiego także po zmianie czasu. Log na
serwerze pisze godziny w UTC: latem bieg o 18:00 ma w logu `16:00`, od 25.10 `17:00`.

**Dzień biegu, godzina po godzinie** (czas polski):

| Godzina | Co się dzieje |
|---|---|
| 9:00–17:00 | sesja na GPW; u Yahoo dzisiejsza świeca ma cenę z trwającej sesji |
| przed 17:55 | ręcznie uruchomiony Producent pomija dzisiejszą świecę (dopisek `dziś pominięte (przed 17:55)`) |
| ok. 17:45–18:00 | Yahoo wystawia świecę z kursem zamknięcia — zapas najwyżej kwadrans |
| 18:00 | Producent i Konsument: nowe dni do Kafki i do S3 `live/` |
| 18:10 | Silver i Gold: Athena, odsiew powtórek, zmiany i ranking, wynik do S3 `gold/` |
| 18:30 | kontrola: log i daty w Athenie, zgłoszenie do stróża |
| ok. 18:45 | e-mail `DOWN`, jeśli kontrola zgłosiła awarię |
| 19:00 (e-mail ok. 19:15) | alarm stróża, jeśli o 18:30 nie przyszło żadne zgłoszenie (EC2 leży, `cron` nie ruszył) |
| po 18:48 | archiwum notowań GPW z danego dnia, punkt odniesienia dla cen |

Między 17:55 a 18:35 nic nie uruchamia się ręcznie. W weekend biegi idą tak samo: `nowych dni: 0`,
`Odebrano 0`, kontrola `OK`.

**Gdzie leżą dane** (bucket `gpw-tracker-bucket`, region `eu-north-1`, baza Atheny
`gpw-tracker_db`):

| Miejsce | Co | Tabela w Athenie |
|---|---|---|
| `bronze/` | historia do końca poprzedniego miesiąca, Parquet, po pliku na spółkę | `bronze` |
| `live/` | bieżący miesiąc, plik JSON na spółkę z każdego biegu | `live` |
| `gold/dane_dzienne/` | wszystkie dni ze zmianą procentową | `gold_dane_dzienne` |
| `gold/ranking/` | jeden wiersz na spółkę: najbardziej zmienny pełny miesiąc i zmiana za cały okres | `gold_ranking_spolek` |

**Narzędzia:** Python 3.14, pandas, `kafka-python`, `boto3`, `pyathena`, `matplotlib`,
`pytest`; Apache Kafka 4.3 (tryb KRaft, usługa `systemd`) na AWS EC2 `t3.micro` (Amazon Linux
2023); S3, Glue, Athena; `cron`; healthchecks.io jako zewnętrzny stróż.

---

## Jak projekt pilnuje sam siebie

- **Producent nie gubi dni.** Pamięć „co już wysłałem” (`companies/*.txt`) zapisuje dopiero
  wtedy, gdy broker potwierdzi każdą wiadomość. Gdy broker nie odpowiada, pamięć zostaje
  nietknięta i dzień nie przepada. Od 20.10 nie wraca jednak sam: następnego wieczoru jest
  zaległy, więc Producent go wstrzymuje, a kontrola zgłasza awarię, aż ktoś go nadrobi (niżej,
  w „Stan — uczciwie”).
- **Producent nie bierze ceny z trwającej sesji.** Przed 17:55 czasu polskiego
  (`kod/session.py`, strefa `Europe/Warsaw`, więc także zimą) pomija dzisiejszą świecę i dopisuje
  to w logu. Dzień pójdzie przy biegu o 18:00. Sprawdzone na EC2 08.10: o 16:32 ręczny bieg
  `dziś pominięte`, o 18:00 bieg `cron` `nowych dni: 1`.
- **Konsument przesuwa zakładkę dopiero po zapisie do S3.** Zakładka to numer ostatniej
  przeczytanej wiadomości. Gdy grupa ją straci, czyta od najstarszej zachowanej wiadomości,
  a powtórki odsiewa Silver.
- **Silver odsiewa powtórzone dni** po dniu i spółce, bo ten sam dzień może przyjść z dwóch
  miejsc.
- **Kompakcja ma strażnika.** Przed nadpisaniem `bronze` pobiera jego kopię i przerywa, gdy
  którejkolwiek spółce ubyło wierszy. Athena potrafi bez błędu oddać pół tabeli (04.09: 405
  wierszy zamiast 2283). Od 09.10 kopia pobiera się przed zapytaniem do Atheny, a „zero
  wierszy” (nowa spółka) liczy się tylko wtedy, gdy S3 odpowie `404` (nie ma pliku). Każda inna
  odmowa S3, np. `403`, zatrzymuje skrypt, zanim cokolwiek zapisze albo skasuje.
- **Kontrola o 18:30** (`kod/control.py`) szuka **dowodu sukcesu**, a nie słów „błąd”:
  - w dzisiejszym bloku logu każda spółka ma `stan: zapisane`, Konsument wypisał `Odebrano`,
    Gold dwa razy `S3: wysłano`, nie ma `Traceback`;
  - w Athenie (`kod/path.py`): jest dzisiejsza świeca w dzień od poniedziałku do piątku, nie
    ma dnia z przyszłości, wszystkie spółki mają tyle samo dni, żadnej nie brakuje.

  Wynik idzie do stróża (healthchecks.io): `OK` albo awaria z treścią. Brak zgłoszenia do
  19:00 (EC2 leży, `cron` nie ruszył) też kończy się alarmem. E-mail przychodzi ok. 15 minut
  po **zmianie stanu** — tylko wtedy: dwie awarie z rzędu dają jeden mail (sprawdzone 23.10).
- **Liczby przed biegiem.** Każdą zmianę sprawdza się porównaniem liczb zapisanych przed
  uruchomieniem (numer linii w logu, liczba wierszy, zakładka, rozmiar pliku) z wynikiem.
- **Skrypt danych strony sprawdza pliki przed zapisem** (`kod/data_stream.py`): komplet spółek
  w obu plikach, brak pustej ceny i powtórzonego dnia, każda spółka ma każdy dzień, żadnej sesji
  z przyszłości, nie mniej sesji niż w poprzednim `dane.js` (ochrona przed „pół tabeli”) i ostatnia
  cena zgodna z rankingiem (oba pliki z tego samego biegu Golda). Przy problemie kończy się
  komunikatem i kodem 1, a stary `dane.js` zostaje — lepiej stara strona niż zła.
- **Testy:** `pytest kod/ -v`, 53 testy (od 27.10). 13 sprawdza `control.py` na prawdziwym
  bloku logu z 18.09 (`kod/dane_testowe/`), w tym alarm przy wstrzymanych dniach, 7 sprawdza daty
  z `path.py` na zmyślonych danych, 18 sprawdza `session.py`: granicę 17:55 (w tym godziny zimowe
  i letnie) i podział nowych dni na wysłane i wstrzymane, 15 sprawdza `data_stream.py`: każde
  sprawdzenie plików, budowę danych dla strony oraz zapis i odczyt `dane.js` (brak pliku, dokładna
  treść, zapis w obie strony, nadpisanie, zepsuty plik = głośny błąd). Testy zapisu piszą do
  folderu tymczasowego pytest (`tmp_path`), nie do `strona/`. Testy nie łączą się z AWS.
- **Ceny porównane z giełdą.** Punktem odniesienia jest archiwum notowań GPW, nie serwisy
  pośrednie. 130 cen z S3 porównanych do 27.10 — wszystkie zgodne co do grosza.

---

## Stan — uczciwie

W tym projekcie „zrobione” znaczy pięć rzeczy naraz: działa na prawdziwej drodze danych; ma
sprawdzenie z liczbą policzoną przed biegiem; awaria jest głośna; działa tam, gdzie ma
działać (EC2); opis mówi też, czego nie ma.

**Sprawdzone:**
- Od 12.09 `cron` zostawia w logu jeden blok dziennie, bez dziury (sprawdzone do 27.10). Zmiana
  czasu 25.10 przeszła bez śladu: bieg dalej o 18:00 polskiego, w logu `17:00` zamiast `16:00`.
- Kontrola o 18:30 chodzi z `cron` od 21.09, a sprawdzenie danych w Athenie od 26.09.
  Wymuszone awarie (19.09 i 26.09) dały u stróża `Failure` i e-mail. 06.10 ta sama próba na
  Pythonie 3.14 dała `Failure` z treścią co do bajtu taką, jak policzona przed wysłaniem.
  23.10 awaria z dopiskiem `wstrzymane`, wysłana dwa razy z rzędu: dwa zgłoszenia, jedna zmiana
  stanu, jeden e-mail; treść z polskimi literami doszła cała.
- Dane: 802 dni notowań na spółkę, od 14.08.2023 do 27.10.2026 (2406 wierszy), te same daty
  u wszystkich trzech. 130 cen z S3 porównanych z archiwum notowań GPW, wszystkie zgodne co do
  grosza: 70 z historii (w tym wszystkie podejrzane serie jednakowych cen, dni odzyskane 03.09
  i największy wzrost i spadek XTB, 31.01.2024 i 31.01.2025), 17, 18 i 21.09 oraz każdy dzień
  giełdowy od 05 do 27.10. Reszty historii nie porównywaliśmy.
- Strona na laptopie (26.10): `kod/data_stream.py` na prawdziwych plikach z S3 dał 800 sesji
  (do 23.10), drugi bieg odczytał poprzedni plik (`poprzednio 800`), a bieg po dzisiejszej sesji
  801 (`poprzednio 800`), z rozmiarem pliku równym temu w S3. Strona otwarta z dysku działa (zrzut
  statystyk z przeglądarki autora); ceny, ranking z Golda i liczba sesji sprawdzone na jej kopii
  w przeglądarce, a bez `dane.js` strona pokazuje „Brak danych”. Zatrzymanie przy
  złych danych sprawdzone na prawdziwym biegu 27.10: z podstawionym poprzednim `dane.js` (900
  udawanych sesji) skrypt pobrał dzisiejsze pliki z S3 i skończył się `Strona: problem - Mniej sesji
  niż poprzednio: 802 < 900`, kodem 1, a podstawiony plik został nienadpisany; po przywróceniu
  prawdziwego pliku `802 sesji, poprzednio 801`. Pierwszy etap strony zamknięty 27.10.
- Od 03.10 EC2 liczy na Pythonie 3.14. Pliki Silvera i Golda z nowego i starego Pythona są
  identyczne co do bajtu, a pierwszy bieg (sobota) zgadza się co do linii. Pierwszy dzień
  giełdowy na nowym Pythonie (05.10) też: Kafka i zapis do S3 działają jak wcześniej.
- Warunek „przed 17:55 pomiń dzisiejszą świecę” chodzi na EC2 od 07.10. 08.10 ręczny bieg
  o 16:32 pominął dzień, a bieg `cron` o 18:00 go wysłał.
- Nowy strażnik kompakcji (09.10): ścieżka błędu sprawdzona na prawdziwym skrypcie (zmyślone
  klucze → `403` → skrypt staje, S3 nietknięte), zwykła droga próbą generalną bez zmian w danych
  (`783 → 783`, `Usunięto 0 plików`, pliki co do bajtu te same). Pierwsza kompakcja z prawdziwym
  kasowaniem na nowym kodzie: początek listopada.

**Czego nie ma i znane ograniczenia:**
- **Yahoo podaje dobrą cenę tylko za dzień odpowiedzi.** Wcześniejsze dni potrafią mieć
  w odpowiedzi Yahoo zamknięcie sprzed tygodnia, a poprawka przychodzi po kilku dniach albo wcale
  (zaobserwowane od 08.10 dla całej GPW; 05–06.10 dalej złe 20.10). **Od 20.10 Producent się
  przed tym broni:** do Kafki wysyła tylko dzisiejszą świecę, a dni zaległe (np. po awarii)
  wstrzymuje. Nie idą ani do Kafki, ani do pamięci, tylko do dopisku w linii wyniku
  (`wstrzymane: N (ostatnie: data cena, …)`), a kontrola o 18:30 daje wtedy awarię i e-mail.
  Nadrobienie to ręczny bieg z `NADROB=1` po porównaniu cen z archiwum GPW. Wstrzymanie i alarm
  sprawdzone na serwerze 20.10 (ręczny bieg z udawanym „dziś”), wysyłka alarmu z dopiskiem 23.10;
  nadrabiania na serwerze jeszcze nikt nie uruchomił, było tylko na kopii z udawanym Yahoo.
- **Luka po wstrzymaniu trwa do ręcznego nadrobienia.** Dzień, który nie przyszedł o 18:00, od
  następnego wieczoru czeka na `NADROB=1`. Ten wysyła cenę Yahoo z chwili biegu (nie wypisuje jej),
  więc ma sens dopiero wtedy, gdy Yahoo podaje za ten dzień cenę zgodną z GPW — a złe ceny potrafią
  wisieć tygodniami (CBF i SNT za 05–06.10 do dziś). Stróż wysyła jeden e-mail na początku luki,
  dlatego w czasie luki log czyta się codziennie. Udawane „dziś” (`PRODUCENT_DATA`) służy tylko do
  testów: z datą wstrzymaną wysłałoby ten dzień z ceną Yahoo, z pominięciem nadrabiania.
- **Bez zapasowego adresu brokera (od 20.10).** Producent i Konsument bez zmiennej
  `KAFKA_BOOTSTRAP` kończą się komunikatem i kodem 1, zanim połączą się z brokerem. Wcześniej bieg
  z laptopa bez tej zmiennej łączył się z brokerem na serwerze i mógł wysłać dni drugi raz.
- Producent wysyła każdy dzień raz. Gdy Yahoo poprawi cenę dnia już wysłanego, S3 tej poprawki
  nie dostanie.
- Gdy Yahoo spóźni się ze świecą, kontrola o 18:30 zgłosi jej brak. Od 20.10 następnego wieczoru
  ten dzień jest zaległy, więc zostaje wstrzymany do ręcznego nadrobienia (punkt wyżej).
- Kontrola nie wykryje złej ceny przy dobrej dacie ani dnia, którego brakuje wszystkim
  spółkom naraz. W święto przypadające w dzień roboczy daje fałszywy alarm (sprawdza dni od
  poniedziałku do piątku, nie kalendarz GPW).
- Jedno źródło danych, nieoficjalne API Yahoo, bez planu B. Gdy się zmieni, potok stanie
  (głośno).
- Czwarta spółka wymaga ręcznych kroków. Athena nie zobaczy nowej partycji bez `MSCK REPAIR
  TABLE` i nie zgłosi przy tym błędu. Okno „3 lata wstecz” liczy się od dnia pierwszego
  pobrania, więc „zmiana za cały okres” porównałaby różne okresy.
- Kompakcja jest ręczna, z laptopa, raz w miesiącu. Strażnik nie odróżni skasowanego przez
  pomyłkę pliku `bronze` od nowej spółki (oba dają `404`), a kopia sprzed kompakcji ma jedno
  pokolenie — następny bieg ją nadpisuje.
- Wykresy rysuje się ręcznie na laptopie. Raport Power BI
  (`wykresy/PowerBi_do_dopracowania.pbix`) czyta stare lokalne pliki i pokazuje dane do
  20.09.2026.
- Drobne:
  - `consumer.close()` nie stoi w `finally`;
  - w logu zostają ostrzeżenia `pandas` (SQLAlchemy) i `kafka-python` (`value_deserializer`);
  - nagłówek pliku z rankingiem ma inne nazwy dwóch kolumn (`pierwsza_cena`, `ostatnia_cena`)
    niż tabela w Athenie (`pierwotna_cena`, `aktualna_cena`). Tabela dopasowuje kolumny po
    kolejności, więc dane są poprawne;
  - część Producenta poza `session.py` (scalanie pamięci z odpowiedzią Yahoo, wybór nowych dni)
    nie ma testów.
- **Strona działa tylko na laptopie.** Nie ma jej w internecie, a `dane.js` odświeża się tylko po
  ręcznym `python kod/data_stream.py` (po 18:15; między 18:05 a 18:15 Gold wysyła pliki). Publikacja
  i odświeżanie bez laptopa to drugi etap, z osobną notatką; warunki Yahoo dla publicznej strony
  są niesprawdzone. Plan: [`notatki/plany/Notatka-2026-10-23-dane-na-strone.md`](Notatka-2026-10-23-dane-na-strone.md).
- W zakładce Projekt liczby kafelków biorą się z `dane.js` (sesje, wiersze, pełne miesiące, rozmiar
  pliku w S3) albo są stałym faktem z kodu (Kontrola: 4 problemy). Wyniku kontroli i licznika Kafki
  strona nie zna; kafelek Kompakcja (783 sesji, 03.10) trzeba zmienić ręcznie po każdej kompakcji.
- Kalendarz wydarzeń na stronie jest wpisany ręcznie (z raportów ESPI), nie z danych.

---

## Skrypty w `kod/`

| Plik | Gdzie chodzi | Co robi |
|---|---|---|
| `config.py` | wszędzie | lista spółek, bucket, region, baza Atheny |
| `data_ingestion.py` | EC2, 18:00 | Producent: pobiera 3 lata notowań z Yahoo, przed 17:55 pomija dzisiejszą świecę, z dni, których jeszcze nie wysłał, wysyła do Kafki (z potwierdzeniem) tylko dzisiejszy, a zaległe wstrzymuje; zapisuje pamięć `companies/{spółka}.txt` bez wstrzymanych dni. Wypisuje linię startu i po linii na spółkę (`nowych dni`, `wysłane`, `stan`, ewentualnie `dziś pominięte`, `wstrzymane: N (ostatnie: …)`). `NADROB=1` (tylko ręcznie) wysyła też zaległe; `PRODUCENT_DATA` (tylko do testów) udaje inne „dziś” |
| `session.py` | EC2 (przez `data_ingestion.py`) | `dzien_do_pominiecia(teraz)`: przed 17:55 czasu polskiego zwraca dzisiejszą datę, później nic; `podziel_daty(nowe_daty, dzis, nadrob)`: dzieli nowe dni na wysyłane i wstrzymane |
| `kafka_consumer.py` | EC2, 18:00 | Konsument (grupa `gpw_consumer`): czyta do 5 s ciszy, zapisuje po pliku JSON na spółkę do `live/`, dopiero potem przesuwa zakładkę |
| `silver.py` | EC2, 18:10 | pyta Athenę o `bronze UNION live`, poprawia typy, odsiewa powtórzone dni, zapisuje `silver/clean_data.csv` |
| `gold.py` | EC2, 18:10 | zmiana procentowa dzień do dnia, zmiana za cały okres, najbardziej zmienny **pełny** miesiąc (bez pierwszego i ostatniego miesiąca historii i bez miesięcy poniżej 15 dni notowań); zapis na dysk, a przy `GOLD_DO_S3=1` także do S3 |
| `control.py` | EC2, 18:30 | kontrola: dzisiejszy blok logu + sprawdzenie dat w Athenie, wynik do stróża (`STROZ_URL`) |
| `path.py` | EC2 (przez `control.py`), laptop | `pobierz_dane()` i `sprawdz_daty()`: test „prawdziwej drogi”, czyli końca potoku w Athenie |
| `compaction.py` | laptop, raz w miesiącu | przepisuje zakończone miesiące do `bronze/` (Parquet), ze strażnikiem liczby wierszy (kopia poprzedniego `bronze` pobierana najpierw, tylko `404` = nowa spółka), kasuje pokryte pliki z `live/` |
| `wykresy.py` | laptop | ceny trzech spółek w czasie z `gold_dane_dzienne` → `wykresy/wykres3spolek.png` |
| `ranking.py` | laptop | słupki zmiany za cały okres z `gold_ranking_spolek` → `wykresy/ranking.png` |
| `data_stream.py` | laptop, ręcznie po 18:15 | dane dla strony: pobiera `gold/dane_dzienne/dane_dzienne.csv` i `gold/ranking/ranking.csv` z S3 do `strona/pobrane/`, sprawdza je (`sprawdz_pliki`), obraca w listy cen według dat (`zbuduj_dane`) i zapisuje `strona/dane.js` (`window.DANE = {…};`, z godziną wygenerowania i rozmiarem pliku z S3). Wypisuje `Strona: N sesji (od – do), poprzednio M, ostatnie: …` albo kończy się `Strona: problem - …` i kodem 1 |
| `test_control.py`, `test_path.py`, `test_session.py`, `test_data_stream.py` | laptop | 53 testy (`pytest kod/ -v`) |
| `dane_testowe/blok_2026-09-18.txt` | laptop | prawdziwy blok logu z 18.09, wzór do testów |
| `pipeline.bat` | — | dawny lokalny bieg Silver+Gold z Harmonogramu Windows; zadanie wyłączone od 21.09, plik zostaje |

---

## Jak uruchomić

**Laptop (Windows, PowerShell)** — testy, wykresy, kompakcja. Wykresy, `path.py`
i kompakcja potrzebują kluczy AWS z dostępem do Atheny i S3.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-lokalny.txt
pytest kod/ -v
python kod/wykresy.py
python kod/data_stream.py
Start-Process strona\index.html
```

`data_stream.py` uruchamiać po 18:15 (wtedy ma dzisiejszą sesję); strona działa otwarta wprost
z dysku, bez serwera.

**EC2 (Amazon Linux 2023)** — Python 3.14 z `dnf` obok systemowego, osobne środowisko
`venv314`, tylko gotowe paczki:

```bash
sudo dnf install -y python3.14
python3.14 -m venv venv314
venv314/bin/python -m pip install --only-binary=:all: -r requirements-ec2.txt
```

`crontab` (ścieżki skrócone; adres stróża **nigdy w gicie**):

```
CRON_TZ=Europe/Warsaw
KAFKA_BOOTSTRAP=localhost:9094
GOLD_DO_S3=1
STROZ_URL=<adres zgłoszenia u stróża>
0 18 * * * …/venv314/bin/python …/kod/data_ingestion.py >> …/companies/errors.txt 2>&1 ; …/venv314/bin/python …/kod/kafka_consumer.py >> …/companies/errors.txt 2>&1
10 18 * * * …/venv314/bin/python …/kod/silver.py >> …/companies/errors.txt 2>&1 && …/venv314/bin/python …/kod/gold.py >> …/companies/errors.txt 2>&1
30 18 * * * …/venv314/bin/python …/kod/control.py >> …/companies/errors.txt 2>&1
```

Instalacja brokera Kafki na EC2:
[`Plan-05-aws-migracja.md`](Plan-05-aws-migracja.md).

Spisy paczek są dwa, celowo bez wspólnego `requirements.txt`. `requirements-lokalny.txt`
(laptop) ma też `matplotlib`, `pytest` i `pyarrow`. `requirements-ec2.txt` (EC2, 18 paczek) ma
te same wersje, ale tylko to, czego potrzebuje potok.

---

## Co się zepsuło i co z tego wynika

- **01.09 — trzy lata historii poszły do Kafki drugi raz.** Pamięć Producenta leżała
  w gicie, a operacja gita na EC2 ją podmieniła. Wniosek: stan maszyny nie należy do
  repozytorium. `companies/` jest poza gitem od 07.09, `silver/` i `gold/` od 21.09.
- **26, 27 i 31.08 — dni przepadły po cichu.** Producent zapisywał „wysłane”, zanim broker
  cokolwiek potwierdził. Wniosek: zapisywać „zrobione” dopiero po potwierdzeniu.
- **17.09 — zakładka szła przed danymi.** Biblioteka Kafki sama zapisywała zakładkę co 5
  sekund, zanim dane trafiły do S3. Pokazane na żywo: zakładka przeskoczyła o 3 przy pustym
  `live/`. Wniosek: domyślne zachowanie biblioteki sprawdzać w jej kodzie, nie w opisie.
- **04.09 — Athena oddała pół tabeli bez błędu.** Wniosek: przed nadpisaniem porównać liczbę
  wierszy z poprzednią.
- **Do 08.09 — „ukończone” za wcześnie.** Mechanizmy nazwane ukończonymi po ręcznym teście psuły
  się bez nadzoru, na EC2, przy awarii. Wniosek: przegląd całości 08.09, pięć warunków
  „zrobione”, notatka projektowa (co może pójść źle) przed każdym nowym mechanizmem
  i liczby przewidziane przed każdym biegiem.
- **Sygnał awarii:** szukanie słowa „błąd” w logu nie łapie ciszy. Wniosek: dowód sukcesu
  plus zewnętrzny stróż, który alarmuje także wtedy, gdy nikt się nie zgłosi.
- **08.09 — cena z trwającej sesji.** O 16:43 Yahoo miało już świecę z dzisiejszą datą i ceną
  sprzed zamknięcia. Godzinę pilnował tylko `cron`. Wniosek: granica czasu w kodzie
  (`session.py`), ze strefą czasową, żeby działała także zimą i na serwerze w UTC.
- **08.10 — trzy jednakowe ceny w środku tygodnia.** Dwie hipotezy (błąd w kodzie, dzisiejsza
  cena we wczorajszym dniu) okazały się złe. Odpowiedź dało archiwum GPW: to było zamknięcie
  z poprzedniego piątku. Wniosek: dziwną liczbę najpierw szukać w źródle, potem zgadywać.
- **08.10 — strażnik, który przepuszczał wszystko.** `except ClientError` brał każdą odmowę S3
  za „nowa spółka”, a wtedy strażnik porównywał z zerem. Wniosek: łapać tylko ten błąd, na który
  jest plan (`404`), a resztę puszczać dalej (`raise`).

---

## Struktura folderów i notatki

| Folder / plik | Co w nim jest |
|---|---|
| `kod/` | skrypty i testy (tabela wyżej) |
| `companies/` | pamięć Producenta i log `errors.txt` — **poza gitem**, każda maszyna ma własne |
| `bronze/` | lokalne pliki Parquet z kompakcji — poza gitem |
| `silver/`, `gold/` | wyniki biegu na EC2 — poza gitem, w repozytorium tylko pusty `.gitkeep` |
| `wykresy/` | dwa obrazki i raport Power BI |
| `strona/` | `index.html` (strona, w gicie); `dane.js` i `pobrane/` robi `data_stream.py` — poza gitem |
| `notatki/plany/` | notatki projektowe (każdy mechanizm: co, po co, co może pójść źle, decyzje, wyniki), [przegląd z 23.10](Przeglad-2026-10-23-calosc.md) (źródło prawdy o wadach; przeglądy z [08.10](Przeglad-2026-10-08-calosc.md) i [08.09](Przeglad-2026-09-08-co-nie-gra.md) to już historia), [historia projektu](Historia-projektu.md) (dawny README z datami), [historia stanu](Historia-stanu.md) (codzienne sekcje stanu z CLAUDE.md, 12.09–10.10) |
| `notatki/Slownik.md` | pojęcia wyjaśnione prostym językiem, z przykładami |
| `notatki/lekcje/`, `notatki/Zrodla.md` | materiały do nauki |
| `notatki/dziennik/` | zapis każdej sesji — **prywatny, poza gitem** |
| `aws/` | klucz SSH — poza gitem |
| `CLAUDE.md` | zasady pracy z asystentem AI, bieżący stan projektu, codzienna kontrola i otwarte sprawy |
| `requirements-*.txt` | spisy paczek dla dwóch maszyn |

**Jak powstaje projekt:** kod i testy pisze autor. Asystent AI (Claude) tłumaczy pojęcia na
przykładach, przygotowuje notatki projektowe i instrukcje, przewiduje wyniki przed biegiem
i prowadzi dokumentację. Wyjątek: kod strony (HTML, CSS, JavaScript w `strona/index.html`) pisze
asystent, a autor uzgadnia każdy jej element; dane dla strony (`kod/data_stream.py`) pisze autor. Zasady tej współpracy są w `CLAUDE.md` (plik lokalny, od 06.11.2026 poza gitem).

Folder `notatki/` to sejf Obsidiana: zapisy w podwójnych nawiasach kwadratowych to linki
między notatkami.
