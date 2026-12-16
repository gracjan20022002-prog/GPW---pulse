-- 1. Dni na spółkę. Dobrze: wiersze = dni, tyle samo dla każdej spółki.
SELECT
  spolka,
  COUNT(*) AS wiersze,
  COUNT(DISTINCT data) AS dni,
  MIN(data) AS od,
  MAX(data) AS ostatni
FROM gold_dane_dzienne
GROUP BY spolka
ORDER BY spolka;

-- 2. Dni z dwiema różnymi cenami w bronze i live. Dobrze: zero wierszy.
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

-- 3. Dni, w których brakuje którejś spółki. Dobrze: zero wierszy.
SELECT
  data,
  COUNT(DISTINCT spolka) AS ile
FROM gold_dane_dzienne
GROUP BY data
HAVING COUNT(DISTINCT spolka) < 3;

-- 4. Pliki w live, od najstarszego.
SELECT
  "$path" AS plik,
  MAX(data) AS ostatni
FROM live
GROUP BY "$path"
ORDER BY ostatni;
