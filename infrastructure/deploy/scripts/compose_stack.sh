#!/usr/bin/env bash
# Start, stop, or inspect the DesignDojo Podman Compose container stack,
# automatically injecting OCI Vault secrets into RAM (`/dev/shm`) when configured.
#
# Usage:
#   bash infrastructure/deploy/scripts/compose_stack.sh [up|redeploy|migrate|down|ps|logs]

set -euo pipefail
export PATH="${HOME}/.local/bin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:${PATH:-}"

ACTION="${1:-up}"
case "${ACTION}" in
  up|redeploy|migrate|down|ps|logs)
    shift || true
    ;;
  -h|--help)
    sed -n '2,6p' "${BASH_SOURCE[0]}"
    exit 0
    ;;
  *)
    echo "Usage: $0 [up|redeploy|migrate|down|ps|logs] [--env-file PATH] [--profiles p1,p2]" >&2
    exit 1
    ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${DEPLOY_DIR}/docker-compose.yml"
ENV_FILE="${DEPLOY_DIR}/.env.cloud"
PROFILES_OVERRIDE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file)
      ENV_FILE="$2"
      shift 2
      ;;
    --profiles)
      PROFILES_OVERRIDE="$2"
      shift 2
      ;;
    -h|--help)
      sed -n '2,7p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Error: Missing ${ENV_FILE}. Create it from .env.cloud.example first." >&2
  exit 1
fi

read_env_val() {
  local key="$1"
  grep -E "^[[:space:]]*${key}=" "${ENV_FILE}" | tail -n 1 | cut -d= -f2- | sed -E 's/^["'\'']|["'\'']$//g' | tr -d '\r' || true
}

if podman compose --version >/dev/null 2>&1 || podman compose version >/dev/null 2>&1; then
  COMPOSE_BIN=(podman compose)
elif command -v podman-compose >/dev/null 2>&1; then
  COMPOSE_BIN=(podman-compose)
else
  echo "Error: podman compose or podman-compose is required on the server." >&2
  exit 1
fi

VAULT_ID="${OCI_VAULT_OCID:-$(read_env_val OCI_VAULT_OCID)}"
if [[ ( "${ACTION}" == "up" || "${ACTION}" == "redeploy" || "${ACTION}" == "migrate" ) && -n "${VAULT_ID}" ]]; then
  VAULT_OUT="/dev/shm/designdojo-vault.env"
  bash "${SCRIPT_DIR}/fetch_vault_secrets.sh" --env-file "${ENV_FILE}" --vault-id "${VAULT_ID}" --out "${VAULT_OUT}"
  export VAULT_SECRETS_FILE="${VAULT_OUT}"
else
  export VAULT_SECRETS_FILE="/dev/null"
fi

PROFILES_RAW="${PROFILES_OVERRIDE:-${COMPOSE_PROFILES:-$(read_env_val COMPOSE_PROFILES)}}"
PROFILE_ARGS=()
if [[ -n "${PROFILES_RAW}" ]]; then
  IFS=',' read -ra _PROFILES <<< "${PROFILES_RAW}"
  for p in "${_PROFILES[@]}"; do
    p="$(echo "${p}" | xargs)"
    [[ -n "${p}" ]] && PROFILE_ARGS+=(--profile "${p}")
  done
fi

COMPOSE_CMD=("${COMPOSE_BIN[@]}" -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}")
if [[ ${#PROFILE_ARGS[@]} -gt 0 ]]; then
  COMPOSE_CMD+=("${PROFILE_ARGS[@]}")
fi

case "${ACTION}" in
  up)
    podman network exists vm-ingress >/dev/null 2>&1 || podman network create vm-ingress >/dev/null
    exec "${COMPOSE_CMD[@]}" up -d
    ;;
  redeploy)
    podman network exists vm-ingress >/dev/null 2>&1 || podman network create vm-ingress >/dev/null
    exec "${COMPOSE_CMD[@]}" up -d --force-recreate
    ;;
  migrate)
    MIGRATE_ENV_ARGS=(--env-file "${ENV_FILE}")
    if [[ "${VAULT_SECRETS_FILE}" != "/dev/null" && -s "${VAULT_SECRETS_FILE}" ]]; then
      MIGRATE_ENV_ARGS+=(--env-file "${VAULT_SECRETS_FILE}")
    fi
    IMAGE_TO_RUN="${DESIGNDOJO_IMAGE:-$(read_env_val DESIGNDOJO_IMAGE)}"
    IMAGE_TO_RUN="${IMAGE_TO_RUN:-localhost/designdojo:latest}"
    exec podman run --rm \
      "${MIGRATE_ENV_ARGS[@]}" \
      "${IMAGE_TO_RUN}" \
      python -m designdojo.core.migrations apply --create-db
    ;;
  down)
    exec "${COMPOSE_CMD[@]}" down
    ;;
  ps)
    exec "${COMPOSE_CMD[@]}" ps
    ;;
  logs)
    exec "${COMPOSE_CMD[@]}" logs -f --tail=100
    ;;
esac
