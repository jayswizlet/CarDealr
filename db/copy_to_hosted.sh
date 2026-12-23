#!/usr/bin/env bash
# One-time setup: create the tables in the hosted database and copy the local Docker data into it.
# Reads JOB_DATABASE_URL from the environment or backend/.env. Includes this month's API call count.
# All or nothing, and refuses to touch a database that already has listings.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -z "${JOB_DATABASE_URL:-}" && -f backend/.env ]]; then
  JOB_DATABASE_URL=$(sed -nE "s/^JOB_DATABASE_URL[[:space:]]*=[[:space:]]*[\"']?([^\"'[:space:]]+).*/\1/p" backend/.env | tail -1)
fi
if [[ -z "${JOB_DATABASE_URL:-}" ]]; then echo "JOB_DATABASE_URL is not set" >&2; exit 1; fi
if [[ "$JOB_DATABASE_URL" == *-pooler.* ]]; then
  echo "Use the direct connection string: turn off 'Connection pooling' in Neon" >&2; exit 1
fi
export JOB_DATABASE_URL

# The Postgres tools run inside the local container, so nothing needs installing.
hosted() { docker exec -i -e JOB_DATABASE_URL cardealr_db sh -c 'exec psql "$JOB_DATABASE_URL" -X -q -v ON_ERROR_STOP=1 "$@"' psql "$@"; }

if [[ $(hosted -Atc "SELECT to_regclass('public.listings') IS NOT NULL") == t && $(hosted -Atc "SELECT EXISTS (SELECT FROM listings)") == t ]]; then
  echo "That database already has listings. Nothing was changed." >&2; exit 1
fi

{
  cat db/schema.sql
  docker exec cardealr_db pg_dump -U postgres -d cardealr --data-only --no-owner \
    -t listings -t price_history -t api_usage -t job_runs
} | hosted --single-transaction >/dev/null

hosted -c "SELECT (SELECT count(*) FROM listings) AS cars, (SELECT count(*) FROM price_history) AS prices,
                  (SELECT sum(calls) FROM api_usage) AS api_calls"
