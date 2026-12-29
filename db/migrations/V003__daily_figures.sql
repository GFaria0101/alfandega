CREATE VIEW daily_figures AS
WITH per_day AS (
    SELECT (created_at AT TIME ZONE 'UTC')::date                AS day,
           count(*)                                              AS declarations,
           count(*) FILTER (WHERE status = 'HELD')               AS held,
           sum(value_cents)::bigint                              AS value_cents,
           coalesce(sum(duty_cents + vat_cents), 0)::bigint      AS taxes_cents
    FROM declarations
    GROUP BY 1
)
SELECT day, declarations, held, value_cents, taxes_cents,
       -- RANGE, not ROWS: days without declarations still count as days.
       sum(taxes_cents) OVER (
           ORDER BY day RANGE BETWEEN INTERVAL '6 days' PRECEDING AND CURRENT ROW
       )::bigint AS taxes_7d_cents
FROM per_day;
