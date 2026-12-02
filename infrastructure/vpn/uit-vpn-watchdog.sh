#!/usr/bin/env bash
set -euo pipefail

# Watchdog helper invoked every 2 minutes by uit-vpn-watchdog.service.
# 1. Aborts & stops VPN immediately if default route ever leaks onto tun*.
# 2. Restarts OpenVPN split-tunnel service if private UIT GPU endpoint fails health probe.

VPN_NAME="${VPN_NAME:-uit-split}"
LLM_VPN_IP="${LLM_VPN_IP:-192.168.20.166}"
LLM_VPN_PORT="${LLM_VPN_PORT:-8080}"
VPN_PROBE_URL="${VPN_PROBE_URL:-http://${LLM_VPN_IP}:${LLM_VPN_PORT}/health}"

DEFAULT_GW_DEV="$(ip route show default | awk '{print $5; exit}')"
if [[ "${DEFAULT_GW_DEV}" == tun* ]]; then
  echo "CRITICAL: Default route leaked onto ${DEFAULT_GW_DEV}; stopping VPN immediately." >&2
  systemctl stop "openvpn-client@${VPN_NAME}.service"
  exit 1
fi

if ! curl -fsS --max-time 5 "${VPN_PROBE_URL}" >/dev/null 2>&1; then
  echo "VPN endpoint ${VPN_PROBE_URL} unreachable; restarting openvpn-client@${VPN_NAME}.service..."
  systemctl restart "openvpn-client@${VPN_NAME}.service"
fi
