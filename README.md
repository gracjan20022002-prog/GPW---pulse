<div align="center">

**Polski** · [English](README.en.md)

# GPW Pulse

**Codzienny potok danych dla spółek z Giełdy Papierów Wartościowych w Warszawie:<br>
od surowych notowań, przez kolejkę Kafka i data lake w AWS, po ranking, kontrolę jakości i stronę z wynikami.**

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![Apache Kafka](https://img.shields.io/badge/Apache_Kafka-4.3-231F20?logo=apachekafka&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-EC2_·_S3_·_Glue_·_Athena-FF9900)
![pandas](https://img.shields.io/badge/pandas-3.0-150458?logo=pandas&logoColor=white)
![Parquet](https://img.shields.io/badge/Apache_Parquet-format-50ABF1?logo=apacheparquet&logoColor=white)
[![pytest](https://img.shields.io/github/actions/workflow/status/gracjan20022002-prog/GPW---pulse/testy.yml?branch=main&label=pytest&logo=pytest&logoColor=white)](https://github.com/gracjan20022002-prog/GPW---pulse/actions/workflows/testy.yml)

**[Zobacz stronę pokazową](https://gracjan20022002-prog.github.io/GPW---pulse/)** (ceny i spółki są na niej wymyślone)

[Architektura](#architektura) · [Decyzje projektowe](#decyzje-projektowe) · [Strona z wynikami](#strona-z-wynikami) · [Uruchomienie](#uruchomienie)

</div>

[![Strona pokazowa GPW Pulse, widok startowy z wymyślonymi danymi](grafiki/strona-start.png)](https://gracjan20022002-prog.github.io/GPW---pulse/)

## O projekcie

GPW Pulse to potok danych działający w chmurze AWS. Codziennie po zamknięciu sesji pobiera kursy
trzech spółek z GPW: **Cyber_Folks**, **Synektik** i **XTB**. Notowania przechodzą przez kolejkę
Apache Kafka i trafiają do data lake na Amazon S3, ułożonego w warstwy bronze, silver i gold. Z nich
Athena i pandas liczą dzienne zmiany cen, zmianę za cały okres i najbardziej zmienny miesiąc każdej
spółki.

Najwięcej uwagi poświęcono temu, co dzieje się, gdy coś pójdzie nie tak. Potok nie gubi danych przy
awarii brokera ani zapisu, nie przyjmuje niepewnych cen i po każdym biegu sam sprawdza swój wynik.
Gdy coś się nie zgadza albo bieg w ogóle się nie odbędzie, przychodzi mail.

| Obszar | Stan (grudzień 2026) | Skąd wiadomo |
|---|---|---|
| Historia notowań | od sierpnia 2023, ponad 840 sesji na spółkę | liczba wierszy w plikach gold |
| Kompletność | żadnej brakującej sesji | każdy dzień roboczy bez notowań to święto giełdowe |
| Zgodność z giełdą | 250 sprawdzonych cen, wszystkie co do grosza, w tym każda sesja od 5 października do 23 grudnia 2026 | porównanie z archiwum notowań GPW |
| Testy | 77 testów w pytest, uruchamiane na Linuksie po każdym `push` | [wyniki w GitHub Actions](https://github.com/gracjan20022002-prog/GPW---pulse/actions/workflows/testy.yml) |
| Kod potoku | 12 skryptów w Pythonie, ok. 780 linii z opisami | folder `kod/` |

## Architektura

![Architektura GPW Pulse: źródło, serwer EC2 z Kafką, Amazon S3 i Athena, nadzór i komputer lokalny](grafiki/architektura.png)

**Przepływ danych**

1. **Pobieranie.** Producent porównuje odpowiedź Yahoo Finance z lokalną pamięcią wysłanych dni
   i nową sesję wysyła do Kafki. Na każdą wiadomość czeka na potwierdzenie brokera.
2. **Kolejka.** Kafka działa na serwerze EC2 w trybie KRaft, jako usługa systemd. Konsument zapisuje
   wiadomości do S3 jako JSON i dopiero potem przesuwa offset.
3. **Silver.** Jedno zapytanie w Athenie łączy historię z `bronze/` i bieżący miesiąc z `live/`.
   Potem pandas poprawia typy, sprawdza dane i usuwa powtórzone dni.
4. **Gold.** Ta warstwa liczy dzienne zmiany procentowe, zmianę za cały okres i najbardziej zmienny
   pełny miesiąc każdej spółki. Wynik wraca do S3, gdzie czytają go tabele w Athenie.
5. **Kontrola.** Skrypt kontrolny sprawdza log biegu i daty w tabelach gold, a wynik wysyła do
   healthchecks.io.
6. **Strona.** Skrypt `data_stream.py` pobiera pliki gold z S3, sprawdza je i przygotowuje dane dla
   strony.

## Warstwy danych

![Warstwy bronze, silver i gold: pliki na każdym etapie](grafiki/warstwy.png)

- **Bronze** to surowe notowania w S3, w dwóch postaciach. W `live/` leżą notowania od ostatniej
  kompakcji: pliki JSON zapisane przez konsumenta, jeden na spółkę z każdego biegu. W `bronze/` leży
  starsza historia w Parquecie, jeden plik na spółkę. Obie części są tabelami w Athenie,
  z partycjami według spółki.
- **Silver** to jeden plik `clean_data.csv` na serwerze: zapytanie `bronze UNION live`, poprawione
  typy, bez powtórzonych dni. Kolumny: `data`, `cena`, `spolka`.
- **Gold** to dwa pliki w S3, które czytają tabele w Athenie. `dane_dzienne.csv` dodaje zmianę
  procentową i miesiąc, a `ranking.csv` ma po wierszu na spółkę: najbardziej zmienny pełny miesiąc
  i zmianę za cały okres.
- **Odbiorcy** korzystają tylko z warstwy gold. Kontrola czyta daty w Athenie, a skrypt strony
  pobiera oba pliki z S3.

## Decyzje projektowe

### Po co Kafka przy trzech wiadomościach dziennie

Przy tej skali wystarczyłby jeden skrypt zapisujący prosto do S3, więc Kafka jest tu świadomie na
wyrost. Projekt miał przejść całą drogę typowego potoku: producent, broker, konsument, grupa
i offsety, razem z awariami, które się z tym wiążą. Jest też praktyczny zysk. Pobranie i zapis nie
zależą od siebie, więc gdy S3 odmówi zapisu, wiadomości czekają w kolejce i odczyta je następny bieg.
Ceną jest dodatkowa usługa do utrzymania i to z nią wiążą się dwa z sześciu incydentów opisanych niżej.

### Żadna sesja nie ginie po cichu

Producent zapisuje „wysłane” dopiero wtedy, gdy broker potwierdzi każdą wiadomość. Konsument ma
wyłączony automatyczny commit i przesuwa offset dopiero po udanym zapisie do S3. Awaria w dowolnym
miejscu kończy się więc w najgorszym razie powtórzeniem dnia, a nie jego utratą (*at-least-once*).
Powtórki usuwa warstwa silver.

Powtórka z inną ceną to już nie powtórka, tylko błąd w danych. Silver zatrzymuje wtedy potok i podaje
spółkę, dzień i obie ceny, zamiast wybrać jedną z nich. Ostatni dobry wynik zostaje w S3.

### Tylko pewne ceny

Yahoo Finance podaje wiarygodne zamknięcie tylko dla sesji z dnia zapytania. Dla wcześniejszych dni
potrafiło przez tydzień zwracać ceny sprzed kilku dni, i to dla całej GPW. Dlatego producent wysyła
wyłącznie bieżącą sesję. Zaległe dni wstrzymuje, opisuje w logu i zgłasza jako awarię, a nadrabia się
je ręcznie po porównaniu z archiwum GPW. Granica czasu w kodzie, liczona w strefie Europe/Warsaw,
nie pozwala też wziąć ceny z trwającej sesji. Działa tak samo latem i zimą, chociaż serwer pracuje
w UTC.

### Kompakcja, która nie skasuje historii

Każdy bieg dokłada do S3 małe pliki JSON, a Athena czyta je tym wolniej, im jest ich więcej. Kompakcja
przepisuje zakończone miesiące do Parquetu, po jednym pliku na spółkę, i kasuje pliki źródłowe. Parquet
to skompresowany format kolumnowy z zapisanymi typami danych. Trzy lata notowań jednej spółki zajmują
w nim ok. 10 KB, a jako JSON ok. 38 KB. Przed zapisem dane przechodzą tę samą kontrolę co w Silver.

Najgroźniejszy jest tu zapis niepełnych danych: Athena potrafiła bez żadnego błędu zwrócić 405 wierszy
zamiast 2283. Dlatego skrypt najpierw pobiera kopię poprzedniej wersji, porównuje liczbę wierszy każdej
spółki i przerywa przy ubytku. Za brak pliku uznaje tylko odpowiedź `404`. Każdy inny błąd S3 zatrzymuje
skrypt, zanim cokolwiek zostanie nadpisane.

### Kontrola, która widzi także ciszę

Kontrola nie szuka w logu słowa „error”, tylko dowodu sukcesu każdego kroku. W tabelach Atheny
sprawdza cztery rzeczy:
- jest dzisiejsza sesja w dzień roboczy;
- nie ma dat z przyszłości;
- wszystkie spółki mają tyle samo dni;
- żadnej spółki nie brakuje.

Zgłoszenie trafia do healthchecks.io, które działa jak *dead man's switch*. Alarm przychodzi także
wtedy, gdy zgłoszenia nie ma wcale, bo serwer leży albo cron nie ruszył.

Ta kontrola sprawdza daty, ale nie ceny. Robi to druga, niezależna od serwera: zaplanowane zadanie
w chmurze, w którym agent AI (Claude) od poniedziałku do piątku liczy sesje w plikach gold i porównuje
ostatnie ceny z archiwum GPW. Ma dostęp tylko do odczytu i niczego nie zmienia. Wynik przychodzi
powiadomieniem na telefon, także wtedy, gdy wszystko się zgadza. Brak powiadomienia znaczy więc, że
kontrola się nie odbyła.

### Liczby zapisane przed uruchomieniem

Biegi i zmiany mają wynik przewidziany z góry: numer linii w logu, liczbę wierszy, offset
w Kafce, a nawet rozmiar pliku w S3. Rozjazd znaczy, że zmieniło się coś, czego nikt nie przewidział.
Ceny są dodatkowo porównywane z archiwum notowań GPW, a nie z serwisami pośrednimi.

## Incydenty i wnioski

| Co się stało | Wniosek |
|---|---|
| Plik z pamięcią producenta leżał w repozytorium. Operacja gita na serwerze go podmieniła i trzy lata historii trafiły do Kafki drugi raz. | Stan maszyny nie należy do repozytorium. |
| Producent zapisywał „wysłane” przed potwierdzeniem brokera, więc przy martwym brokerze dni znikały bez śladu. | „Zrobione” zapisuje się dopiero po potwierdzeniu. |
| kafka-python domyślnie zapisywał offset co 5 sekund, zanim dane trafiły do S3. Wyszło to na teście na żywo. | Domyślne zachowanie biblioteki trzeba sprawdzić w jej kodzie. |
| Strażnik kompakcji brał każdą odmowę S3 za „nową spółkę” i porównywał z zerem, czyli przepuszczał wszystko. | Łapać tylko ten błąd, na który jest plan. |
| Trzy jednakowe ceny w środku tygodnia wyglądały na błąd w kodzie. Yahoo podało zamknięcie z poprzedniego piątku. | Dziwną liczbę najpierw sprawdza się w źródle. |
| Tabela `bronze` była w Athenie opisana jako tekst, choć jej pliki od miesięcy były w Parquet. Dane czytały się dobrze tylko dlatego, że właściwy format miały partycje. | Definicję tabeli sprawdza się, zakładając z niej tabelę od nowa. |

## Stos technologiczny

- **Języki:** Python 3.14 z pandas, requests, kafka-python, boto3 i pyathena; SQL w Athenie
- **Kolejka:** Apache Kafka 4.3 w trybie KRaft, jako usługa systemd
- **Chmura:** AWS EC2 (Amazon Linux 2023), S3, Glue Data Catalog, Athena, IAM
- **Formaty:** JSON, Parquet, CSV
- **Harmonogram:** cron ze strefą Europe/Warsaw
- **Monitoring:** healthchecks.io
- **Testy:** pytest, uruchamiane automatycznie przez GitHub Actions
- **Strona:** HTML, CSS i JavaScript; wykresy w SVG, tło 3D w three.js; wersja pokazowa na GitHub Pages

## Strona z wynikami

Strona jest ostatnim ogniwem potoku i pokazuje jego wynik w czytelnej formie. Ma pięć zakładek i działa
w dwóch wersjach:
- **z prawdziwymi notowaniami:** bierze ceny i ranking wyłącznie z plików warstwy gold i działa lokalnie,
  otwierana wprost z dysku;
- **pokazowa, [dostępna w internecie](https://gracjan20022002-prog.github.io/GPW---pulse/):** ten sam plik
  strony, ale ceny, spółki i wydarzenia są wymyślone.

Rozpowszechnianie notowań GPW wymaga umowy licencyjnej, także gdy dane są opóźnione, a dostęp do nich
darmowy. Dlatego publicznie dostępna jest tylko wersja pokazowa i z niej pochodzą wszystkie zrzuty ekranu.

### Start

Strona główna odpowiada na pytanie, co zmieniła ostatnia sesja. Na górze są ceny i zmiany względem
poprzedniego dnia, niżej karty spółek z wykresem ostatnich miesięcy i trójwymiarowa siatka, po której
biegną linie kursów. Na dole codziennie zmienia się pojęcie dnia ze słownika.

![Cała strona główna: ostatnia sesja, notowania, trójwymiarowa siatka kursów, pojęcie dnia](grafiki/strona-start-cala.png)

### Wykresy

Pełna historia od sierpnia 2023, z wyborem spółek i okresu, w złotych albo w procentach. Na wykres można
nałożyć wydarzenia spółek, średnią z 20 sesji i pomiar zmiany między dwoma dniami. Pod wykresem są
statystyki wybranego okresu, mapa zmian miesiąc po miesiącu i ranking policzony w warstwie gold.

![Zakładka Wykresy: ceny trzech spółek z ostatnich sześciu miesięcy i zaznaczone wydarzenia](grafiki/strona-wykresy.png)

### Kalendarz

Raporty finansowe, walne zgromadzenia, dywidendy i dni bez sesji, od sierpnia 2023 do zapowiedzianych
terminów w 2027 roku. Ułatwia sprawdzenie, czy za skokiem kursu nie stoi raport. Prawdziwe wydarzenia są
wpisywane ręcznie i nie przechodzą przez potok. W wersji pokazowej układa je skrypt.

![Zakładka Kalendarz: najbliższe wydarzenia i miesiąc z raportami spółek i dniem bez sesji](grafiki/strona-kalendarz.png)

### Słownik

76 pojęć giełdowych w siedmiu kategoriach, z wyszukiwarką i odnośnikami między hasłami. Dzięki niemu ze
strony skorzysta także ktoś, kto nie zna pojęć takich jak kapitalizacja czy C/Z.

![Zakładka Słownik: lista haseł z kategoriami i karta wybranego pojęcia](grafiki/strona-slownik.png)

### Projekt

Droga danych krok po kroku, od Yahoo Finance do strony. Każdy krok ma kartę z opisem, narzędziem, miejscem
działania i tym, co się dzieje przy awarii. Niżej są warstwy danych, użyte narzędzia i ograniczenia.

### Skąd strona bierze dane

Skrypt `data_stream.py`, który przygotowuje dla niej dane, najpierw sprawdza pliki gold. Szuka braku
spółki, pustej ceny, powtórzonego dnia, daty z przyszłości i mniejszej liczby sesji niż poprzednio. Przy
problemie zostawia poprzednią wersję, bo lepsza jest stara strona niż zła.

Dane wersji pokazowej robi `page_random_data.py`. Losuje ceny trzech fikcyjnych spółek dla prawdziwych dni
sesji, a potem przepuszcza je przez te same funkcje, które liczą zmiany i ranking prawdziwych spółek.
Po każdej zmianie w kodzie, a także codziennie od poniedziałku do piątku, GitHub Actions uruchamia testy,
tworzy te dane i publikuje stronę. Gdy test nie przejdzie, w internecie zostaje poprzednia wersja.

## Struktura repozytorium

```
├── .github/workflows/       testy.yml: testy po każdym push, strona.yml: publikacja strony pokazowej
├── kod/
│   ├── data_ingestion.py    producent: Yahoo Finance → Kafka
│   ├── session.py           granica sesji, podział dni na wysyłane i wstrzymane
│   ├── kafka_consumer.py    konsument: Kafka → S3 live/
│   ├── silver.py            Athena (bronze + live) → oczyszczone dane
│   ├── gold.py              zmiany i ranking → S3 gold/
│   ├── control.py           kontrola po biegu, zgłoszenie do healthchecks.io
│   ├── path.py              sprawdzenie dat w tabelach Atheny
│   ├── compaction.py        live/ → bronze/ (Parquet), ze strażnikiem
│   ├── data_stream.py       dane dla strony z plików gold
│   ├── page_random_data.py  wymyślone dane do pokazowej wersji strony
│   ├── wykresy.py           wykres cen z Atheny
│   ├── ranking.py           wykres rankingu z Atheny
│   ├── config.py            spółki, bucket, region, baza
│   ├── test_*.py            testy
│   └── dane_testowe/        prawdziwy fragment logu do testów kontroli
├── sql/                     definicje tabel w Athenie i zapytania kontrolne
├── serwer/                  wzór crontab i plik usługi Kafki z EC2
├── strona/                  index.html, strona z wynikami
├── grafiki/                 schematy i zrzuty ekranu do README, źródła SVG w zrodla/
├── docs/                    opis techniczny: awarie, prace ręczne, konfiguracja serwera
├── requirements-lokalny.txt paczki dla komputera lokalnego
└── requirements-ec2.txt     paczki dla serwera
```

Pamięć producenta, log biegów i pliki pośrednie zostają na maszynach i nie trafiają do repozytorium.

## Uruchomienie

**Testy lokalnie** (Windows, PowerShell). Nie wymagają dostępu do AWS:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-lokalny.txt
pytest kod/ -v
```

**Pełny potok** wymaga konta AWS (S3, Glue, Athena) i serwera z Kafką:
- Amazon Linux 2023, Python 3.14 w osobnym środowisku z paczkami z `requirements-ec2.txt`;
- Kafka uruchomiona jako usługa systemd (`serwer/kafka.service`);
- tabele w Athenie założone z plików w `sql/tabele/`;
- trzy wpisy w cronie (`serwer/crontab.przyklad`), które uruchamiają kolejno producenta z konsumentem, warstwy silver i gold
  oraz kontrolę;
- konfiguracja w zmiennych środowiskowych: adres brokera `KAFKA_BOOTSTRAP`, wysyłka wyniku do S3
  `GOLD_DO_S3`, adres zgłoszeń `STROZ_URL`. Ostatnia zmienna jest tajna i nie trafia do repozytorium.

Konfigurację serwera, zachowanie przy awariach i prace ręczne opisuje
[opis techniczny](docs/opis-techniczny.md).

## Ograniczenia

- Jedno źródło danych, nieoficjalne API Yahoo Finance, bez planu B.
- Zła cena przy dobrej dacie nie zatrzyma potoku. Wykryje ją dopiero porównanie z archiwum GPW, już po biegu.
- Kontrola nie zna kalendarza giełdy, więc w święto przypadające w dzień roboczy daje fałszywy alarm.
- Dzień, który nie przyszedł na czas, nie wraca sam. Czeka na ręczne nadrobienie.
- Kompakcja i odświeżanie strony z prawdziwymi danymi są uruchamiane ręcznie.
- Nowa spółka wymaga kilku ręcznych kroków, między innymi nowej partycji w Athenie.

## Rozwój

- [x] dzienny potok na EC2: Yahoo Finance → Kafka → S3
- [x] warstwy bronze, silver i gold oraz tabele w Athenie
- [x] kompakcja do Parquetu ze strażnikiem liczby wierszy
- [x] kontrola po biegu i zewnętrzny monitoring
- [x] testy i strona z wynikami (lokalnie)
- [x] testy uruchamiane automatycznie po każdej zmianie (GitHub Actions)
- [x] strona pokazowa w internecie, na wymyślonych danych
- [x] codzienne porównanie cen z archiwum GPW w chmurze
- [ ] prawdziwe notowania na publicznej stronie, po wyjaśnieniu licencji na dane
- [ ] kalendarz sesji GPW w kontroli
- [ ] nadrabianie zaległych dni cenami z archiwum GPW
- [ ] orkiestracja zamiast crona

## Dane

Notowania pochodzą z Yahoo Finance, a do sprawdzania służy archiwum notowań GPW. Projekt jest prywatny,
edukacyjny i niekomercyjny. Na stronie pokazowej i na zrzutach ekranu ceny, spółki i wydarzenia są
wymyślone. Nic w projekcie nie jest poradą inwestycyjną.

## Współpraca z AI

Projekt powstał z pomocą asystenta AI (Claude, Anthropic). Podział pracy wyglądał tak:

| Autor | Asystent AI |
|---|---|
| kod potoku i testy (Python, SQL w Athenie) | wyjaśnianie pojęć i bibliotek na przykładach |
| postawienie i utrzymanie infrastruktury: EC2, Kafka, S3, Glue, Athena, IAM, cron | notatki projektowe z wariantami rozwiązań i instrukcje |
| wybór rozwiązań na każdym etapie | przegląd zmian w kodzie i przewidywanie wyników przed uruchomieniem |
| wdrożenia i kontrola biegów na serwerze | dokumentacja i komentarze w kodzie |
| | kod strony (HTML, CSS, JavaScript) według ustaleń autora |
