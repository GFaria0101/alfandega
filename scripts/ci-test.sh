#!/usr/bin/env bash
# Lint and all tests, with a disposable PostgreSQL and RabbitMQ. Leaves reports/ for SonarQube and the CI server.
# Uses no bind mounts, so it also works from a container that only has the Docker socket.
set -euo pipefail
cd "$(dirname "$0")/.."

id=alfandega-test-$$
cleanup() {
  docker rm -fv "$id-db" "$id-mq" "$id-run" >/dev/null 2>&1 || true
  docker network rm "$id" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker build --quiet --target test --tag "$id" .
docker network create "$id" >/dev/null
docker run -d --name "$id-db" --network "$id" -e POSTGRES_PASSWORD=test postgres:17-alpine >/dev/null
# Not as root: the check below would create the Erlang cookie before the server does, and the server could not read it.
docker run -d --name "$id-mq" --network "$id" --user rabbitmq rabbitmq:4-management-alpine >/dev/null

ready=
for _ in $(seq 60); do
  docker exec "$id-db" pg_isready -q -h 127.0.0.1 -U postgres &&
    docker exec "$id-mq" rabbitmq-diagnostics -q check_port_connectivity >/dev/null 2>&1 && ready=yes && break
  sleep 1
done
if [[ -z $ready ]]; then
  echo "PostgreSQL or RabbitMQ did not start" >&2
  docker logs --tail 20 "$id-db" >&2
  docker logs --tail 20 "$id-mq" >&2
  exit 1
fi

docker create --name "$id-run" --network "$id" \
  -e DATABASE_URL="postgresql://postgres:test@$id-db/postgres" -e AMQP_URL="amqp://guest:guest@$id-mq/%2F" \
  "$id" sh -c 'mkdir -p reports && ruff check . && pytest -q -W ignore::DeprecationWarning \
    --junitxml=reports/junit.xml --cov --cov-report=term --cov-report=xml:reports/coverage.xml' >/dev/null
status=0
docker start -a "$id-run" || status=$?
mkdir -p reports
docker cp "$id-run:/srv/reports/." reports >/dev/null 2>&1 || true
docker rmi "$id" >/dev/null 2>&1 || true
exit $status
