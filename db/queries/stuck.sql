-- Accepted more than 5 minutes ago and still not assessed. Expected: no rows.
-- "outbox" tells where it stopped: pending = relay, published = queue or worker.
SELECT d.id, d.reference, now() - d.created_at AS waiting,
       CASE WHEN o.published_at IS NULL THEN 'pending' ELSE 'published' END AS outbox
FROM declarations d
JOIN outbox o ON o.declaration_id = d.id
WHERE d.status = 'RECEIVED' AND d.created_at < now() - INTERVAL '5 minutes'
ORDER BY d.created_at;
