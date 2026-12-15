#!/bin/sh
# With no argument: runs a refresh, waits REPORTS_REFRESH_SECONDS, and repeats forever. With "once": one refresh.
# A failed refresh is logged and retried at the next turn; the previous tables stay as they were (a refresh is
# all-or-nothing). The map-tile and Location steps are skipped: they need duckdb and tippecanoe, and a map is not part
# of this profile.
refresh() { fhir-pipes refresh --config /etc/reports/fhir-pipes.toml --skip locations,tiles; }
if [ "${1:-}" = "once" ]; then refresh; exit; fi
while true; do
  refresh || echo "refresh failed with exit $?; retrying in ${REPORTS_REFRESH_SECONDS:-900}s" >&2
  sleep "${REPORTS_REFRESH_SECONDS:-900}"
done
