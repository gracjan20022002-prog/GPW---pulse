-- ====================================================================================================
-- 🥇 GPW Pulse · Table gold_dane_dzienne: prices and daily changes
-- One row per company and session. Reads the CSV file that gold.py sends to S3.
-- ====================================================================================================
-- Columns are matched by position, not by name. If the columns in gold.py change, change this table too.
-- ====================================================================================================
CREATE EXTERNAL TABLE `gold_dane_dzienne`(
  `data` string,
  `cena` double,
  `spolka` string,
  `zmiana_proc` double,
  `miesiac` string)
ROW FORMAT DELIMITED
  FIELDS TERMINATED BY ','
STORED AS INPUTFORMAT
  'org.apache.hadoop.mapred.TextInputFormat'
OUTPUTFORMAT
  'org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat'
LOCATION
  's3://gpw-tracker-bucket/gold/dane_dzienne/'
TBLPROPERTIES (
  'skip.header.line.count'='1')