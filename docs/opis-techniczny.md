# GPW Pulse: opis techniczny

Uzupełnienie [README](../README.md) dla kogoś, kto chce uruchomić potok, zrozumieć log albo dojść do
przyczyny awarii. Stan na 29 grudnia 2026: 844 sesje na spółkę, 2532 wiersze w warstwie gold.

- [Rozkład dnia](#rozkład-dnia)
- [Gdzie leżą dane](#gdzie-leżą-dane)
- [Zmienne środowiskowe](#zmienne-środowiskowe)
- [Kontrola po biegu](#kontrola-po-biegu)
- [Co się dzieje przy awarii](#co-się-dzieje-przy-awarii)
- [Prace ręczne](#prace-ręczne)
- [Serwer](#serwer)
- [Testy](#testy)
- [Znane ograniczenia](#znane-ograniczenia)

## Rozkład dnia

Godziny są polskie przez cały rok, bo `crontab` ma `CRON_TZ=Europe/Warsaw`. Serwer pracuje w UTC, dlatego
w logu bieg z 18:00 ma zimą godzinę 17:00, a latem 16:00.

| Godzina | Gdzie | Co się dzieje |
|---|---|---|
| 18:00 | EC2 | `data_ingestion.py` wysyła dzisiejszą sesję do Kafki, zaraz po nim `kafka_consumer.py` zapisuje ją do S3 |
| 18:10 | EC2 | `silver.py`, a po jego powodzeniu `gold.py`, który wysyła wyniki do S3 |
| 18:30 | EC2 | `control.py` sprawdza log i tabelę w Athenie, wynik idzie do healthchecks.io |
| do 19:00 | healthchecks.io | czeka na zgłoszenie; jeśli nie przyjdzie żadne, wysyła alarm |
| 19:15, pon.–pt. | chmura Anthropic | [druga kontrola](#druga-kontrola-w-chmurze): pliki gold, liczba sesji, ceny z archiwum GPW |

Sesja na GPW kończy się o 17:00, ale Yahoo Finance podaje zamknięcie dopiero po kilkudziesięciu minutach.
O 17:45 potrafiło go jeszcze nie być, stąd start o 18:00 i granica 17:55 w kodzie. W weekend biegi idą tak
samo: nie ma nowych dni, a kontrola kończy się wynikiem `OK`.

## Gdzie leżą dane

Wszystko jest w jednym buckecie S3, a Athena czyta go przez cztery tabele zewnętrzne.

| Miejsce w S3 | Tabela | Format | Zawartość |
|---|---|---|---|
| `bronze/spolka=…/` | `bronze` | Parquet | zakończone miesiące, jeden plik na spółkę |
| `live/spolka=…/` | `live` | JSON | sesje od ostatniej kompakcji, jeden plik na spółkę z każdego biegu |
| `gold/dane_dzienne/` | `gold_dane_dzienne` | CSV | każda sesja: `data`, `cena`, `spolka`, `zmiana_proc`, `miesiac` |
| `gold/ranking/` | `gold_ranking_spolek` | CSV | wiersz na spółkę: najbardziej zmienny pełny miesiąc i zmiana za cały okres |

Tabele `bronze` i `live` mają partycje według spółki. Tabele gold są dopasowane do plików po kolejności
kolumn, nie po nazwach, więc każda zmiana kolumn w `gold.py` wymaga zmiany tabeli.

Definicje czterech tabel są w `sql/tabele/`. Po założeniu `bronze` i `live` trzeba jeszcze dodać partycje
(`MSCK REPAIR TABLE`), bo bez nich tabela jest pusta. 16 grudnia 2026 z każdego pliku założono tabelę próbną
i liczby wierszy zgadzały się z prawdziwymi. Pliki nie są podłączone do potoku: po zmianie tabeli w Athenie
trzeba poprawić także plik.

Cztery zapytania w `sql/kontrola.sql` uruchamia się ręcznie: dni na spółkę, dni z dwiema różnymi cenami, dni bez
kompletu spółek i pliki czekające na kompakcję.

Na serwerze zostają pliki pośrednie (`silver/clean_data.csv`, `gold/*.csv`), log biegów i **pamięć
producenta**, czyli lista dni już wysłanych, osobna dla każdej spółki. Żaden z nich nie jest w repozytorium.

**Pełny miesiąc** w rankingu to miesiąc, który nie jest pierwszym ani ostatnim w historii i ma co najmniej
15 sesji. W grudniu 2026 daje to 117 z 123 miesięcy (41 miesięcy × 3 spółki).

## Zmienne środowiskowe

| Zmienna | Kto czyta | Znaczenie |
|---|---|---|
| `KAFKA_BOOTSTRAP` | producent, konsument | adres brokera; bez niej oba skrypty kończą się komunikatem i kodem 1 |
| `GOLD_DO_S3` | `gold.py` | `1` wysyła wyniki do S3, bez niej zostają tylko na dysku |
| `STROZ_URL` | `control.py` | adres zgłoszeń w healthchecks.io, **tajny**; bez niego wynik trafia tylko do logu |
| `NADROB` | producent | `1` wysyła też zaległe dni, używana tylko ręcznie |
| `PRODUCENT_DATA` | producent | udaje inną bieżącą datę, tylko do testów |
| `KONTROLA_LOG`, `KONTROLA_DATA` | `control.py` | inny plik logu i inna data, do ręcznych prób |
| `DROGA_DATA` | `path.py` | inna data przy osobnym uruchomieniu |

## Kontrola po biegu

`control.py` wycina z logu ostatni bieg i szuka w nim dowodu, że każdy krok się udał:

- bieg ma dzisiejszą datę;
- przy każdej spółce jest `stan: zapisane`, czyli broker potwierdził wiadomości;
- konsument wypisał `Odebrano`;
- `gold.py` dwa razy wypisał `S3: wysłano`;
- nie ma wstrzymanych dni ani `Traceback`.

Potem pyta Athenę o tabelę `gold_dane_dzienne` i sprawdza daty: jest dzisiejsza sesja w dzień roboczy, nie ma
dat z przyszłości, wszystkie spółki mają tyle samo dni i żadnej nie brakuje.

Przy sukcesie wysyła zwykłe zgłoszenie, a przy awarii listę problemów razem z logiem. healthchecks.io wysyła
mail tylko przy **zmianie stanu**: dwie awarie z rzędu dają jeden mail. Dopóki nie przyjdzie mail o powrocie,
log trzeba przeglądać codziennie.

### Druga kontrola, w chmurze

Od 14 grudnia 2026, od poniedziałku do piątku o 19:15, działa osobne zaplanowane zadanie w chmurze Anthropic.
Agent AI (Claude) czyta stan zgłoszeń w healthchecks.io i oba pliki gold z S3, a potem sprawdza:

- godzinę zapisu plików i liczbę sesji na spółkę względem oczekiwanej;
- ostatnią sesję, powtórzone dni i puste ceny;
- trzy ceny z ostatniej sesji względem archiwum notowań GPW, co do grosza.

Zadanie zna dni wolne giełdy, więc w święto nie zgłasza fałszywego alarmu. Klucze ma tylko do odczytu i niczego
nie naprawia. Wysyła jedno powiadomienie na telefon, także przy dobrym wyniku. Brak powiadomienia znaczy, że
kontrola się nie odbyła; tak było 21 grudnia 2026. Logu na serwerze i Kafki to zadanie nie widzi.

## Co się dzieje przy awarii

| Awaria | Skutek | Co dalej |
|---|---|---|
| Kafka nie odpowiada | pamięć producenta zostaje bez zmian (`stan: nietknięte`), kontrola zgłasza awarię | dzień jest niewysłany i trzeba go nadrobić |
| Yahoo nie odpowiada albo spóźnia się z ceną | brak dzisiejszej sesji, kontrola zgłasza awarię | jak wyżej |
| S3 odmawia zapisu z konsumenta | offset nie idzie do przodu, wiadomości czekają w Kafce | odczyta je następny bieg |
| Athena zwraca błąd | `silver.py` kończy się błędem, `gold.py` nie rusza, w S3 zostaje poprzedni wynik | kontrola zgłasza awarię, następny bieg liczy wszystko od nowa |
| ten sam dzień ma dwie różne ceny, cena jest pusta albo brakuje spółki | `silver.py` zatrzymuje się i wypisuje problem, `gold.py` nie rusza, w S3 zostaje poprzedni wynik | [usunąć złą cenę](#dwie-różne-ceny-tego-samego-dnia) |
| Athena bez błędu zwraca część danych | kompakcja przerywa przy ubytku wierszy, skrypt strony przy ubytku sesji, kontrola przy różnej liczbie dni między spółkami | ponowić później |
| serwer nie działa albo cron nie ruszył | nie ma zgłoszenia, healthchecks.io wysyła alarm | sprawdzić serwer |
| święto w dzień roboczy | fałszywy alarm, bo kontrola nie zna kalendarza GPW | nic, odwoła go najbliższy bieg w sobotę albo w dzień sesji |

Silver i Gold za każdym razem liczą całą historię od nowa. Po usunięciu przyczyny nie trzeba więc niczego
naprawiać w wynikach, wystarczy następny bieg.

## Prace ręczne

Między 17:55 a 18:35 nic nie uruchamia się ręcznie, żeby nie wejść w drogę biegom z crona.

### Kompakcja, raz w miesiącu

`python kod/compaction.py`, tylko lokalnie, bo zapis Parquetu wymaga `pyarrow`, którego nie ma na serwerze.

1. Pobiera kopię obecnych plików `bronze/`.
2. Czyta z Atheny wszystkie sesje sprzed bieżącego miesiąca.
3. Sprawdza dane tymi samymi regułami co `silver.py` i przerywa, jeśli znajdzie problem.
4. Porównuje liczbę wierszy każdej spółki z kopią i przerywa, jeśli którejś ubyło.
5. Zapisuje nowe pliki Parquet i kasuje z `live/` te, których wszystkie dni są już w `bronze/`.

Ostatnia kompakcja, z 14 grudnia 2026, objęła październik i listopad: `bronze/` urosło z 783 do 825 sesji
na spółkę, a łączna liczba dni przed i po była taka sama (835).

### Dwie różne ceny tego samego dnia

Silver zatrzymuje się wtedy każdego wieczoru, aż zła cena zniknie z `live/`. Ceny różniące się o mniej niż grosz
traktuje jak jednakowe. Dotąd taki dzień się nie zdarzył.

1. Odczytać z logu spółkę, dzień i obie ceny (`Silver: problem - …`).
2. Sprawdzić w [archiwum notowań GPW](https://www.gpw.pl/archiwum-notowan), która cena jest prawdziwa.
3. Znaleźć w Athenie plik ze złą ceną: zapytanie o `"$path"`, `data` i `cena` z tabeli `live` dla tej spółki.
4. Skopiować ten plik na dysk, a potem usunąć go z S3. Jeśli są w nim także inne dni, trzeba zachować je osobno.
5. Uruchomić `silver.py` i `gold.py` albo poczekać na wieczorny bieg.

### Nadrabianie zaległego dnia

Dzień, który nie przyszedł o 18:00, następnego wieczoru jest już zaległy. Producent go wstrzymuje, a w logu
dopisuje jego datę i cenę z Yahoo.

1. Porównać ceny z logu z [archiwum notowań GPW](https://www.gpw.pl/archiwum-notowan).
2. Jeśli się zgadzają, uruchomić producenta z `NADROB=1`, a po nim konsumenta.
3. Sprawdzić w Athenie wysłane ceny.

Jeśli się nie zgadzają, trzeba poczekać na poprawkę Yahoo. Bieg z `NADROB=1` był dotąd sprawdzony tylko na
kopii projektu, bo na serwerze nie było jeszcze potrzebny.

### Nowa spółka

1. Dopisać ją do listy w `kod/config.py`.
2. Uruchomić producenta z `NADROB=1`, bo cała jej historia jest dla niego zaległa.
3. Uruchomić konsumenta, a potem dodać partycję w Athenie (`MSCK REPAIR TABLE`). Bez tego Athena nie zobaczy
   danych i nie zgłosi błędu.

Yahoo oddaje trzy lata wstecz od dnia pobrania, więc nowa spółka będzie miała krótszą historię niż pozostałe.
Kontrola zgłosi wtedy różną liczbę dni, a skrypt strony nie przyjmie takich danych. Obie reguły trzeba
najpierw dostosować.

### Dane dla strony

`python kod/data_stream.py` po 18:15, a potem otwarcie `strona/index.html` z dysku. Skrypt pobiera oba pliki
gold, sprawdza je i zapisuje `strona/dane.js`. Przy problemie kończy się kodem 1 i zostawia poprzedni plik.

`python kod/page_random_data.py` robi dane do pokazowej wersji strony: wymyślone ceny trzech fikcyjnych spółek
od 14 sierpnia 2023 do dnia uruchomienia. Nie łączy się z AWS. Ceny są losowane ze stałego ziarna, więc kolejne
biegi dają tę samą historię, i przechodzą przez te same funkcje co prawdziwe (`gold.py`, `data_stream.py`). Wynik
to `pokaz/dane.js`, poza repozytorium. Dni wolne giełdy są wpisane do końca 2028 roku; później skrypt zatrzyma się
z komunikatem. `strona/index.html` rozpoznaje taki plik i pokazuje na każdej zakładce pasek „Dane przykładowe”.

### Publikacja strony pokazowej

Strona pokazowa jest na GitHub Pages: <https://gracjan20022002-prog.github.io/GPW---pulse/>. Publikuje ją
`.github/workflows/strona.yml` po każdym `push` do `main`, w dwóch zadaniach. `budowa` uruchamia testy, tworzy
`pokaz/dane.js`, dokłada `strona/index.html` i pakuje folder `pokaz`. `publikacja` rusza dopiero po udanej
budowie i wystawia paczkę. W pliku jest też harmonogram (poniedziałek–piątek, 18:37 czasu polskiego) i ręczne
uruchomienie przyciskiem w zakładce Actions. GitHub potrafi uruchomić harmonogram z opóźnieniem: w pierwszych
trzech dniach strona odświeżała się dopiero ok. 23:06. Workflow nie używa żadnych kluczy AWS.

- **Nieudany test zatrzymuje publikację.** Sprawdzono to 23 grudnia 2026, jeszcze przed podziałem na dwa zadania,
  na osobnej gałęzi ze złą ceną startową: 1 test nie przeszedł, dalsze kroki się nie wykonały, a w internecie
  została poprzednia strona.
- **Pakowanie i publikacja są osobno.** W jednym zadaniu krok publikacji potrafił nie zobaczyć paczki przyjętej
  sekundę wcześniej (`No artifacts named "github-pages"`). To znana usterka `actions/deploy-pages`. Przy dwóch
  zadaniach nieudaną publikację można powtórzyć przyciskiem „Re-run failed jobs”, bez budowania od nowa.
- **Publikować wolno tylko z gałęzi `main`.** Pilnuje tego reguła środowiska `github-pages` w ustawieniach
  repozytorium.
- **Po 60 dniach bez aktywności w repozytorium GitHub wyłącza harmonogram.** Strona zostaje wtedy z ostatnimi
  danymi, a harmonogram trzeba włączyć ręcznie w zakładce Actions.

## Serwer

Amazon EC2 `t3.micro` z Amazon Linux 2023 i stałym adresem IP. Do S3 i Atheny skrypty wchodzą przez rolę IAM
przypisaną do serwera, więc nie ma na nim żadnych kluczy AWS.

**Python.** Wersja 3.14 stoi obok systemowej, w osobnym środowisku:

```bash
sudo dnf install -y python3.14
python3.14 -m venv venv314
venv314/bin/python -m pip install --only-binary=:all: -r requirements-ec2.txt
```

**Kafka.** Wersja 4.3 w trybie KRaft (bez ZooKeepera), jako usługa systemd, która startuje razem z serwerem.
Skrypty łączą się z nią lokalnie, na porcie 9094. Serwer ma tylko 1 GB pamięci, dlatego pamięć JVM jest
ograniczona w pliku usługi (`KAFKA_HEAP_OPTS`), a system ma plik wymiany. Plik usługi to `serwer/kafka.service`.
Ustawień brokera (`server.properties`) w repozytorium nie ma, bo zawierają adres serwera.

**Cron.** Pełny wzór jest w `serwer/crontab.przyklad`, tutaj ścieżki są skrócone. Adres zgłoszeń nie trafia do
repozytorium:

```
CRON_TZ=Europe/Warsaw
KAFKA_BOOTSTRAP=localhost:9094
GOLD_DO_S3=1
STROZ_URL=<adres zgłoszeń>
0 18 * * *  …/python …/data_ingestion.py >> …/errors.txt 2>&1 ; …/python …/kafka_consumer.py >> …/errors.txt 2>&1
10 18 * * * …/python …/silver.py >> …/errors.txt 2>&1 && …/python …/gold.py >> …/errors.txt 2>&1
30 18 * * * …/python …/control.py >> …/errors.txt 2>&1
```

Między producentem a konsumentem stoi `;`, bo konsument ma ruszyć także po awarii producenta. Między Silver
a Gold stoi `&&`, bo Gold nie ma prawa liczyć na starych danych.

**Paczki.** Są dwa spisy i celowo nie ma wspólnego `requirements.txt`. `requirements-ec2.txt` ma tylko to,
czego potrzebuje potok. `requirements-lokalny.txt` dodaje `matplotlib`, `pytest` i `pyarrow`, w tych samych
wersjach pozostałych paczek.

## Testy

`pytest kod/ -v` uruchamia 77 testów w ok. sekundę. Żaden nie łączy się z AWS ani z Kafką.

| Plik | Ile | Co sprawdza |
|---|---|---|
| [`test_session.py`](../kod/test_session.py) | 18 | granica 17:55 latem, zimą i w UTC oraz podział dni na wysyłane i wstrzymane |
| [`test_data_stream.py`](../kod/test_data_stream.py) | 15 | sprawdzanie plików gold, dane dla strony, zapis i odczyt `dane.js` |
| [`test_control.py`](../kod/test_control.py) | 13 | ocena logu, na prawdziwym bloku z 18 września i jego zepsutych wersjach |
| [`test_page_random_data.py`](../kod/test_page_random_data.py) | 9 | wymyślone dane: dni sesji, stałe ceny z tego samego ziarna, wydarzenia, brak prawdziwych spółek |
| [`test_gold.py`](../kod/test_gold.py) | 8 | zmiany procentowe, wybór pełnego miesiąca, ranking i kolejność kolumn |
| [`test_silver.py`](../kod/test_silver.py) | 7 | dwie różne ceny, powtórki, pusta cena, brak spółki, jeden wiersz na dzień |
| [`test_path.py`](../kod/test_path.py) | 7 | sprawdzanie dat: brak sesji, data z przyszłości, różna liczba dni, brak spółki |

Te same testy uruchamia GitHub Actions, na Linuksie z Pythonem 3.14 i paczkami z `requirements-lokalny.txt`.
Ruszają po zmianie w folderze `kod/`, w tym spisie paczek albo w pliku `.github/workflows/testy.yml`, który
opisuje przebieg. Zmiana samej dokumentacji ich nie uruchamia. Nieudany test daje czerwony
krzyżyk przy commicie i mail od GitHuba, ale nie blokuje wysłania kodu ani pobrania go na serwer. Działanie
sprawdzono 15 grudnia 2026 na osobnej gałęzi z celowo zmienionym progiem godziny: 2 testy nie przeszły.

Próbę z dwiema cenami zrobiono też 17 grudnia 2026 na prawdziwej Athenie: `silver.py` zatrzymał się i nie ruszył
pliku wynikowego.

Testów nie mają jeszcze konsument, główna część producenta ani zapis i kasowanie plików w `compaction.py`.

## Znane ograniczenia

Najważniejsze są w [README](../README.md#ograniczenia). Poza nimi:

- Producent wysyła każdy dzień raz. Późniejsza poprawka ceny w Yahoo nie trafi do S3.
- `control.py` nie zauważy dnia, którego brakuje wszystkim spółkom naraz, jeśli nie jest to dzisiejszy dzień.
  Wyłapie go kontrola w chmurze, bo zna oczekiwaną liczbę sesji.
- Strażnik kompakcji nie odróżni skasowanego pliku `bronze` od nowej spółki, bo w obu przypadkach S3
  odpowiada `404`. Kopia sprzed kompakcji ma tylko jedno pokolenie.
- Dwie kolumny rankingu nazywają się inaczej w pliku (`pierwsza_cena`, `ostatnia_cena`) niż w tabeli Atheny
  (`pierwotna_cena`, `aktualna_cena`). Danych to nie psuje, bo liczy się kolejność.
- W logu zostają ostrzeżenia `pandas` (SQLAlchemy) i `kafka-python` (`value_deserializer`).
