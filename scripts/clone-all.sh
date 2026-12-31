#!/usr/bin/env bash
# Clone every SPICE repository next to spice-platform (as siblings), skipping any that already exist.
# Usage: scripts/clone-all.sh [--ssh]     (default: HTTPS)
# SPICE_REF=<tag or branch> clones that ref instead of each default branch.
set -euo pipefail

ORG="${SPICE_GITHUB_ORG:-Medtronic-LABS}"
REPOS=(
  spice-common-service spice-user-service spice-service spice-notification-service
  spice-offline-service spice-fhir-mapper spice-fhir-server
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
    echo "skip ${repo} (already there${SPICE_REF:+, NOT switched to ${SPICE_REF}})"
  else
    echo "clone ${repo}"
    git clone --quiet ${SPICE_REF:+--branch "${SPICE_REF}"} "${base}/${repo}.git" "${workspace}/${repo}"
  fi
done
echo "Done. Repositories are in ${workspace}"
