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
