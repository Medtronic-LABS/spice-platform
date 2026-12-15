#!/bin/sh
# One-shot, idempotent. Creates the read-only role the engine reads the FHIR database with, the database it writes the
# flat tables to, and the database Metabase keeps its own settings in. Runs as the database super user.
set -eu
psql -v ON_ERROR_STOP=1 -v ropw="$REPORTS_RO_PASSWORD" -d postgres <<'SQL'
SELECT format('CREATE ROLE reports_ro LOGIN PASSWORD %L', :'ropw')
  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'reports_ro') \gexec
SELECT format('ALTER ROLE reports_ro PASSWORD %L', :'ropw') \gexec
ALTER ROLE reports_ro SET default_transaction_read_only = on;
SELECT format('CREATE DATABASE %I', d) FROM (VALUES ('reports_db'), ('metabase_db')) AS t(d)
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = t.d) \gexec
SQL
psql -v ON_ERROR_STOP=1 -d fhir_db <<'SQL'
GRANT CONNECT ON DATABASE fhir_db TO reports_ro;
GRANT USAGE ON SCHEMA public TO reports_ro;
-- The tables the engine reads. The last one exists only in older FHIR server layouts.
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['hfj_resource', 'hfj_res_ver', 'hfj_res_tag', 'hfj_tag_def', 'hfj_forced_id'] LOOP
    IF to_regclass('public.' || t) IS NOT NULL THEN
      EXECUTE format('GRANT SELECT ON public.%I TO reports_ro', t);
    END IF;
  END LOOP;
END $$;
SQL
echo "reports databases and read-only role are ready"
