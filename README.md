# spice-platform

Build, deploy, seed-data and documentation for the SPICE backend. This repository is the home for everything that spans
more than one service repository.

**Status: work in progress.** The stack runs from a fresh clone, and a nightly smoke test checks this.

- [Architecture](#architecture)
- [Quickstart](#quickstart)
- [Configuration](#password-hash-key)

## Repositories

| Repository | What it is |
|---|---|
| [`spice-common-service`](https://github.com/Medtronic-LABS/spice-common-service) | Shared Java library used by the backend services |
| [`spice-user-service`](https://github.com/Medtronic-LABS/spice-user-service) | User and authentication services |
| [`spice-service`](https://github.com/Medtronic-LABS/spice-service) | Core and admin services |
| [`spice-notification-service`](https://github.com/Medtronic-LABS/spice-notification-service) | Notifications |
| [`spice-offline-service`](https://github.com/Medtronic-LABS/spice-offline-service) | Offline sync |
| [`spice-fhir-mapper`](https://github.com/Medtronic-LABS/spice-fhir-mapper) | Maps SPICE data to FHIR |
| [`spice-fhir-server`](https://github.com/Medtronic-LABS/spice-fhir-server) | FHIR server (HAPI-based) |
| [`spice-web`](https://github.com/Medtronic-LABS/spice-web) | Web application |
| [`spice-mobile`](https://github.com/Medtronic-LABS/spice-mobile) | Android application |

## Architecture

```mermaid
flowchart LR
  web[Web app] --> gw[Gateway, nginx]
  mobile[Android app] --> gw
  gw --> core[auth, user, admin and SPICE services]
  gw --> sync[offline and notification services]
  core --> pg[(PostgreSQL)]
  core --> redis[(Redis)]
  core --> mapper[FHIR mapper]
  sync --> mq[(RabbitMQ)]
  mapper --> fhir[FHIR server, HAPI]
  fhir --> fhirdb[(PostgreSQL, fhir_db)]
  fhirdb -. reports profile .-> reports[Flatten engine and Metabase]
```

The gateway serves the web app and passes each API path (`/user-service/`, `/spice-service/` and so on) to its
service. Only the gateway publishes a port (and Metabase, in the `reports` profile). The stack is split into Compose profiles:

| Profile | Adds | Needed for |
|---|---|---|
| (core) | gateway with the web app, auth, user, admin and SPICE services, PostgreSQL, Redis | the web app |
| `fhir` | FHIR server, FHIR mapper | creating facilities and users, clinical data |
| `sync` (needs `fhir`) | RabbitMQ, offline and notification services | the mobile app |
| `reports` (needs `fhir`) | flatten engine and Metabase ([docs/reports.md](docs/reports.md)) | charts over the FHIR data |

The user service's database migrations create the schema on first start. `spice-common-service` is a library the
Java services share. The reporting service (`cfr-service`) and the ETL that fills its tables are not published yet, so the web app's Tele Support dashboard does not work on this stack.

## Quickstart

You need Git, JDK 25, Maven 3.9 or newer, Docker with Compose, OpenSSL and Python 3. The first build takes a while:
the whole run below takes 10 to 15 minutes on CI.

1. Clone and build. The service images copy the built jars.

   ```bash
   git clone https://github.com/Medtronic-LABS/spice-platform.git
   cd spice-platform
   scripts/clone-all.sh                        # clones the other repositories next to this one (--ssh for SSH)
   scripts/build-all.sh --with-fhir-server
   ```

   To build a release instead of the latest `main`, check out its tag here and fetch the same tag for the others:
   `git checkout <tag> && SPICE_REF=<tag> scripts/clone-all.sh`.

2. Create `.env` and the keys. It asks for the super user's name and password.

   ```bash
   scripts/init-env.sh
   ```

3. Start the stack.

   ```bash
   docker compose --profile fhir --profile sync up --build -d --wait --wait-timeout 900
   ```

4. Load the roles, menus and country data (a new database has none), then clear the role cache so the new roles
   are seen.

   ```bash
   scripts/seed.sh load reference africa bangladesh
   docker compose exec -T redis redis-cli eval "for _,k in ipairs(redis.call('keys','*')) do if not string.find(k,'spice:login',1,true) then redis.call('del',k) end end return 1" 0
   ```

5. Optional: add sample locations, facilities and users ([details](seed/sample/README.md)).

   ```bash
   pip install requests
   export SPICE_USERNAME='<super user name>' SPICE_PASSWORD='<its password>'
   export SPICE_SALT="$(sed -n 's/^PASSWORD_HASH_KEY=//p' .env)"
   python3 scripts/smoke_test.py upload
   python3 seed/sample/load_sample_data.py
   python3 scripts/smoke_test.py check
   ```

Open http://localhost:8080 and sign in as the super user. Stop with `docker compose --profile fhir --profile sync down`
(add `-v` to delete the data).

### Build options

`build-all.sh` skips tests by default; add `--with-tests` to run them. The FHIR server is a HAPI fork with its own
parent, so it is only built with `--with-fhir-server`; leave that out if you only run the core profile. `spice-web` is
built as part of the gateway image and `spice-mobile` in its own repository. The root `pom.xml` is a plain aggregator
over the sibling checkouts; the services keep their own poms.

## Password hash key

`init-env.sh` writes `PASSWORD_HASH_KEY` to `.env`: a new random value for each install, or the one you pass in. The web
and mobile apps hash each password with this key before sending it, so stored passwords depend on it.

- Keep `.env` safe and backed up. Once users exist, the key cannot change: their passwords would stop working.
- The web app gets the key when its image is built. A mobile build needs the same value.
- To reuse a key, for example one a mobile build already has, run `PASSWORD_HASH_KEY=<key> scripts/init-env.sh`.

### FHIR identifier base URL

Identifiers in the FHIR data are namespaced by `http://medtroniclabs.org/`. To use your own, set `IDENTIFIER_BASE_URL` (ending in `/`)
in `.env` before the first start. Do not change it afterwards: stored identifiers keep the old value and searches stop matching them.

The FHIR server's built-in `patient-id-search` and `pregnancy-extension-search` parameters still use `http://mdtlabs.com/`. The SPICE
services do not call them; if you query them directly, they will not match your data.

### Seed sets (opt-in)

A new database starts with the two system roles and the open URIs only. Load the reference set for the roles, API permissions, default
menus, workflows, form metadata and medical lookups that are not tied to a programme. Role names are hard-coded in the services, so
each programme's roles, menus and permissions are a separate set, loaded after `reference`. `bangladesh` also needs
`africa` loaded before it (#51):

| Set | Holds |
|---|---|
| `reference` | generic roles (admin tiers, nurse, CHW, reporting), their permissions, default menus, workflows, forms, lookups |
| `bangladesh` | the country, its programme roles, designations, country menus, consent terms, facility types |
| `africa` | the cadres of the original SPICE Africa platform (HRIO, Health Coach, Provider and others) |
| `sierra-leone` | Sierra Leone role names, their permissions and one menu (the migrations hold no role rows for them) |

```bash
scripts/seed.sh load reference africa bangladesh   # Bangladesh
scripts/seed.sh load reference sierra-leone        # Sierra Leone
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
| Java services (common, user, spice, notification, offline, fhir-mapper) | Java 25, Spring Boot 3.5.16, Maven 3.9+ | each repo's `pom.xml` parent |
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
- The services depend on `com.mdtlabs.coreplatform:common-service:0.1.0`, which the aggregator
  builds from source. Tagged releases of common-service are published separately (see its README).

`ci-templates/` holds the shared GitHub Actions workflow templates.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first; commits are signed off under the DCO.

Changes go through pull requests. Each pull request refers to an issue.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
