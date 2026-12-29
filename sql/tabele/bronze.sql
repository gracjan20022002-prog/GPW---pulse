-- ====================================================================================================
-- 🥉 GPW Pulse · Table bronze: price history
-- Finished months, one Parquet file per company. The files are saved by compaction.py.
-- ====================================================================================================
-- Partitions: spolka. After creating the table, add them with MSCK REPAIR TABLE bronze.
-- ====================================================================================================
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