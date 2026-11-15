#!/usr/bin/env bash
# Build and install all Java services into the local Maven repository, common-service first.
# Usage: scripts/build-all.sh [--with-tests] [--with-fhir-server]
# Needs the sibling repositories (scripts/clone-all.sh), JDK 25 and Maven 3.9+.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
workspace="$(dirname "${root}")"

skip_tests=(-DskipTests)
profile=()
for flag in "$@"; do
  case "${flag}" in
    --with-tests) skip_tests=() ;;
    --with-fhir-server) profile=(-Pwith-fhir-server) ;;
    *) echo "unknown option: ${flag}" >&2; exit 2 ;;
  esac
done

for repo in spice-common-service spice-user-service spice-service spice-notification-service \
            spice-offline-service spice-cfr-service spice-fhir-mapper; do
  if [[ ! -d "${workspace}/${repo}" ]]; then
    echo "${repo} not found next to spice-platform. Run scripts/clone-all.sh first." >&2
    exit 1
  fi
done

exec mvn -B -ntp -f "${root}/pom.xml" clean install ${skip_tests[@]+"${skip_tests[@]}"} ${profile[@]+"${profile[@]}"}
