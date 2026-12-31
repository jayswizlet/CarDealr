#!/usr/bin/env bash
# One-time setup: create the dashboard's read-only database role and save its connection string to
# .streamlit/secrets.toml, which git ignores. The generated password is never printed.
# Needs ADMIN_DATABASE_URL: the direct connection string of a user who can create roles.
# Rerunning gives the role a new password.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ADMIN_DATABASE_URL:?Set ADMIN_DATABASE_URL first}"
if [[ "$ADMIN_DATABASE_URL" == *-pooler.* ]]; then echo "Use the direct connection string, without '-pooler'" >&2; exit 1; fi
export ADMIN_DATABASE_URL
ROLE_PASSWORD=$(openssl rand -hex 24); export ROLE_PASSWORD

# psql runs inside the local container, so nothing needs installing.
docker exec -i -e ADMIN_DATABASE_URL -e ROLE_PASSWORD cardealr_db sh -c 'exec psql "$ADMIN_DATABASE_URL" -X -q -v ON_ERROR_STOP=1 --single-transaction' <<'SQL'
\set password `echo "$ROLE_PASSWORD"`
SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dashboard_reader') AS missing \gset
\if :missing
  CREATE ROLE dashboard_reader LOGIN;
\endif
ALTER ROLE dashboard_reader PASSWORD :'password' CONNECTION LIMIT 10;
-- The grants are what protect the data. These two are a second layer, and stop a slow query piling up.
ALTER ROLE dashboard_reader SET default_transaction_read_only = on;
ALTER ROLE dashboard_reader SET statement_timeout = '15s';
GRANT USAGE ON SCHEMA public TO dashboard_reader;
GRANT SELECT ON listings, price_history, api_usage, job_runs TO dashboard_reader;
SQL

umask 077
mkdir -p .streamlit
python3 - <<'PY'
import os
from urllib.parse import urlsplit
admin = urlsplit(os.environ["ADMIN_DATABASE_URL"])
host = admin.netloc.rsplit("@", 1)[1]
url = admin._replace(netloc=f"dashboard_reader:{os.environ['ROLE_PASSWORD']}@{host}").geturl()
with open(".streamlit/secrets.toml", "w") as f:
    f.write(f'DASHBOARD_DATABASE_URL = "{url}"\n')
PY
echo "Created dashboard_reader and saved its connection string to .streamlit/secrets.toml"
