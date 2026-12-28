<div align="center">

[Polski](README.md) · **English**

# GPW Pulse

**A daily data pipeline for companies listed on the Warsaw Stock Exchange (GPW):<br>
from raw prices, through a Kafka queue and a data lake on AWS, to a ranking, quality checks and a results website.**

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![Apache Kafka](https://img.shields.io/badge/Apache_Kafka-4.3-231F20?logo=apachekafka&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-EC2_·_S3_·_Glue_·_Athena-FF9900)
![pandas](https://img.shields.io/badge/pandas-3.0-150458?logo=pandas&logoColor=white)
![Parquet](https://img.shields.io/badge/Apache_Parquet-format-50ABF1?logo=apacheparquet&logoColor=white)
[![pytest](https://img.shields.io/github/actions/workflow/status/gracjan20022002-prog/GPW---pulse/testy.yml?branch=main&label=pytest&logo=pytest&logoColor=white)](https://github.com/gracjan20022002-prog/GPW---pulse/actions/workflows/testy.yml)

**[Open the demo website](https://gracjan20022002-prog.github.io/GPW---pulse/)** (its prices and companies are made up, the interface is in Polish)

[Architecture](#architecture) · [Design decisions](#design-decisions) · [Results website](#results-website) · [Getting started](#getting-started)

</div>

[![GPW Pulse demo website, start page with made-up data](grafiki/strona-start.png)](https://gracjan20022002-prog.github.io/GPW---pulse/)

## About the project

GPW Pulse is a data pipeline that runs in the AWS cloud. Every day after the session closes, it
downloads the prices of three companies from the Warsaw Stock Exchange: **Cyber_Folks**,
**Synektik** and **XTB**. The prices go through an Apache Kafka queue to a data lake on Amazon S3,
organised into bronze, silver and gold layers. From these layers, Athena and pandas calculate daily
price changes, the change over the whole period and the most volatile month of each company.

Most of the attention went into what happens when something goes wrong. The pipeline does not lose
data when the broker or a save fails, does not accept uncertain prices, and checks its own result
after every run. When something does not match, or the run does not happen at all, an email arrives.

| Area | Status (December 2026) | Evidence |
|---|---|---|
| Price history | since August 2023, over 840 sessions per company | number of rows in the gold files |
| Completeness | no missing sessions | every working day without prices is a stock exchange holiday |
| Agreement with the exchange | 250 prices checked, all exact to 0.01 PLN, including every session from 5 October to 23 December 2026 | comparison with the GPW price archive |
| Tests | 77 pytest tests, run on Linux after every `push` | [GitHub Actions results](https://github.com/gracjan20022002-prog/GPW---pulse/actions/workflows/testy.yml) |
| Pipeline code | 12 Python scripts, about 780 lines including descriptions | the `kod/` folder |

## Architecture

![GPW Pulse architecture: source, EC2 server with Kafka, Amazon S3 and Athena, monitoring and a local computer](grafiki/architektura-en.png)

**Data flow**

1. **Download.** The producer compares the response from Yahoo Finance with its local list of days
   already sent, and sends the new session to Kafka. It waits for the broker to confirm every message.
2. **Queue.** Kafka runs on an EC2 server in KRaft mode, as a systemd service. The consumer saves the
   messages to S3 as JSON and only then moves the offset.
3. **Silver.** A single Athena query joins the history from `bronze/` with the current month from
   `live/`. Then pandas fixes the types, checks the data and removes repeated days.
4. **Gold.** This layer calculates daily percentage changes, the change over the whole period and the
   most volatile full month of each company. The result goes back to S3, where Athena tables read it.
5. **Control.** The control script checks the run log and the dates in the gold tables, and sends the
   result to healthchecks.io.
6. **Website.** The script `data_stream.py` downloads the gold files from S3, checks them and prepares
   the data for the website.

## Data layers

![Bronze, silver and gold layers: files at each stage](grafiki/warstwy-en.png)

- **Bronze** holds raw prices in S3, in two forms. The folder `live/` keeps the prices since the last
  compaction: JSON files saved by the consumer, one per company from each run. The folder `bronze/`
  keeps the older history in Parquet, one file per company. Both are Athena tables, partitioned
  by company.
- **Silver** is a single file on the server, `clean_data.csv`: the result of `bronze UNION live` with
  corrected types and no repeated days. Its columns are `data`, `cena` and `spolka`
  (date, price and company).
- **Gold** is two files in S3, read by Athena tables. `dane_dzienne.csv` (daily data) adds the
  percentage change and the month, and `ranking.csv` has one row per company: its most volatile full
  month and the change over the whole period.
- **Used by** two scripts, and both work only with the gold layer. The control script reads the dates in Athena, and
  the website script downloads both files from S3.

## Design decisions

### Why Kafka for three messages a day

At this scale, one script writing straight to S3 would be enough, so Kafka is deliberately more than
the project needs. The goal was to go through the whole path of a typical pipeline: a producer,
a broker, a consumer, a consumer group and offsets, together with the failures that come with them.
There is also a practical benefit. Downloading and saving do not depend on each other, so when S3
refuses a save, the messages wait in the queue and the next run reads them. The cost is one more
service to maintain, and two of the six incidents described below are related to it.

### No session is lost silently

The producer marks a day as sent only after the broker confirms every message. The consumer has
automatic commits turned off and moves the offset only after a successful save to S3. In the worst
case, a failure at any point means that a day is repeated, not lost (*at-least-once*). The silver
layer removes the duplicates.

A duplicate with a different price is no longer a duplicate, it is an error in the data. In that case
Silver stops the pipeline and reports the company, the day and both prices, instead of choosing one
of them. The last good result stays in S3.

### Only reliable prices

Yahoo Finance gives a reliable closing price only for the day of the request. For earlier days it once
returned prices that were several days old, for a whole week and for the entire exchange. This is why the producer sends only the current session. It holds back the missing days,
describes them in the log and reports them as a failure. They are sent by hand, after a comparison
with the GPW archive. A time limit in the code, checked in the Europe/Warsaw time zone, also prevents
it from taking a price from a session that is still open. It works the same in summer and in winter,
although the server runs in UTC.

### Compaction that cannot delete history

Every run adds small JSON files to S3, and the more of them there are, the slower Athena reads them.
Compaction rewrites finished months to Parquet, one file per company, and deletes the source files.
Parquet is a compressed, column-based format that also stores data types. Three years of prices for
one company take about 10 KB in Parquet and about 38 KB in JSON. Before saving, the data goes through
the same checks as in Silver.

The biggest risk here is saving incomplete data: Athena once returned 405 rows instead of 2283,
without any error. So the script first downloads a copy of the previous version, compares the number
of rows for each company and stops if any are missing. Only a `404` response counts as a missing file.
Any other S3 error stops the script before anything is overwritten.

### Checks that also notice silence

The control script does not search the log for the word "error". It looks for proof that every step
succeeded. In the Athena tables it checks four things:
- there is a session for today on a working day;
- there are no dates from the future;
- all companies have the same number of days;
- no company is missing.

The result goes to healthchecks.io, which works like a *dead man's switch*. An alarm is also raised
when no report arrives at all, because the server is down or cron did not start.

This check covers dates, but not prices. Prices are checked by a second one that does not depend on
the server: a scheduled task in the cloud, in which an AI agent (Claude) counts the sessions in the
gold files from Monday to Friday and compares the latest prices with the GPW archive. It has read-only
access and does not change anything. The result arrives as a phone notification, also when everything
is correct. No notification therefore means that the check did not take place.

### Numbers written down before the run

Runs and changes have a result predicted in advance: the line number in the log, the number of rows,
the Kafka offset, and even the size of a file in S3. A difference means that something changed that
nobody expected. Prices are also compared with the GPW price archive, not with third-party websites.

## Incidents and lessons

| What happened | Lesson |
|---|---|
| The file with the producer's memory was kept in the repository. A git operation on the server replaced it, and three years of history went to Kafka for the second time. | The state of a machine does not belong in the repository. |
| The producer marked days as sent before the broker confirmed them, so when the broker was down, days disappeared without a trace. | Mark something as done only after it is confirmed. |
| By default, kafka-python committed the offset every 5 seconds, before the data reached S3. A live test revealed it. | The default behaviour of a library has to be checked in its code. |
| The compaction guard treated every S3 refusal as a new company and compared the data with zero, so it let everything through. | Catch only the error that there is a plan for. |
| Three identical prices in the middle of the week looked like a bug in the code. Yahoo had returned the closing price from the previous Friday. | Check a strange number in the source first. |
| The `bronze` table in Athena was defined as text, although its files had been in Parquet for months. The data was read correctly only because the partitions had the right format. | To check a table definition, create the table from it again. |

## Tech stack

- **Languages:** Python 3.14 with pandas, requests, kafka-python, boto3 and pyathena; SQL in Athena
- **Queue:** Apache Kafka 4.3 in KRaft mode, as a systemd service
- **Cloud:** AWS EC2 (Amazon Linux 2023), S3, Glue Data Catalog, Athena, IAM
- **Formats:** JSON, Parquet, CSV
- **Schedule:** cron in the Europe/Warsaw time zone
- **Monitoring:** healthchecks.io
- **Tests:** pytest, run automatically by GitHub Actions
- **Website:** HTML, CSS and JavaScript; charts in SVG, 3D background in three.js; demo version on GitHub Pages

## Results website

The website is the last part of the pipeline and shows its result in a readable form. It has five tabs
and two versions:
- **with real prices:** takes prices and the ranking only from the gold files and works locally, opened
  straight from the disk;
- **demo, [available online](https://gracjan20022002-prog.github.io/GPW---pulse/):** the same website
  file, but the prices, companies and events are made up.

Sharing GPW prices requires a licence agreement, even when the data is delayed and access to it is
free. This is why only the demo version is public, and all screenshots come from it. The interface of
the website is in Polish.

### Start

The start page shows what the last session changed. At the top there are prices and changes from the
previous day. Below them are company cards with a chart of the last months, and a three-dimensional
grid with price lines moving across it. At the bottom there is a term of the day from the glossary.

![The whole start page: last session, prices, three-dimensional price grid, term of the day](grafiki/strona-start-cala.png)

### Charts (Wykresy)

The full history since August 2023, with a choice of companies and period, in PLN or in percent. The
chart can also show company events, a 20-session average and the change between two selected days.
Below the chart there are statistics for the selected period, a month-by-month map of changes and the
ranking calculated in the gold layer.

![Charts tab: prices of three companies from the last six months with events marked](grafiki/strona-wykresy.png)

### Calendar (Kalendarz)

Financial reports, general meetings, dividends and days without a session, from August 2023 to the
dates announced for 2027. It helps to check whether a report is behind a jump in the price. Real events
are entered by hand and do not go through the pipeline. In the demo version a script creates them.

![Calendar tab: upcoming events and a month with company reports and a day without a session](grafiki/strona-kalendarz.png)

### Glossary (Słownik)

76 stock market terms in seven categories, with a search box and links between entries. It makes the
website useful also for people who do not know terms such as market capitalisation or P/E.

![Glossary tab: list of entries with categories and the card of a selected term](grafiki/strona-slownik.png)

### Project (Projekt)

The path of the data step by step, from Yahoo Finance to the website. Each step has a card with
a description, the tool, the place where it runs and what happens when it fails. Below are the data
layers, the tools and the limitations.

### Where the website gets its data

The script `data_stream.py`, which prepares the data, first checks the gold files. It looks for
a missing company, an empty price, a repeated day, a date from the future and fewer sessions than
before. If there is a problem, it leaves the previous version in place, because an old website is
better than a wrong one.

The data for the demo version comes from `page_random_data.py`. The script draws random prices of three
fictional companies for real session days, and then passes them through the same functions that
calculate the changes and the ranking of the real companies. After every change in the code, and also
every day from Monday to Friday, GitHub Actions runs the tests, creates this data and publishes the
website. If a test fails, the previous version stays online.

## Repository structure

```
├── .github/workflows/       testy.yml: tests after every push, strona.yml: publishing the demo website
├── kod/                     code
│   ├── data_ingestion.py    producer: Yahoo Finance → Kafka
│   ├── session.py           session time limit, splitting days into sent and held back
│   ├── kafka_consumer.py    consumer: Kafka → S3 live/
│   ├── silver.py            Athena (bronze + live) → clean data
│   ├── gold.py              changes and ranking → S3 gold/
│   ├── control.py           check after the run, report to healthchecks.io
│   ├── path.py              date check in the Athena tables
│   ├── compaction.py        live/ → bronze/ (Parquet), with a guard
│   ├── data_stream.py       website data from the gold files
│   ├── page_random_data.py  made-up data for the demo website
│   ├── wykresy.py           price chart from Athena
│   ├── ranking.py           ranking chart from Athena
│   ├── config.py            companies, bucket, region, database
│   ├── test_*.py            tests
│   └── dane_testowe/        a real part of the log for testing the control script
├── sql/                     Athena table definitions and check queries
├── serwer/                  example crontab and the Kafka service file from EC2
├── strona/                  index.html, the results website
├── grafiki/                 diagrams and screenshots for the README, SVG sources in zrodla/
├── docs/                    technical description (in Polish): failures, manual work, server setup
├── requirements-lokalny.txt packages for a local computer
└── requirements-ec2.txt     packages for the server
```

Names of folders, functions and columns are in Polish. Descriptions and comments in the code are in
English.

The producer's memory, the run log and intermediate files stay on the machines and are not added to
the repository.

## Getting started

**Running the tests locally** (Windows, PowerShell). They do not need access to AWS:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-lokalny.txt
pytest kod/ -v
```

**The full pipeline** needs an AWS account (S3, Glue, Athena) and a server with Kafka:
- Amazon Linux 2023 and Python 3.14 in a separate environment with packages from `requirements-ec2.txt`;
- Kafka running as a systemd service (`serwer/kafka.service`);
- Athena tables created from the files in `sql/tabele/`;
- three cron entries (`serwer/crontab.przyklad`), which run the producer with the consumer, then the
  silver and gold layers, and then the control script;
- configuration in environment variables: the broker address `KAFKA_BOOTSTRAP`, sending the result to S3
  `GOLD_DO_S3`, and the address for reports `STROZ_URL`. The last one is secret and is not in the
  repository.

Server configuration, behaviour during failures and manual work are covered in the
[technical description](docs/opis-techniczny.md) (in Polish).

## Limitations

- One data source, the unofficial Yahoo Finance API, with no backup.
- A wrong price with a correct date does not stop the pipeline. Only the comparison with the GPW archive
  detects it, after the run.
- The control script does not know the stock exchange calendar, so a holiday on a working day causes
  a false alarm.
- A day that did not arrive on time does not come back on its own. It has to be sent by hand.
- Compaction and refreshing the website with real data are started by hand.
- Adding a company takes a few manual steps, including a new partition in Athena.

## Roadmap

- [x] daily pipeline on EC2: Yahoo Finance → Kafka → S3
- [x] bronze, silver and gold layers and Athena tables
- [x] compaction to Parquet with a row count guard
- [x] check after every run and external monitoring
- [x] tests and the results website (locally)
- [x] tests run automatically after every change (GitHub Actions)
- [x] demo website online, with made-up data
- [x] daily price comparison with the GPW archive in the cloud
- [ ] real prices on the public website, once the data licence is settled
- [ ] GPW session calendar in the control script
- [ ] sending missing days with prices from the GPW archive
- [ ] an orchestrator instead of cron

## Data

The prices come from Yahoo Finance, and the GPW price archive is used to verify them. The project is
private, educational and non-commercial. On the demo website and in the screenshots, the prices,
companies and events are made up. Nothing in this project is investment advice.

## Working with AI

The project was built with the help of an AI assistant (Claude, Anthropic). The work was divided as
follows:

| Author | AI assistant |
|---|---|
| pipeline code and tests (Python, SQL in Athena) | explaining concepts and libraries with examples |
| setting up and maintaining the infrastructure: EC2, Kafka, S3, Glue, Athena, IAM, cron | design notes with possible solutions, and instructions |
| choosing the solution at every stage | reviewing code changes and predicting results before a run |
| deployments and checking the runs on the server | documentation and comments in the code |
| | website code (HTML, CSS, JavaScript) based on the author's decisions |
