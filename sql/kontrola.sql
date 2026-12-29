-- ====================================================================================================
-- 🛡️ GPW Pulse · Data Checks in Athena
-- Four queries for checking the tables by hand. Run each one separately. They only read data.
-- ====================================================================================================
-- 1. Days per company: every company has the same number of days and no duplicates.
-- 2. Two prices: no day has different prices in bronze and live.
-- 3. Gaps: no company is missing on any day.
-- 4. Files in live: what is waiting for compaction.
-- ====================================================================================================
-- 1. Days per company. Good: wiersze = dni, the same for every company.
SELECT
  spolka,
  COUNT(*) AS wiersze,
  COUNT(DISTINCT data) AS dni,
  MIN(data) AS od,
  MAX(data) AS ostatni
FROM gold_dane_dzienne
GROUP BY spolka
ORDER BY spolka;

-- 2. Days with two different prices in bronze and live. Good: zero rows.
SELECT
  spolka,
  substr(data, 1, 10) AS dzien,
  COUNT(DISTINCT cena) AS ile_cen
FROM (
  SELECT spolka, data, cena FROM bronze
  UNION ALL
  SELECT spolka, data, cena FROM live
)
GROUP BY spolka, substr(data, 1, 10)
HAVING COUNT(DISTINCT cena) > 1;

-- 3. Days when a company is missing. Good: zero rows.
SELECT
  data,
  COUNT(DISTINCT spolka) AS ile
FROM gold_dane_dzienne
GROUP BY data
HAVING COUNT(DISTINCT spolka) < 3;

-- 4. Files in live, from the oldest.
SELECT
  "$path" AS plik,
  MAX(data) AS ostatni
FROM live
GROUP BY "$path"
ORDER BY ostatni;
