#!/usr/bin/env bash
# Opt-in seed sets: the rows a new install needs beyond what the backend starts on (roles, API permissions, menus,
# workflows, form metadata, medical lookups), split into a country-independent reference set and one set per programme.
#
#   scripts/seed.sh load reference [bangladesh] [africa] [sierra-leone]   apply seed/<set>.sql to the running stack
#   scripts/seed.sh generate                                              rebuild seed/*.sql from the user-service migrations
#
# Nothing here runs on start-up or from a migration: a stack with no seed still boots and logs in. Load a set once, on a
# database that has not had it yet (a repeat is harmless: existing rows are skipped). `reference` goes first; the programme sets can
# follow in any order.
#
# Role names are hard-coded in the services, so a role belongs to the programme whose code paths use it. The lists below
# say which. Whatever is in none of them is generic and stays in `reference`. `generate` fails if a role name used in an API
# permission is in no list and has no role row, so nothing is dropped by accident.
# `generate` needs the sibling spice-user-service checkout and Docker (a throwaway Postgres and the Flyway image); it is for
# maintainers, after a migration arrives from UHIS.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
seed="${root}/seed"
migrations="${root}/../spice-user-service/user-service/src/main/resources/db/migration"

sets_available="reference bangladesh africa sierra-leone"
# Bangladesh programme roles.
bd_roles="'SHASTIYA_KORMI','AREA_MANAGER','DIVISIONAL_MANAGER','PO','FO','CHCP','HE','HO','TECHNICAL_TELECOUNSELOR','NON_TECHNICAL_TELECOUNSELOR','MIGRATION_IMPERSONATOR'"
# The cadres of the original SPICE Africa platform (the first migration). Their permissions and screens differ from the later roles.
africa_roles="'HRIO','HEALTH_COACH','HEALTH_SCREENER','COUNSELOR','LAB_TECHNICIAN','NUTRITIONIST','PHARMACIST','PHYSICIAN_PRESCRIBER','PROVIDER','RED_RISK_USER','COMMUNITY_HEALTH_PROMOTER','COMMUNITY_HEALTH_ASSISTANT'"
# Sierra Leone names. They have permission rows (and one menu) but no role row in these migrations, so the set cannot create the roles.
sl_roles="'PEER_SUPERVISOR','MID_WIFE','SRN','MCHA','SECHN','LAB_ASSISTANT','CHA'"
# Roles the baseline creates, and reporting role names the code knows without a role row. Both stay in the reference permissions.
kept_names="'SUPER_USER','JOB_USER','FACILITY_REPORT_ADMIN','HF4_REPORT_USER','REPORT_SUPER_ADMIN'"
# Country-bound tables, which only the Bangladesh set fills (there is no neutral country yet).
bd_tables=(country country_role country_classification country_customization designation health_facility_type user_terms_and_conditions organization)

mode="${1:-}"

