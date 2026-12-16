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