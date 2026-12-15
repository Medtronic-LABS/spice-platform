#!/bin/sh
# With no argument: runs a refresh, waits REPORTS_REFRESH_SECONDS, and repeats forever. With "once": one refresh.
# A failed refresh is logged and retried at the next turn; the previous tables stay as they were (a refresh is
# all-or-nothing). The map-tile and Location steps are skipped: they need duckdb and tippecanoe, and a map is not part
# of this profile.
# After each refresh the files in /etc/reports/sql (indexes, views) are applied in name order; they are idempotent.
refresh() {
  fhir-pipes refresh --config /etc/reports/fhir-pipes.toml --skip locations,tiles || return
  for f in /etc/reports/sql/*.sql; do
    psql "$FHIR_PIPES_DATABASE_URL" -v ON_ERROR_STOP=1 -q -f "$f" || return
  done
}
if [ "${1:-}" = "once" ]; then refresh; exit; fi
while true; do
  refresh || echo "refresh failed with exit $?; retrying in ${REPORTS_REFRESH_SECONDS:-900}s" >&2
  sleep "${REPORTS_REFRESH_SECONDS:-900}"
done
