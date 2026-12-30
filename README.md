# spice-platform

Build, deploy, seed-data and documentation for the SPICE backend. This repository is the home for everything that spans
more than one service repository.

**Status: work in progress.** Nothing here is ready to use yet.

## Repositories

| Repository | What it is |
|---|---|
| [`spice-common-service`](https://github.com/Medtronic-LABS/spice-common-service) | Shared Java library used by the backend services |
| [`spice-user-service`](https://github.com/Medtronic-LABS/spice-user-service) | User and authentication services |
| [`spice-service`](https://github.com/Medtronic-LABS/spice-service) | Core, admin and CQL services |
| [`spice-notification-service`](https://github.com/Medtronic-LABS/spice-notification-service) | Notifications |
| [`spice-offline-service`](https://github.com/Medtronic-LABS/spice-offline-service) | Offline sync |
| [`spice-cfr-service`](https://github.com/Medtronic-LABS/spice-cfr-service) | Reporting service |
| [`spice-fhir-mapper`](https://github.com/Medtronic-LABS/spice-fhir-mapper) | Maps SPICE data to FHIR |
| [`spice-fhir-server`](https://github.com/Medtronic-LABS/spice-fhir-server) | FHIR server (HAPI-based) |
| [`spice-web`](https://github.com/Medtronic-LABS/spice-web) | Web application |
| [`spice-mobile`](https://github.com/Medtronic-LABS/spice-mobile) | Android application |

## Build everything

Needs JDK 25 and Maven 3.9 or newer.

```bash
git clone https://github.com/Medtronic-LABS/spice-platform.git
cd spice-platform
scripts/clone-all.sh          # clones the other repositories next to this one (--ssh for SSH)
scripts/build-all.sh          # builds and installs the Java services, common-service first
```

`build-all.sh` skips tests by default. Options: `--with-tests`, and `--with-fhir-server` to also build the
FHIR server (a HAPI fork with its own parent, so it is off by default; the `fhir` compose profile needs it). `spice-web` (Node) and
`spice-mobile` (Android) are built in their own repositories.

The root `pom.xml` is a plain aggregator over the sibling checkouts; the services keep their own poms.

## Run the stack

Needs Docker with Compose. Build the services first (the service Dockerfiles copy the built jars):

```bash
scripts/clone-all.sh
scripts/build-all.sh --with-fhir-server      # leave the flag out if you only need the core profile
scripts/init-env.sh                          # creates .env: asks for the super user's name and password, generates the keys (including the auth key pair in keys/auth)
docker compose up --build                                  # core: web app, auth, user, admin and spice services
docker compose --profile fhir up --build                   # adds the FHIR server, mapper and CQL service
docker compose --profile fhir --profile sync up --build    # adds RabbitMQ, offline and notification services (mobile app)
```

The web app is then at http://localhost:8080; log in as the super user you gave `init-env.sh`. A new database has no accounts,
menus or countries until you create or load them (see [seed/sample](seed/sample/README.md)). The `sync` profile needs `fhir`. There is no reporting profile:
reporting depends on the ETL, which is not part of this set yet. A `reports` profile (the FHIR data flattened into Postgres tables, with Metabase) is described in [docs/reports.md](docs/reports.md) (#77).

Sample data (locations, facilities and users) is in [seed/sample](seed/sample/README.md).

### FHIR identifier base URL

Identifiers in the FHIR data are namespaced by `http://medtroniclabs.org/`. To use your own, set `IDENTIFIER_BASE_URL` (ending in `/`)
in `.env` before the first start. Do not change it afterwards: stored identifiers keep the old value and searches stop matching them.

The FHIR server's built-in `patient-id-search` and `pregnancy-extension-search` parameters still use `http://mdtlabs.com/`. The SPICE
services do not call them; if you query them directly, they will not match your data.

### Seed sets (opt-in)

A new database starts with the two system roles and the open URIs only. Load the reference set for the roles, API permissions, default
menus, workflows, form metadata and medical lookups that are not tied to a programme. Role names are hard-coded in the services, so
each programme's roles, menus and permissions are a separate set, loaded after `reference` in any order:

| Set | Holds |
|---|---|
| `reference` | generic roles (admin tiers, nurse, CHW, reporting), their permissions, default menus, workflows, forms, lookups |
| `bangladesh` | the country, its programme roles, designations, country menus, consent terms, facility types |
| `africa` | the cadres of the original SPICE Africa platform (HRIO, Health Coach, Provider and others) |
| `sierra-leone` | Sierra Leone role names, their permissions and one menu (the migrations hold no role rows for them) |

```bash
scripts/seed.sh load reference
scripts/seed.sh load bangladesh      # for a Bangladesh deployment; add africa or sierra-leone the same way
```

Each file is one transaction. Load a set on a database that has not had it yet: it skips rows that already exist and merges API permission roles, but it deletes a role or menu row that a newer migration created under another id. Sign out and in again afterwards.
`seed/*.sql` are generated from the user-service migrations by `scripts/seed.sh generate` (needs Docker); run it again when a migration
that adds reference data arrives from UHIS.

### Terminology codes

SNOMED CT codes are not included. The application records diagnoses, lab tests and medications by name without them.
To add them you need a SNOMED CT licence (from your national release centre in a SNOMED International member country,
otherwise from SNOMED International). Then put your codes in the `codes` column of the `meta_code_details` table, as
`[{"code": "...", "system": "http://snomed.info/sct", "display": "..."}]`, matching rows by `name`.

## Versions

| Component | Version | Set in |
|---|---|---|
| Java services (common, user, spice, notification, offline, cfr, fhir-mapper) | Java 25, Spring Boot 3.5.16, Maven 3.9+ | each repo's `pom.xml` parent |
| `spice-fhir-server` | Java 25, HAPI FHIR 8.10.0 (its own parent) | its `pom.xml` |
| `spice-mobile` | JDK 21 to build | `.github/workflows/ci.yml` |
| `spice-web` | Node 22 in CI | `.github/workflows/ci.yml` |

Policy:

- **One Spring Boot version.** All Java services stay on the same Spring Boot release. A bump goes to every
  service, common-service first, and `scripts/build-all.sh` must pass before the last one merges.
- **No shared BOM for now.** The common Spring Boot parent already pins the shared dependencies. Add a BOM
  only if services start to drift on a dependency the parent does not manage.
- **The FHIR server follows HAPI.** It is upgraded on its own schedule, by HAPI release, not with Spring Boot.
- **Java: LTS releases only.** A bump changes the `pom.xml` files, every CI workflow and this table in the same pull request.
- **Patch updates** (Spring Boot 3.5.x, HAPI patch releases) go in as needed. **Minor and major updates** get an issue first.
- **CI is the reference.** If this table and a workflow disagree, fix the table.
- The services depend on `com.mdtlabs.coreplatform:common-service:0.0.2-SNAPSHOT`, which the aggregator
  builds from source. Tagged releases of common-service are published separately (see its README).

## Planned contents

- One `docker-compose` file for the full stack
- Key generation script
- Seed data: reference data and synthetic sample data
- Quickstart and documentation

`ci-templates/` holds the shared GitHub Actions workflow templates.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first; commits are signed off under the DCO.

Changes go through pull requests. Each pull request refers to an issue.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
