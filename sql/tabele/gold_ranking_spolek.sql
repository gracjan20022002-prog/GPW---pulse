-- ====================================================================================================
-- 🥇 GPW Pulse · Table gold_ranking_spolek: company ranking
-- One row per company: its most volatile full month and the price change over the whole period.
-- ====================================================================================================
-- Columns are matched by position, not by name. Two of them have different names in the CSV file from
-- gold.py: pierwsza_cena and ostatnia_cena.
-- ====================================================================================================
CREATE EXTERNAL TABLE `gold_ranking_spolek`(
  `spolka` string,
  `miesiac` string,
  `odchylenie_standardowe` double,
  `dni` int,
  `pierwotna_cena` double,
  `aktualna_cena` double,
  `zmiana_caly_okres` double)
ROW FORMAT DELIMITED
  FIELDS TERMINATED BY ','
STORED AS INPUTFORMAT
  'org.apache.hadoop.mapred.TextInputFormat'
OUTPUTFORMAT
  'org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat'
LOCATION
  's3://gpw-tracker-bucket/gold/ranking/'
TBLPROPERTIES (
  'skip.header.line.count'='1')