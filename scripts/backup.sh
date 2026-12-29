#!/usr/bin/env bash
# Back up the database and prove that the backup restores.
#   backup.sh [output directory]
# Needs DATABASE_URL and the PostgreSQL client tools. With BACKUP_BUCKET set, also uploads to S3.
set -euo pipefail

: "${DATABASE_URL:?set DATABASE_URL}"
output=${1:-.}
stamp=$(date -u +%Y%m%dT%H%M%SZ)
file=$output/alfandega-$stamp.dump
check=restore_check_${stamp,,}

# Exact row counts of every table, one "table count" per line. $2 may import a snapshot.
counts() {
  local tables query
  tables=$(psql "$1" -XAtc "SELECT quote_ident(tablename) FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
  query=$(while read -r table; do echo "SELECT '$table', count(*) FROM $table"; done <<<"$tables" |
    paste -sd'|' | sed 's/|/ UNION ALL /g')
  psql "$1" -XAtq -F ' ' -v ON_ERROR_STOP=1 <<<"BEGIN ISOLATION LEVEL REPEATABLE READ; ${2:-} $query; COMMIT;" | sort
}

cleanup() {
  psql "$DATABASE_URL" -Xqc "DROP DATABASE IF EXISTS $check" || true
  [[ -n ${holder:-} ]] && kill "$holder" 2>/dev/null
  return 0
}
trap cleanup EXIT

# Dump and count from the same snapshot, so writes during the backup do not look like data loss.
coproc SNAPSHOT { psql "$DATABASE_URL" -XAtq; }
holder=$SNAPSHOT_PID
echo "BEGIN ISOLATION LEVEL REPEATABLE READ; SELECT pg_export_snapshot();" >&"${SNAPSHOT[1]}"
read -r -t 10 snapshot <&"${SNAPSHOT[0]}"

pg_dump "$DATABASE_URL" --format=custom --no-owner --snapshot="$snapshot" --file="$file"
expected=$(counts "$DATABASE_URL" "SET TRANSACTION SNAPSHOT '$snapshot';")

psql "$DATABASE_URL" -Xqc "CREATE DATABASE $check"
base=${DATABASE_URL%%\?*}
query=${DATABASE_URL#"$base"}
restored="${base%/*}/$check$query"
pg_restore --dbname="$restored" --no-owner --exit-on-error "$file"

if [[ "$expected" != "$(counts "$restored")" ]]; then
  echo "restored data differs from the source" >&2
  exit 1
fi
(cd "$output" && sha256sum "$(basename "$file")" >"$(basename "$file").sha256")
echo "verified $file ($(wc -l <<<"$expected") tables, $(awk '{n += $2} END {print n}' <<<"$expected") rows)"

if [[ -n ${BACKUP_BUCKET:-} ]]; then
  aws s3 cp "$file" "s3://$BACKUP_BUCKET/" --only-show-errors
  aws s3 cp "$file.sha256" "s3://$BACKUP_BUCKET/" --only-show-errors
  echo "uploaded to $BACKUP_BUCKET"
fi
