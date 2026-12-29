-- Hold rate per origin country, for countries with at least 5 declarations.
SELECT origin_country, count(*) AS declarations,
       round(100.0 * count(*) FILTER (WHERE channel <> 'GREEN') / count(*), 1) AS inspected_pct,
       sum(value_cents) / 100.0 AS value_eur,
       rank() OVER (ORDER BY sum(value_cents) DESC) AS value_rank
FROM declarations
WHERE assessed_at IS NOT NULL
GROUP BY origin_country
HAVING count(*) >= 5
ORDER BY value_rank;
