#!/usr/bin/env bash
# Safely installs & verifies split-tunnel OpenVPN on a remote cloud server with an
# automatic 180-second dead-man rollback timer so a misconfigured route never locks
# you out of SSH.
#
# Usage:
#   sudo bash infrastructure/vpn/setup-split-vpn.sh
#   sudo bash infrastructure/vpn/setup-split-vpn.sh \
#     --conf /etc/openvpn/client/uit-split.conf \
#     --target-ip 192.168.20.166 \
#     --probe-url http://192.168.20.166:8080/health

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONF_PATH="/etc/openvpn/client/uit-split.conf"
TARGET_IP=""
PROBE_PORT="8080"
PROBE_URL=""
ROLLBACK_SECONDS=180
INSTALL_WATCHDOG=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --conf)
      CONF_PATH="$2"
      shift 2
      ;;
    --target-ip)
      TARGET_IP="$2"
      shift 2
      ;;
    --probe-port)
      PROBE_PORT="$2"
      shift 2
      ;;
    --probe-url)
      PROBE_URL="$2"
      shift 2
      ;;
    --rollback-seconds)
      ROLLBACK_SECONDS="$2"
      shift 2
      ;;
    --no-watchdog)
      INSTALL_WATCHDOG=0
      shift
      ;;
    -h|--help)
      sed -n '2,13p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

if [[ "${EUID}" -ne 0 ]]; then
  echo "Error: Run as root (sudo)." >&2
  exit 1
fi

if [[ ! -f "${CONF_PATH}" ]]; then
  echo "Error: OpenVPN config not found: ${CONF_PATH}" >&2
  echo "Create it from ${SCRIPT_DIR}/uit-split.conf.example first." >&2
  exit 1
fi

# Hard safety gate: abort if split-tunnel directives are absent
if ! grep -Eq '^[[:space:]]*route-nopull[[:space:]]*$' "${CONF_PATH}"; then
  echo "ABORTED: ${CONF_PATH} does NOT contain 'route-nopull'!" >&2
  echo "Starting a full-tunnel VPN on a cloud VM overrides the public default route and severs SSH." >&2
  exit 1
fi

CONF_BASENAME="$(basename "${CONF_PATH}")"
VPN_NAME="${CONF_BASENAME%.conf}"
UNIT_NAME="openvpn-client@${VPN_NAME}.service"

# Auto-detect first explicit /32 host route if --target-ip was omitted
if [[ -z "${TARGET_IP}" ]]; then
  TARGET_IP="$(awk '/^[[:space:]]*route[[:space:]]+[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+[[:space:]]+255\.255\.255\.255/ {print $2; exit}' "${CONF_PATH}" || true)"
fi

if [[ -z "${PROBE_URL}" && -n "${TARGET_IP}" ]]; then
  PROBE_URL="http://${TARGET_IP}:${PROBE_PORT}/health"
fi

chmod 600 "${CONF_PATH}"

DEFAULT_ROUTE_BEFORE="$(ip route show default | head -n 1 || true)"
if [[ -z "${DEFAULT_ROUTE_BEFORE}" ]]; then
  echo "Error: Could not read current default route." >&2
  exit 1
fi
echo "Default route before VPN start: ${DEFAULT_ROUTE_BEFORE}"

# Arm dead-man rollback timer BEFORE starting OpenVPN
ROLLBACK_UNIT="designdojo-vpn-rollback"
systemctl stop "${ROLLBACK_UNIT}.timer" >/dev/null 2>&1 || true
systemctl reset-failed "${ROLLBACK_UNIT}.service" "${ROLLBACK_UNIT}.timer" >/dev/null 2>&1 || true

echo "Arming ${ROLLBACK_SECONDS}s dead-man rollback switch (${ROLLBACK_UNIT})..."
systemd-run \
  --unit="${ROLLBACK_UNIT}" \
  --on-active="${ROLLBACK_SECONDS}s" \
  /bin/systemctl stop "${UNIT_NAME}"

echo "Starting ${UNIT_NAME}..."
systemctl enable --now "${UNIT_NAME}"

# Wait up to 20s for tun interface
for _ in $(seq 1 20); do
  if ip link show dev tun0 >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

DEFAULT_ROUTE_AFTER="$(ip route show default | head -n 1 || true)"
echo "Default route after VPN start : ${DEFAULT_ROUTE_AFTER}"

if echo "${DEFAULT_ROUTE_AFTER}" | grep -q 'tun'; then
  echo "EMERGENCY STOP: Default route switched onto tun interface! Stopping VPN immediately." >&2
  systemctl stop "${UNIT_NAME}"
  exit 1
fi

if [[ "${DEFAULT_ROUTE_AFTER}" != "${DEFAULT_ROUTE_BEFORE}" ]]; then
  echo "WARNING: Default route changed unexpectedly; stopping VPN for safety." >&2
  systemctl stop "${UNIT_NAME}"
  exit 1
fi

if [[ -n "${TARGET_IP}" ]]; then
  TARGET_ROUTE="$(ip route get "${TARGET_IP}" || true)"
  echo "Route to ${TARGET_IP}: ${TARGET_ROUTE}"
  if ! echo "${TARGET_ROUTE}" | grep -q 'dev tun'; then
    echo "Warning: ${TARGET_IP} is NOT routing via tun0 yet. Check 'route ${TARGET_IP} 255.255.255.255' in ${CONF_PATH}." >&2
  fi
fi

if [[ -n "${PROBE_URL}" ]]; then
  echo "Probing ${PROBE_URL}..."
  curl -fsS --max-time 8 "${PROBE_URL}" >/dev/null
  echo "LLM endpoint probe succeeded!"
fi

# Disarm dead-man rollback once route safety is verified
systemctl stop "${ROLLBACK_UNIT}.timer" >/dev/null 2>&1 || true
echo "Disarmed dead-man rollback switch."

if [[ "${INSTALL_WATCHDOG}" -eq 1 && -n "${PROBE_URL}" ]]; then
  install -m 0755 "${SCRIPT_DIR}/uit-vpn-watchdog.sh" /usr/local/sbin/uit-vpn-watchdog.sh
  cat >/etc/default/uit-vpn-watchdog <<EOF
VPN_NAME=${VPN_NAME}
LLM_VPN_IP=${TARGET_IP:-192.168.20.166}
LLM_VPN_PORT=${PROBE_PORT}
VPN_PROBE_URL=${PROBE_URL}
EOF
  cp "${SCRIPT_DIR}/uit-vpn-watchdog.service" /etc/systemd/system/
  cp "${SCRIPT_DIR}/uit-vpn-watchdog.timer" /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable --now uit-vpn-watchdog.timer
  echo "Installed /usr/local/sbin/uit-vpn-watchdog.sh and enabled 2-minute timer."
fi

echo "Split-tunnel VPN active and verified safely."
