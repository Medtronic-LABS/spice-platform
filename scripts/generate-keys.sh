#!/usr/bin/env bash
# Create the RSA key pair auth-service uses to encrypt and decrypt its login token, in keys/auth/ (git-ignored).
# compose.yaml mounts that folder read-only into the auth service. Safe to run again: existing keys are kept, because
# replacing them logs every user out.
#
#   scripts/generate-keys.sh [--force]        --force replaces an existing pair
#
# Output: private_key.der (PKCS8) and public_key.der (X.509), the formats auth-service loads.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dir="${root}/keys/auth"
command -v openssl >/dev/null || { echo "openssl is needed to generate keys." >&2; exit 1; }

if [[ -e "${dir}/private_key.der" && -e "${dir}/public_key.der" && "${1:-}" != "--force" ]]; then
  echo "keys/auth already has a key pair; leaving it. Use --force to replace it."
  exit 0
fi

umask 077
mkdir -p "${dir}"
pem="$(mktemp)"
trap 'rm -f "${pem}"' EXIT
openssl genrsa -out "${pem}" 2048 2>/dev/null
openssl pkcs8 -topk8 -nocrypt -in "${pem}" -outform DER -out "${dir}/private_key.der"
openssl rsa -in "${pem}" -pubout -outform DER -out "${dir}/public_key.der" 2>/dev/null
echo "Created keys/auth/private_key.der and public_key.der. Never commit them."
