# Runbooks

One per Datadog monitor. The commands are for the lab; in another cluster, use `kubectl` directly.

## dead-letters

**A message could not be processed.** Its declaration stays `RECEIVED` until someone acts.

1. Read the reason: `docker compose logs worker | grep dead-letter`
2. List the messages: `docker compose exec worker python -m alfandega.dlq list`
3. Fix the cause. Replaying first only brings the messages back.
4. Send them again: `docker compose exec worker python -m alfandega.dlq replay`. Repeating is safe.

## outbox-stalled

**Declarations are accepted but do not reach the queue.** Nothing is lost.

1. Is the relay running? `./lab tools kubectl get pods -n alfandega -l app=relay`
2. What does it say? `./lab tools kubectl logs -n alfandega deploy/relay --tail 20`
   - `CERTIFICATE_VERIFY_FAILED`: run `./lab certs`. The certificate may have expired.
   - Connection refused: look at RabbitMQ, including free disk space and its memory alarm.
3. When RabbitMQ returns, the relay reconnects by itself and publishes the backlog in order.

No data at all is also reported here, because the relay is what measures the outbox.

## queue-growing

**Declarations wait too long for a worker.**

1. Are the workers connected? Look for `worker connected` in their logs.
2. Where is the time spent? Run [`db/queries/assessment_latency.sql`](../db/queries/assessment_latency.sql).
3. If they are healthy and only slow, raise `worker.replicas` in the config repository. Workers can run in parallel.
4. Afterwards, [`db/queries/stuck.sql`](../db/queries/stuck.sql) must return no rows.

## api-errors

**More than 2% of the requests fail.**

1. Compare the `version` tags. If only the canary fails, go back to the stable version as in step 3.
2. HTTP 503 from every version means that the database is unreachable: `/readyz` confirms it.
3. If it started with a promotion, go back: `./lab deploy <previous version>`. The commit message of the promotion
   has the previous version. Reverting that commit is not enough: it would only bring back the canary. Migrations are not undone, which is why they must work with the previous version.
