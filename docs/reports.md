# Reports: flatten FHIR data and chart it in Metabase

Status: **design, not implemented.** Tracked in [#77](https://github.com/Medtronic-LABS/spice-platform/issues/77).
This page records what a proof of concept showed, so the `reports` compose profile can be built on facts. It will turn into
the user documentation for the profile when that lands.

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
| The identifier base URL differs between deployments, so a ViewDefinition that hard-codes it returns nulls | Match identifier systems by suffix (`system.endsWith('encounter-type')`). Related: #49 |
| A resource whose current version row is missing from `hfj_res_ver` is skipped by the direct database read | Ship a pre-check query that counts them, and report the count |
| Deleted resources must not appear, and incremental loads must carry deletes | Use the engine's incremental mode and test deletes |
| Some encounters have an epoch-zero (1969) start date | Filter or flag them in the views that chart over time |
| Joins across resource types scan the large tables | Add indexes on the join columns (observation to encounter, encounter to organization); a full reload may recreate a table and drop them, so create them after each load |
| Direct database reading depends on HAPI's internal schema | Test on the HAPI version the stack ships (8.10.0 here; the proof of concept used 8.8, and the `fhir-pipes-rs` roadmap says 8.12), and keep Bulk Data export as the version-independent fallback |
| `fhir-data-pipes` writes empty strings for missing values | If it is used, wrap numeric and date columns in `NULLIF(col, '')` in the SQL layer |
| FHIR organizations carry no hierarchy | Build a location lookup (district, facility, village) from the location data in the app database, not from FHIR |
| Some screening encounters point at a household or have no subject | "Screened patients" cannot be counted from FHIR alone; chart encounters instead, or take the count from the app database |

## Proposed layout

```
reports/
  views/        ViewDefinition JSON, one per resource type
  sql/          flat-schema indexes, location lookup, cascade views
  metabase/     provisioning script (connection, questions, dashboard); secrets come from .env
compose.yaml    adds the `reports` profile: flatten service + Metabase
docs/reports.md this page
```

- The flatten engine sits behind one compose service so it can be replaced without touching `views/`, `sql/` or `metabase/`.
- Nothing sensitive is committed: no connection details, no Metabase exports. The provisioning script creates everything
  through the Metabase API.

## Open decisions

1. **Flatten engine: decided.** The default is `fhir-pipes-rs`, with `fhir-data-pipes` as the documented fallback. The
   views and SQL do not depend on the choice (the same ViewDefinitions ran unchanged on both). Conditions:
   - pin an exact version and build it from a pinned commit in CI, not from a prebuilt binary alone;
   - say in the user docs that the engine is experimental and name the fallback;
   - test the direct database read on the HAPI version the stack ships before the profile is merged;
   - ask the maintainers when `fhir-pipes-rs` becomes the supported path, and whether Spice using it now is welcome;
   - keep the engine behind one compose service so it can be swapped.
2. **Metabase.** Check its licence terms and the limits of its open-source edition (for example row-level access control)
   before documenting it as the default. The compose profile references the published image; it does not bundle it.
3. **Location hierarchy source** for the lookup table.
4. **Sample data.** The dashboards need clinical data to show anything on a clean stack. This depends on the synthetic
   sample data generator (#13).

## Next steps

1. This page.
2. The `reports` profile: flatten service, views, SQL, Metabase.
3. The Metabase provisioning script and starter dashboard.
4. A smoke test that loads synthetic data and checks the flat tables.
