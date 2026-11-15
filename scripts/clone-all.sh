#!/usr/bin/env bash
# Clone every SPICE repository next to spice-platform (as siblings), skipping any that already exist.
# Usage: scripts/clone-all.sh [--ssh]     (default: HTTPS)
set -euo pipefail

ORG="${SPICE_GITHUB_ORG:-Medtronic-LABS}"
REPOS=(
  spice-common-service spice-user-service spice-service spice-notification-service
  spice-offline-service spice-cfr-service spice-fhir-mapper spice-fhir-server
  spice-web spice-mobile
)

if [[ "${1:-}" == "--ssh" ]]; then
  base="git@github.com:${ORG}"
else
  base="https://github.com/${ORG}"
fi

workspace="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
for repo in "${REPOS[@]}"; do
  if [[ -d "${workspace}/${repo}" ]]; then
    echo "skip ${repo} (already there)"
  else
    echo "clone ${repo}"
    git clone --quiet "${base}/${repo}.git" "${workspace}/${repo}"
  fi
done
echo "Done. Repositories are in ${workspace}"
