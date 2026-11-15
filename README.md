# spice-platform

Build, deploy, seed-data and documentation for the SPICE backend. This repository is the home for everything that spans
more than one service repository.

**Status: work in progress.** Nothing here is ready to use yet.

## Repositories

| Repository | What it is |
|---|---|
| `spice-common-service` | Shared Java library used by the backend services |
| `spice-user-service` | User and authentication services |
| `spice-service` | Core, admin and CQL services |
| `spice-notification-service` | Notifications |
| `spice-offline-service` | Offline sync |
| `spice-cfr-service` | Reporting service |
| `spice-fhir-mapper` | Maps SPICE data to FHIR |
| `spice-fhir-server` | FHIR server (HAPI-based) |
| `spice-web` | Web application |
| `spice-mobile` | Android application |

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
cp .env.example .env                         # optional; set PASSWORD_HASH_KEY and JOB_USER_PASSWORD (see the file)
docker compose up --build                                  # core: web app, auth, user, admin and spice services
docker compose --profile fhir up --build                   # adds the FHIR server, mapper and CQL service
docker compose --profile fhir --profile sync up --build    # adds RabbitMQ, offline and notification services (mobile app)
```

The web app is then at http://localhost:8080. The `sync` profile needs `fhir`. There is no reporting profile:
reporting depends on the ETL, which is not part of this set yet.

Sample data (locations, facilities and users) is in [seed/sample](seed/sample/README.md).

## Versions

- Java 25, Maven 3.9+, Spring Boot 3.5.x for all Java services except the FHIR server (HAPI parent).
- The services depend on `com.mdtlabs.coreplatform:common-service:0.0.2-SNAPSHOT`, which the aggregator
  builds from source. Tagged releases of common-service are published separately (see its README).

## Planned contents

- One `docker-compose` file for the full stack
- Key generation script
- Seed data: reference data and synthetic sample data
- Quickstart and documentation

`ci-templates/` holds the shared GitHub Actions workflow templates.

## Contributing

Changes go through pull requests. Each pull request refers to an issue.
