#!/usr/bin/env bash
# Online WAL-safe hot backup for DesignDojo SQLite databases (`interviews.db` & `traces.db`).
#
# Uses SQLite's `.backup` API inside `designdojo-app` (never raw `cp`, which risks
# corrupting active WAL transactions), runs `PRAGMA integrity_check`, gzips, and
# rotates snapshots older than RETENTION_DAYS (default: 14).
#
# Recommended cron (daily at 03:15 UTC):
#   15 3 * * * /mnt/data/DesignDojo/infrastructure/deploy/scripts/backup_sqlite.sh >> /var/log/designdojo-backup.log 2>&1

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${DEPLOY_DIR}/.env.cloud"

if [[ -f "${ENV_FILE}" ]]; then
  # Read only backup-related settings safely without executing arbitrary code
  ENV_BACKUP_DIR="$(grep -E '^[[:space:]]*BACKUP_DIR=' "${ENV_FILE}" | tail -n 1 | cut -d= -f2- | tr -d '"' | tr -d "'" || true)"
  ENV_RETENTION="$(grep -E '^[[:space:]]*RETENTION_DAYS=' "${ENV_FILE}" | tail -n 1 | cut -d= -f2- | tr -d '"' | tr -d "'" || true)"
  BACKUP_DIR="${BACKUP_DIR:-${ENV_BACKUP_DIR:-/mnt/data/DesignDojo/backups}}"
  RETENTION_DAYS="${RETENTION_DAYS:-${ENV_RETENTION:-14}}"
else
  BACKUP_DIR="${BACKUP_DIR:-/mnt/data/DesignDojo/backups}"
  RETENTION_DAYS="${RETENTION_DAYS:-14}"
fi

CONTAINER_NAME="${CONTAINER_NAME:-designdojo-app}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TARGET_DIR="${BACKUP_DIR}/${TIMESTAMP}"

umask 077
mkdir -p "${TARGET_DIR}"

if ! command -v podman >/dev/null 2>&1; then
  echo "Error: podman is not installed or not in PATH." >&2
  exit 1
fi

if ! podman ps --format '{{.Names}}' | grep -qx "${CONTAINER_NAME}"; then
  echo "Error: Container '${CONTAINER_NAME}' is not running." >&2
  exit 1
fi

backup_db() {
  local container_db_path="$1"
  local label="$2"
  local container_tmp="/tmp/${label}.${TIMESTAMP}.backup.db"
  local host_dest="${TARGET_DIR}/${label}.db"

  if ! podman exec "${CONTAINER_NAME}" test -f "${container_db_path}"; then
    echo "Skipping ${label} (${container_db_path} does not exist yet)."
    return 0
  fi

  echo "Backing up ${label} (${container_db_path})..."
  podman exec "${CONTAINER_NAME}" sqlite3 "${container_db_path}" ".timeout 5000" ".backup '${container_tmp}'"

  local integrity
  integrity="$(podman exec "${CONTAINER_NAME}" sqlite3 "${container_tmp}" "PRAGMA integrity_check;" | tr -d '\r')"
  if [[ "${integrity}" != "ok" ]]; then
    podman exec "${CONTAINER_NAME}" rm -f "${container_tmp}" || true
    echo "Error: SQLite integrity check failed for ${label}: ${integrity}" >&2
    exit 1
  fi

  podman cp "${CONTAINER_NAME}:${container_tmp}" "${host_dest}"
  podman exec "${CONTAINER_NAME}" rm -f "${container_tmp}"
  gzip -9 "${host_dest}"
  echo "Saved ${host_dest}.gz"
}

backup_db "/var/lib/designdojo/checkpoints/interviews.db" "interviews"
backup_db "/var/lib/designdojo/observability/traces.db" "traces"

# Prune empty timestamp dir if no DBs existed yet
if [[ -z "$(ls -A "${TARGET_DIR}")" ]]; then
  rmdir "${TARGET_DIR}"
  echo "No SQLite files present yet; nothing backed up."
  exit 0
fi

echo "Pruning backups older than ${RETENTION_DAYS} days in ${BACKUP_DIR}..."
find "${BACKUP_DIR}" -mindepth 1 -maxdepth 1 -type d -mtime +"${RETENTION_DAYS}" -exec rm -rf {} +
echo "Backup complete: ${TARGET_DIR}"
