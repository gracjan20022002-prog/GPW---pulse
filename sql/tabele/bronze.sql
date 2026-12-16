CREATE EXTERNAL TABLE `bronze`(
  `data` string,
  `cena` double)
PARTITIONED BY (
  `spolka` string)
STORED AS PARQUET
LOCATION
  's3://gpw-tracker-bucket/bronze/'
TBLPROPERTIES (
  'classification'='parquet')