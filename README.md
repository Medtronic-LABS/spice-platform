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

## Planned contents

- `ci-templates/`: shared GitHub Actions workflow templates
- Aggregator build and shared dependency versions
- One `docker-compose` file for the full stack
- Seed data: reference data and synthetic sample data
- Quickstart and documentation

## Contributing

Changes go through pull requests. Each pull request refers to an issue.