if [[ "${mode}" == "load" ]]; then
  shift
  [[ $# -gt 0 ]] || { echo "usage: $0 load reference [bangladesh] [africa] [sierra-leone]" >&2; exit 2; }
  for s in "$@"; do [[ " ${sets_available} " == *" ${s} "* ]] || { echo "unknown set: ${s}" >&2; exit 2; }; done
  # shellcheck source=/dev/null
  [[ -f "${root}/.env" ]] && set -a && . "${root}/.env" && set +a
  for s in "$@"; do
    echo "loading ${s}"
    docker compose -f "${root}/compose.yaml" exec -T postgres \
      psql -U "${DATABASE_USERNAME:-spice}" -d "${DATABASE_NAME:-uhis_db}" -v ON_ERROR_STOP=1 -q -1 <"${seed}/${s}.sql" >/dev/null
  done
  echo "done. Sign out and in again so the new roles and menus are picked up."
  exit 0
fi

[[ "${mode}" == "generate" ]] || { echo "usage: $0 load <set>... | generate" >&2; exit 2; }
[[ -d "${migrations}" ]] || { echo "spice-user-service is not next to spice-platform (scripts/clone-all.sh)." >&2; exit 1; }

pg="seed-pg-$$"
cleanup() { docker rm -f "${pg}" "${pg}-fw" >/dev/null 2>&1 || true; }
trap cleanup EXIT
psql_() { docker exec -i "${pg}" psql -U postgres -v ON_ERROR_STOP=1 -q -At "$@"; }
# Data-only dump with column names (the permission table has no id here), without Flyway's table, psql-only lines, and
# the search_path reset (it would leak into the session).
dump() {
  local db="$1"; shift
  docker exec "${pg}" pg_dump -U postgres -d "${db}" --data-only --no-owner --no-privileges --column-inserts --rows-per-insert=200 \
    --exclude-table=flyway_schema_history --exclude-table='*_backup' --on-conflict-do-nothing "$@" \
    | grep -v -E '^\\(un)?restrict ' | grep -v -E "^SELECT pg_catalog.set_config\('search_path'" \
    | grep -v -E '^-- Dumped (from|by)' | grep -v -E '^SET transaction_timeout'
}

# A migration that arrives after the baseline may already have created a role or menu row, under an id the dump does not use.
# These deletes clear those rows (same name, other id) so the dump's rows load; they assume the set is loaded on a fresh install.
clear_rows() {
  psql_ -d "$1" -c "
    SELECT format('DELETE FROM public.role WHERE name = %L AND id <> %s;', name, id) FROM role ORDER BY id"
  psql_ -d "$1" -c "
    SELECT format('DELETE FROM public.menu WHERE role_name = %L AND country_id IS NOT DISTINCT FROM %s AND id <> %s;',
                  role_name, coalesce(country_id::text, 'NULL'), id) FROM menu ORDER BY id"
}
# Permission rows as upserts on (api, service_name, method) that merge role lists, so any load order and any earlier migration works.
# $1 database, $2 role names to keep (SQL list; all when empty).
perm_upserts() {
  local keep="${2:-}" roles="roles" where="type <> 'OPEN_URI'"
  if [[ -n "${keep}" ]]; then
    roles="ARRAY(SELECT r FROM unnest(roles) r WHERE r IN (${keep}))"; where="${where} AND roles && ARRAY[${keep}]::varchar[]"
  fi
  psql_ -d "$1" -c "
    SELECT format('INSERT INTO public.api_role_permission (method, api, roles, type, service_name, created_by, updated_by) VALUES (%L, %L, %L, %L, %L, 1, 1) ON CONFLICT (api, service_name, method) DO UPDATE SET roles = ARRAY(SELECT DISTINCT r FROM unnest(public.api_role_permission.roles || EXCLUDED.roles) r ORDER BY r);',
                  method, api, (${roles})::text, type, service_name)
    FROM api_role_permission WHERE ${where} ORDER BY service_name, api, method"
}

docker run -d --name "${pg}" -e POSTGRES_PASSWORD=pw "${PG_IMAGE:-postgres:18-alpine}" >/dev/null
until docker exec "${pg}" pg_isready -U postgres >/dev/null 2>&1; do sleep 1; done
sleep 2
psql_ -c "CREATE DATABASE migrated" >/dev/null
docker create --name "${pg}-fw" --network "container:${pg}" flyway/flyway:11 \
  -url=jdbc:postgresql://localhost:5432/migrated -user=postgres -password=pw -outOfOrder=true -validateOnMigrate=false migrate >/dev/null
docker cp "${migrations}/." "${pg}-fw:/flyway/sql/"
docker start -a "${pg}-fw" 2>&1 | grep -E "Successfully applied|ERROR" || true

# Replica mode lets the clean-up delete in any order; loading into a real database checks the foreign keys.
psql_ -d migrated <<SQL
SET session_replication_role = replica;
-- What every install gets anyway (baseline): the two system roles and the open URIs. The first-run installer makes the accounts.
DELETE FROM user_role; DELETE FROM user_organization; DELETE FROM "user";
DELETE FROM role WHERE name IN ('SUPER_USER', 'JOB_USER');
DELETE FROM api_role_permission WHERE type = 'OPEN_URI';
-- The Region Admin and Nurse menus exist only for country 1, but they are the generic admin and nurse menus (no programme
-- terms in them). Add a no-country copy, which is what a country without its own menu falls back to.
INSERT INTO menu (role_name, menu, meta, meta_forms, json_display_values, created_by, updated_by, created_at, updated_at, is_active, is_deleted, country_id, app_types)
  SELECT role_name, menu, meta, meta_forms, json_display_values, created_by, updated_by, created_at, updated_at, is_active, is_deleted, NULL, app_types
  FROM menu WHERE role_name IN ('REGION_ADMIN', 'NURSE') AND country_id IS NOT NULL;
-- Rows that took their dates from the migration run get a fixed one, so generating twice gives the same files.
DO \$\$
DECLARE r record; started timestamptz := (SELECT min(installed_on) - interval '1 minute' FROM flyway_schema_history);
BEGIN
  FOR r IN SELECT c.table_name, c.column_name FROM information_schema.columns c JOIN information_schema.tables t USING (table_schema, table_name)
           WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE' AND c.column_name IN ('created_at', 'updated_at')
             AND c.data_type LIKE 'timestamp%' AND c.table_name <> 'flyway_schema_history' LOOP
    EXECUTE format('UPDATE public.%I SET %I = %L WHERE %I >= %L', r.table_name, r.column_name, '2026-11-05 00:00:00+00', r.column_name, started);
  END LOOP;
END \$\$;
-- Permission rows are matched by (api, service_name, method), never by id: the baseline already used ids 1 to 34.
ALTER TABLE api_role_permission DROP COLUMN id;
SQL

# Every role name in a permission must be a role row, a programme list above, or a kept name, or it would be lost silently.
lost="$(psql_ -d migrated -c "SELECT string_agg(DISTINCT r, ', ') FROM api_role_permission, unnest(roles) r
  WHERE r NOT IN (SELECT name FROM role) AND r NOT IN (${sl_roles}, ${kept_names})")"
[[ -z "${lost}" ]] || { echo "FAIL: role names in permissions that no set owns: ${lost}" >&2; exit 1; }

psql_ -c "CREATE DATABASE ref TEMPLATE migrated" -c "CREATE DATABASE bangladesh TEMPLATE migrated" \
  -c "CREATE DATABASE africa TEMPLATE migrated" -c 'CREATE DATABASE "sierra-leone" TEMPLATE migrated' >/dev/null

all_programme="${bd_roles},${africa_roles},${sl_roles}"

# Reference: every role that is in no programme list, their permissions, and the menus that have no country.
{
  echo "-- SPICE reference seed: the roles that are not tied to one programme, their API permissions, the default menus, workflows,"
  echo "-- form metadata and medical lookups. Nothing here is tied to a country. Opt-in: scripts/seed.sh load reference."
  echo "-- Generated by scripts/seed.sh generate from the user-service migrations, do not edit by hand."
  psql_ -d ref <<SQL
SET session_replication_role = replica;
$(for t in "${bd_tables[@]}"; do echo "DELETE FROM ${t};"; done)
DELETE FROM role WHERE name IN (${bd_roles}, ${africa_roles});
DELETE FROM menu WHERE country_id IS NOT NULL OR role_name IN (${all_programme});
UPDATE api_role_permission SET roles = ARRAY(SELECT r FROM unnest(roles) r WHERE r NOT IN (${all_programme}));
DELETE FROM api_role_permission WHERE cardinality(roles) = 0;
SQL
  clear_rows ref
  dump ref --exclude-table=api_role_permission
  echo "-- API permissions, merged into any rows a migration already created."
  perm_upserts ref
} >"${seed}/reference.sql"

# A programme set: its role rows (when the migrations have them), its menus, any extra tables, and the permission rows it
# adds. Permissions are upserts on (api, service_name, method) that merge role lists, so the sets load in any order.
emit_set() { # set-name  names  header-line  menu-condition-to-keep  tables...
  local name="$1" names="$2" header="$3" menu_where="$4"; shift 4
  {
    echo "-- ${header}"
    echo "-- Needs the reference set first. Opt-in: scripts/seed.sh load ${name}. Generated by scripts/seed.sh generate."
    psql_ -d "${name}" <<SQL
SET session_replication_role = replica;
DELETE FROM role WHERE name NOT IN (${names});
DELETE FROM menu WHERE NOT (${menu_where});
SQL
    clear_rows "${name}"
    local args=(--table=role --table=menu) t
    for t in "$@"; do args+=("--table=${t}"); done
    dump "${name}" "${args[@]}"
    echo "-- Permissions this set adds, merged into the rows the reference set holds."
    perm_upserts "${name}" "${names}"
  }
}
emit_set bangladesh "${bd_roles}" \
  "SPICE Bangladesh programme seed: the country, its roles, designations, country menus, consent terms and facility types." \
  "country_id IS NOT NULL" "${bd_tables[@]}" >"${seed}/bangladesh.sql"
emit_set africa "${africa_roles}" \
  "SPICE Africa seed: the cadres of the original SPICE Africa platform, with the permissions they hold." \
  "false" >"${seed}/africa.sql"
emit_set sierra-leone "${sl_roles}" \
  "SPICE Sierra Leone seed: the Sierra Leone role names with their permissions and menu. The migrations have no role rows for them." \
  "country_id IS NULL AND role_name IN (${sl_roles})" >"${seed}/sierra-leone.sql"

wc -l "${seed}"/*.sql
