# Reports: flatten FHIR data and chart it in Metabase

Status: **the profile, indexes, views and a starter dashboard are in; CI and the care-cascade views are still to do.** Tracked in [#55](https://github.com/Medtronic-LABS/spice-platform/issues/55).
This page records what a proof of concept showed, which the `reports` compose profile is built on, and how to run the profile.

## The pattern

```
HAPI FHIR database ──> flatten service ──> flat Postgres tables ──> Metabase
  (hfj_* tables)       (SQL-on-FHIR         (one table per           (questions,
                        ViewDefinitions)     resource type)           dashboards)
```

- The flatten service reads the FHIR server's own Postgres database (or, where direct access is not allowed, a Bulk Data
  export) and applies one [SQL-on-FHIR](https://sql-on-fhir.org) ViewDefinition per resource type.
- Output is plain tables in a `flat` schema. Metabase connects to them like any Postgres database.
- Anything that needs more than one resource type (for example encounters with their observations) is ordinary SQL on top
  of the flat tables.

## What the proof of concept showed

Run on a laptop against a copy of a real deployment's FHIR database (HAPI 8.8 schema, partitioned), flattening Patient,
Encounter, Observation, Condition and Organization:

| Measure | Result |
|---|---|
| Full flatten and load, about 1.8 million resources | about 90 seconds, under 3 GB of memory |
| Refresh with nothing changed | about 13 seconds |
| Refresh after thousands of updates and deletes | about 13 seconds, only the affected rows rewritten |
| Metabase dashboard, five questions in parallel | about 1.3 seconds; the slowest was a join that an index cut by more than half |

Updates and soft-deletes in HAPI both reached the flat tables on the next refresh. Counts matched the live (not deleted)
resources exactly.

## Engine comparison

Both engines ran the same five ViewDefinitions against the same copy of a FHIR database (about 4 million resources, about
1.8 million of them flattened), reading the HAPI database directly and loading Postgres. `fhir-data-pipes` was built from
source (JDK 17); `fhir-pipes-rs` is a prebuilt binary.

| | `fhir-pipes-rs` | `fhir-data-pipes` |
|---|---|---|
| Full load | about 90 seconds, 2.8 GB of memory | about 27 minutes, 11 GB of memory (ran out of memory at the default 6.4 GB heap, needed `-Xmx12g`) |
| Incremental run, a few thousand changes | about 13 seconds | 3 to 6 seconds |
| Row counts after a full load | match the live resources | identical |
| Updates and real deletes | propagated | propagated |
| Missing values | `NULL` | empty string (`''`) |
| Resources with a missing version row | skipped and reported | skipped, not reported |
| Footprint | one 34 MB binary | JDK 17 and a 500 MB JAR |

Not measured: the Flink runner for `fhir-data-pipes` (its docs recommend it for large runs), its controller with
scheduled incremental runs, and either engine at the size of a national deployment.

Where the project stands, from the maintainers' own repositories:

- `fhir-data-pipes` is the supported project. Its last release was in October 2024; since then the commits are mostly
  dependency updates plus CI and conformance-test work.
- `fhir-pipes-rs` is marked experimental and not supported. The maintainers' design notes (October 2026) decide on one
  tool in `fhir-data-pipes`, with the Rust code as its engine, so `fhir-pipes-rs` is the planned successor. No date is given
  for when it becomes the supported path. Its roadmap says the direct HAPI database read is tested with HAPI 8.12.

## Pitfalls to handle

| Pitfall | What to do |
|---|---|
| The identifier base URL differs between deployments, so a ViewDefinition that hard-codes it returns nulls | Match identifier systems by suffix (`system.endsWith('encounter-type')`). Related: #37 |
| A resource whose current version row is missing from `hfj_res_ver` is skipped by the direct database read | Ship a pre-check query that counts them, and report the count |
| Deleted resources must not appear, and incremental loads must carry deletes | Use the engine's incremental mode and test deletes |
| Some encounters have an epoch-zero (1969) start date | Filter or flag them in the views that chart over time |
| Joins across resource types scan the large tables | Add indexes on the join columns (observation to encounter, encounter to organization); a full reload may recreate a table and drop them, so create them after each load |
| Direct database reading depends on HAPI's internal schema | Test on the HAPI version the stack ships (8.10.0 here; the proof of concept used 8.8, and the `fhir-pipes-rs` roadmap says 8.12), and keep Bulk Data export as the version-independent fallback |
| `fhir-data-pipes` writes empty strings for missing values | If it is used, wrap numeric and date columns in `NULLIF(col, '')` in the SQL layer |
| FHIR organizations carry no hierarchy | Build a location lookup (district, facility, village) from the location data in the app database, not from FHIR |
| Some screening encounters point at a household or have no subject | "Screened patients" cannot be counted from FHIR alone; chart encounters instead, or take the count from the app database |

## Running it

The profile needs the `fhir` profile too, because it reads the FHIR server's database:

```bash
docker compose --profile fhir --profile reports up -d --build
```

| Service | What it does |
|---|---|
| `reportsdb-init` | One-shot. Creates a read-only database role for the engine, `reports_db` for the flat tables, and `metabase_db` for Metabase's own settings. |
| `reportsengine` | Builds `fhir-pipes-rs` from a pinned commit (see `reports/engine/Dockerfile`) and refreshes the `flat` schema of `reports_db` every `REPORTS_REFRESH_SECONDS` (default 900). It reads HAPI's tables with the read-only role and loads only what changed. |
| `metabase` | Metabase Open Source on port `METABASE_PORT` (default 3000). |

Once, after the first start, set up Metabase and add the starter questions and the "SPICE overview" dashboard (choose your own admin email and password):

```bash
METABASE_ADMIN_EMAIL=you@example.org METABASE_ADMIN_PASSWORD=<12+ characters> python3 reports/metabase/provision.py
```

Notes:

- After every refresh the engine applies the files in `reports/sql/` in name order: indexes on the flat tables, then the
  `reports` schema with typed views (`encounter`, `observation`, `encounters_by_month`, `patients_by_encounter_type`). The
  flat tables hold every column as text; the views cast to dates and numbers once, so Metabase questions should read the
  views. The files are idempotent; add your own as `03_*.sql` and so on.
- `fhir-pipes-rs` is experimental and unsupported by its maintainers, and it reads the FHIR server's internal tables. It was
  checked here against the FHIR server this stack ships (HAPI 8.10.0). Re-check it whenever either side is upgraded.
  `fhir-data-pipes` is the documented fallback; the same views run on it.
- The engine skips its map-tile and Location steps, which need extra tools and are not part of this profile.
- The read-only password defaults to `reports`; the database is not published outside the compose network, but set
  `REPORTS_RO_PASSWORD` in `.env` on any shared machine.
- Metabase Open Source is AGPL-licensed and ships with its own sample content next to the questions this profile adds.

### Smoke test

`reports/smoke_test.py` posts 10 synthetic resources to the FHIR server, refreshes, and checks the flat tables. It then
updates one Observation and deletes another through the FHIR API, refreshes again, and checks that both changes carried
through. It needs the FHIR server reachable from the host and without authentication, which
`reports/compose.test.yaml` sets up. That file is for a throwaway test stack only:

```bash
docker compose -f compose.yaml -f reports/compose.test.yaml --profile fhir --profile reports up -d --build
python3 reports/smoke_test.py
```

## Layout

```
reports/
  views/               ViewDefinition JSON, one per resource type
  sql/                 indexes and reporting views, applied after every refresh
  engine/Dockerfile    builds the engine from a pinned commit
  fhir-pipes.toml      the engine's settings (connection strings come from the environment)
  init-db.sh           creates the read-only role and the databases
  refresh-loop.sh      the engine's refresh loop
  metabase/provision.py  Metabase setup: admin, data source, starter questions and dashboard
  smoke_test.py, compose.test.yaml
compose.yaml           the `reports` profile
docs/reports.md        this page
```

- The flatten engine sits behind one compose service so it can be replaced without touching `views/` or `metabase/`.
- Nothing sensitive is committed: no connection details and no Metabase exports. The provisioning script creates everything
  through the Metabase API.
- Not done yet: the location lookup and the care-cascade views (they need the NCD identifiers and sample data).

## Open decisions

1. **Flatten engine: decided.** The default is `fhir-pipes-rs`, with `fhir-data-pipes` as the documented fallback. The
   views and SQL do not depend on the choice (the same ViewDefinitions ran unchanged on both). Conditions:
   - pin an exact version and build it from a pinned commit in CI, not from a prebuilt binary alone;
   - say in the user docs that the engine is experimental and name the fallback;
   - test the direct database read on the HAPI version the stack ships (done for 8.10.0, see the smoke test);
   - ask the maintainers when `fhir-pipes-rs` becomes the supported path, and whether Spice using it now is welcome;
   - keep the engine behind one compose service so it can be swapped.
2. **Metabase.** Check its licence terms and the limits of its open-source edition (for example row-level access control)
   before documenting it as the default. The compose profile references the published image; it does not bundle it.
3. **Location hierarchy source** for the lookup table.
4. **Sample data.** The dashboards need clinical data to show anything on a clean stack. This depends on the synthetic
   sample data generator (#13).

## Next steps

1. The synthetic clinical data generator (#13), which replaces the 10 hard-coded resources in the smoke test.
2. The location lookup and the care-cascade views in `sql/`, and cascade charts on the dashboard.
3. Run the smoke test in CI.
4. Ask the `fhir-pipes-rs` maintainers about support.
