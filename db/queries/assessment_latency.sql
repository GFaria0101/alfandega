-- Time from acceptance to assessment, last 24 hours, per hour.
SELECT date_trunc('hour', created_at) AS hour,
       count(*) AS assessed,
       round(percentile_cont(0.50) WITHIN GROUP (ORDER BY extract(epoch FROM assessed_at - created_at))::numeric, 3) AS p50_s,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY extract(epoch FROM assessed_at - created_at))::numeric, 3) AS p95_s,
       max(assessed_at - created_at) AS slowest
FROM declarations
WHERE assessed_at IS NOT NULL AND created_at > now() - INTERVAL '24 hours'
GROUP BY 1
ORDER BY 1 DESC;
