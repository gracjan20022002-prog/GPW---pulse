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