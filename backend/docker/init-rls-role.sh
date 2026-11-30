#!/usr/bin/env bash
set -euo pipefail

# Idempotent PostgreSQL initialization script for NexLab RLS runtime role.
# Creates the non-superuser, non-bypass-RLS application role and grants
# least-privilege DML permissions on the `public` schema.

POSTGRES_APP_USER="${POSTGRES_APP_USER:-nexlab_app}"

if [[ -z "${POSTGRES_APP_PASSWORD:-}" ]]; then
    echo "ERROR: POSTGRES_APP_PASSWORD must be set and non-empty." >&2
    exit 1
fi
if [[ "${POSTGRES_APP_USER}" == "${POSTGRES_USER:-}" ]]; then
    echo "ERROR: POSTGRES_APP_USER must differ from superuser POSTGRES_USER." >&2
    exit 1
fi
if [[ -n "${POSTGRES_PASSWORD:-}" && "${POSTGRES_APP_PASSWORD}" == "${POSTGRES_PASSWORD}" ]]; then
    echo "ERROR: POSTGRES_APP_PASSWORD must differ from superuser POSTGRES_PASSWORD." >&2
    exit 1
fi

psql -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    -v app_user="$POSTGRES_APP_USER" \
    -v app_password="$POSTGRES_APP_PASSWORD" <<'EOSQL'
SELECT format(
    'CREATE ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L',
    :'app_user',
    :'app_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user')
\gexec

SELECT format(
    'ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L',
    :'app_user',
    :'app_password'
)
\gexec

-- Allow connecting to the current database and using the public schema.
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'app_user')
\gexec

SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'app_user')
\gexec

SELECT format('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO %I', :'app_user')
\gexec

SELECT format('GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO %I', :'app_user')
\gexec

-- Ensure future tables/sequences created by migrations inherit these grants.
SELECT format('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I', :'app_user')
\gexec

SELECT format('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO %I', :'app_user')
\gexec
EOSQL
