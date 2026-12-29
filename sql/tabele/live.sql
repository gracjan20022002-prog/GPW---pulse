-- ====================================================================================================
-- 📤 GPW Pulse · Table live: new prices
-- The current month, JSON files from Kafka. Saved by kafka_consumer.py, deleted by compaction.py.
-- ====================================================================================================
-- Partitions: spolka. After creating the table, add them with MSCK REPAIR TABLE live.
-- ====================================================================================================
CREATE EXTERNAL TABLE `live`(
  `spółka` string,
  `data` string,
  `cena` double)
PARTITIONED BY (
  `spolka` string)
ROW FORMAT SERDE
  'org.openx.data.jsonserde.JsonSerDe'
WITH SERDEPROPERTIES (
  'paths'='cena,data,sp\u00F3\u0142ka')
STORED AS INPUTFORMAT
  'org.apache.hadoop.mapred.TextInputFormat'
OUTPUTFORMAT
  'org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat'
LOCATION
  's3://gpw-tracker-bucket/live/'
TBLPROPERTIES (
  'classification'='json',
  'partition_filtering.enabled'='true')