#!/usr/bin/env bash
# Create .env for the stack before the first `docker compose up`: the super user you choose, a job user with a generated
# password, and this install's password hash key. Nothing is created without it: a new database has no accounts.
#
#   scripts/init-env.sh                       asks for the super user's name and password
#   ADMIN_USERNAME=admin ADMIN_PASSWORD='...' [ADMIN_EMAIL=...] [PASSWORD_HASH_KEY=...] scripts/init-env.sh     no prompts
#
# The password you enter is not stored. .env holds what the login sends instead (the HMAC-SHA512 of the password,
# keyed with PASSWORD_HASH_KEY), and user-service creates the accounts from it on an empty database.
# Pass PASSWORD_HASH_KEY to reuse a key (for example the one a mobile build already carries); otherwise one is generated.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
env_file="${root}/.env"
safe='^[A-Za-z0-9._@+-]+$'   # these go into .env unquoted

[[ ! -e "${env_file}" ]] || {
  echo ".env already exists. Remove it first, or edit it by hand." >&2
  echo "Keep its PASSWORD_HASH_KEY once users exist: every stored password is derived from it." >&2
  exit 1
}
command -v openssl >/dev/null || { echo "openssl is needed to hash the password and generate keys." >&2; exit 1; }

username="${ADMIN_USERNAME:-}"
password="${ADMIN_PASSWORD:-}"
email="${ADMIN_EMAIL:-}"
if [[ -z "${username}" ]]; then
  read -r -p "Super user name: " username
fi
if [[ -z "${password}" ]]; then
  read -r -s -p "Super user password: " password; echo
  read -r -s -p "Again: " again; echo
  [[ "${password}" == "${again}" ]] || { echo "The passwords differ." >&2; exit 1; }
fi
[[ -n "${password}" ]] || { echo "The password is empty." >&2; exit 1; }
[[ "${username}" =~ ${safe} ]] || { echo "The name may only use letters, digits and . _ @ + -" >&2; exit 1; }
[[ -z "${email}" || "${email}" =~ ${safe} ]] || { echo "The email may only use letters, digits and . _ @ + -" >&2; exit 1; }

key="${PASSWORD_HASH_KEY:-$(openssl rand -hex 32)}"
[[ "${key}" =~ ${safe} ]] || { echo "PASSWORD_HASH_KEY may only use letters, digits and . _ @ + -" >&2; exit 1; }
credential="$(printf %s "${password}" | openssl dgst -sha512 -hmac "${key}" -hex | awk '{print $NF}')"
job_credential="$(openssl rand -hex 64)"

# Fill the template: set NAME=value on the line that starts with NAME=.
tmp="$(mktemp)"
trap 'rm -f "${tmp}"' EXIT
cp "${root}/.env.example" "${tmp}"
set_var() {
  local out
  out="$(mktemp)"
  VALUE="$2" awk -v name="$1" 'BEGIN { FS = "=" } $1 == name { print name "=" ENVIRON["VALUE"]; next } { print }' "${tmp}" >"${out}"
  mv "${out}" "${tmp}"
}
set_var SUPER_USER_NAME "${username}"
set_var SUPER_USER_PASSWORD "${credential}"
set_var SUPER_USER_EMAIL "${email}"
set_var JOB_USER_PASSWORD "${job_credential}"
set_var PASSWORD_HASH_KEY "${key}"

"${root}/scripts/generate-keys.sh"

umask 077
cp "${tmp}" "${env_file}"
echo "Created ${env_file#"${PWD}/"}. Super user: ${username}, with the password you entered."
echo "Keep PASSWORD_HASH_KEY in it: it cannot change once users exist, and mobile builds need the same value."
