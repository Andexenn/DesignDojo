# Troubleshooting

Symptom → root cause → exact fix for the failures operators and contributors actually hit, local
and in the OCI cloud deployment. Each entry names the source file that owns the behaviour.

- Configuration keys and defaults: [Configuration](./CONFIGURATION.md)
- Cloud topology and Vault: [Deployment](./DEPLOYMENT.md)
- Local setup and the verification gates: [Local Development](./LOCAL_DEVELOPMENT.md)
- Quota design: [Security and Quotas](../architecture/SECURITY_AND_QUOTAS.md)

---

## 1. Diagram upload returns HTTP `500` in OCI cloud mode

**Symptom.** `POST /interview/{session_id}/attachments` fails with `500`, or the composer's
"Could not upload the diagram" banner appears, while every text turn works.

**Cause.** `OBJECT_STORAGE_ENDPOINT` was set to the *bucket name* (for example
`my-vm-uploads`) instead of the S3-compatible service URL. `S3CompatibleObjectStorage._url()`
builds `f"{endpoint.rstrip('/')}/{bucket}{suffix}"`, so a bucket name produces a request to a
relative-looking host and `httpx` raises; `put_bytes()` calls `response.raise_for_status()`, which
surfaces as a `500` because the route runs the write with `asyncio.to_thread(...)` and outside the
request's explicit 400/413 branches.

Two related setup mistakes produce the same symptom:

- `OBJECT_STORAGE_PROVIDER=oci_s3` with any blank required key raises at startup with
  `RuntimeError: OBJECT_STORAGE_PROVIDER=oci_s3 requires: <ENV_NAMES>` — the exact message lists
  the missing env names from `_REQUIRED_OCI_SETTINGS`
  (`OBJECT_STORAGE_ENDPOINT`, `_REGION`, `_BUCKET`, `_ACCESS_KEY_ID`, `_SECRET_ACCESS_KEY`).
- The S3 access keys are OCI **Customer Secret Keys**, not API signing keys. The access key id is
  the one shown once with the customer secret.

**Fix.** Set the endpoint to the region's S3-compatibility host and keep the bucket separate:

```dotenv
OBJECT_STORAGE_PROVIDER=oci_s3
OBJECT_STORAGE_ENDPOINT=https://<namespace>.compat.objectstorage.<region>.oraclecloud.com
OBJECT_STORAGE_REGION=<region>            # e.g. ap-singapore-1
OBJECT_STORAGE_BUCKET=<bucket-name>       # from the Terraform output object_storage_bucket_name
OBJECT_STORAGE_ACCESS_KEY_ID=<customer-secret-access-key-id>
OBJECT_STORAGE_SECRET_ACCESS_KEY=<customer-secret>
```

The namespace and endpoint are Terraform outputs (`object_storage_namespace`,
`object_storage_s3_endpoint`). After editing `.env.cloud`, restart the container
(`podman restart designdojo-app`) and re-try an upload; keys must be scoped as
`sessions/<session_id>/<32 hex>.<png|jpg|webp>`.

**Verify.** The bucket has `NoPublicAccess`; a successful upload returns `201` with an
`ImageAttachmentRef` and the object appears under `sessions/`. If the app boots but uploads still
fail with a 4xx from OCI, check that the customer secret belongs to a user with
`manage object-family` in that compartment.

---

## 2. OCI Vault secrets fail, or contain stray whitespace / base64

**Symptom.** `fetch_vault_secrets.sh` prints `Failed to fetch required Vault secret …`, or the app
boots with an obviously wrong key (each provider returns `401`), or a value has a trailing newline.

**Cause.** OCI secret bundles are base64-encoded by the service. The script reads the encoded
payload (`oci secrets secret-bundle get … --query 'data."secret-bundle-content".content'`) and
decodes it with `base64 --decode` (`fetch_vault_secrets.sh:152`). If you paste already-base64
text into a secret, or use the console's *Base64* template with a multi-line payload, you get
double-encoded content. A trailing newline from a pasted block fails the single-line guard:

```
Error: Secret AUTH_JWT_SECRET contains a newline; single-line env values are required.
```

**Fix.** In the OCI Console, create/edit each secret with the **Plain-Text** template and paste
the raw single-line value (no quotes, no trailing newline). Secret names follow
`<OCI_VAULT_SECRET_PREFIX>-<name>`, prefix defaulting to `designdojo`
(`designdojo-auth-jwt-secret`, `designdojo-object-storage-access-key-id`, …). Then re-run:

```bash
./infrastructure/deploy/scripts/fetch_vault_secrets.sh \
  --env-file infrastructure/deploy/.env.cloud \
  --out /dev/shm/designdojo-vault.env
```

The script writes with `umask 077` into a temp file, `chmod 600`s it and atomically moves it to
`/dev/shm/designdojo-vault.env` — RAM-backed, so nothing touches disk. `docker-compose.yml` loads
it as a second `env_file`, so leave the keys blank in `.env.cloud` (the `.env.cloud` file stays the
lower-precedence copy; do not duplicate values there or you will silently shadow Vault).

**Notes.**

- Authentication defaults to `--auth instance_principal` (`OCI_VAULT_AUTH`). The dynamic group
  created by the Terraform `vault` module authorises the VM. `oci` CLI missing produces
  `Error: 'oci' CLI is required to fetch OCI Vault secrets.`
- Secrets named in `OCI_VAULT_REQUIRED_SECRETS` abort the run when unreadable; the rest are
  skipped with `- skipped ENV (Vault secret … not present/readable)`.
- `OCI_VAULT_SECRET_MAP` (format `ENV_VAR=secret-name-or-ocid,...`) replaces the whole default
  map if you renamed something.
- `/dev/shm` is cleared on VM reboot; the deploy script must run again before the container
  starts, or it will boot with blank secrets.

---

## 3. HTTP `429` from the API

Every 429 carries `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining` and
`X-RateLimit-Reset` (epoch seconds), plus a JSON body whose `code` and `dimension` identify the
cause (`core/usage_store.py::QuotaExceeded`, handled in `main.create_app`).

| Body | Reason | Meaning | Fix |
|---|---|---|---|
| `code: "QUOTA_EXCEEDED"`, `dimension: "sessions" \| "turns" \| "tokens"` | `quota` | Hourly budget spent for `user:<id>` or `guest:<ip>` | Wait for `X-RateLimit-Reset`, or let the caller attach their own key (BYOK) |
| `code: "RATE_LIMITED"`, `dimension: "turns"`, `scope: "per_account" \| "per_ip"` | `pacing` | Per-subject GCRA burst exceeded (`FREE_TIER_TURN_PACER_BURST=3` over `…_INTERVAL_SECONDS=15`) | Expect `Retry-After` seconds between turns |
| `code: "RATE_LIMITED"`, `dimension: "global_llm"`, `scope: "global"` | `global_pacing` | Shared Layer-2 queue saturated | Only if `GLOBAL_LLM_PACER_INTERVAL_SECONDS > 0`; raise it or wait |
| `code: "RATE_LIMITED"`, `dimension: "auth"` | quota or pacing on the auth bucket | Login/signup attempts per IP (`AUTH_RATE_LIMIT_PER_HOUR=30`, burst 3 / 15 s) | Wait; check `ip:<addr>` counters |

Defaults (`config.py`): `FREE_TIER_SESSIONS_PER_HOUR=5`, `FREE_TIER_TURNS_PER_HOUR=20`,
`FREE_TIER_TOKENS_PER_HOUR=200000`.

**Tuning.**

- Raise hourly ceilings with `FREE_TIER_TURNS_PER_HOUR`, `FREE_TIER_SESSIONS_PER_HOUR`,
  `FREE_TIER_TOKENS_PER_HOUR`.
- Tune GCRA with `FREE_TIER_TURN_PACER_BURST` (B) and `FREE_TIER_TURN_PACER_INTERVAL_SECONDS` (T).
  `B=1` is strict zero-burst; `T<=0` or `B<=0` disables the pacer (`PacerConfig.enabled`).
- The global pacer is off by default (`GLOBAL_LLM_PACER_INTERVAL_SECONDS=0.0`); the default burst
  is `10` and its pacer row is stored under subject `global:llm`.
- **Bypass:** a request is metered only when `DEPLOYMENT_MODE=cloud` **and** the request is not
  BYOK. `use_byok` becomes true when the caller sends `X-LLM-API-Key` (or selects `ollama`), so
  budget, pacers and token accounting are all skipped. A case with a per-aspect
  (`X-Analyzer-*` / `X-Interviewer-*` / `X-Vision-*`) or OpenJev header only still spends the
  server's free-tier budget. Local installs are never metered.
- Counters are durable in `usage_quotas` and pacers in `rate_limit_pacers`, so restarting the
  container does **not** reset a 429. To clear them for a local/staging database, use the test-only
  `UsageStore().reset()` (it deletes both tables).
- Inspect server truth with `GET /interview/usage`, which returns `turns_*`, `sessions_*`,
  `tokens_*` and `reset_at` for the caller's subject.

---

## 4. Cloud boot fails with `RuntimeError` about `AUTH_JWT_SECRET`

**Symptom.** The container restarts in a loop; logs show
`RuntimeError: AUTH_JWT_SECRET is required in cloud mode: it signs access tokens and guest session
tokens. Store it in OCI Vault as designdojo-auth-jwt-secret.`

**Cause.** This is a deliberate fail-closed guard. `main.py` evaluates
`settings.resolved_auth_jwt_secret` at import time whenever `DEPLOYMENT_MODE=cloud`. Local mode
generates an ephemeral dev secret (with a warning); cloud never falls back silently.

**Fix.** Seed the secret as Plain-Text under the name `<prefix>-auth-jwt-secret`, re-run
`fetch_vault_secrets.sh`, and restart. In `.env.cloud.example` the variable is intentionally blank
because the Vault env file supplies it. To generate a value:
`python -c "import secrets; print(secrets.token_urlsafe(48))"`.

Rotating the secret invalidates existing access tokens, refresh tokens and guest tokens; browsers
holding a guest token silently restart the session on the next `401` (`dojo-app.tsx` clears the
token and retries `/interview/start`).

---

## 5. Diagram upload returns `413` or `400`

**`413`.** Two independent ceilings:

| Layer | Limit | Source |
|---|---|---|
| Backend | `OBJECT_STORAGE_MAX_BYTES` = `4194304` (4 MiB) | `config.py`, enforced by `validate_image_bytes()` and a `Content-Length` pre-check in `POST /interview/{id}/attachments` |
| Caddy | `request_body { max_size 6MB }` | `infrastructure/ingress/caddy/Caddyfile`, `designdojo_routes` snippet |

A file over 4 MiB but under 6 MB returns the backend's
`413 Images must be at most 4194304 bytes.` A file over 6 MB is rejected by Caddy first and never
reaches FastAPI. The frontend applies the same 4 MiB check before upload (`ChatComposer.tsx`,
`MAX_IMAGE_BYTES = 4 * 1024 * 1024`) and shows an inline message instead of sending.

Fix: compress or split the diagram below 4 MiB, or raise `OBJECT_STORAGE_MAX_BYTES` **and** the
Caddy `max_size` together (Caddy must stay above the backend ceiling).

**`400`.** Magic-byte rejection — declared content type is never trusted:

| Body | Trigger |
|---|---|
| `Only PNG, JPEG and WebP images are supported.` | Bytes are not `\x89PNG\r\n\x1a\n`, `\xff\xd8\xff`, or `RIFF….WEBP` |
| `The uploaded file is empty.` | Zero-length body |
| `Invalid attachment id.` | `attachment_id` is not `<32 hex>.<png\|jpg\|webp>` |
| `session_id contains …` | Session id with `/`, `\`, `..`, whitespace or control characters |

This also catches a screenshot pasted through a clipboard bridge that reports `image/png` but
delivers, say, a BMP bitmap; re-encode it as PNG/JPEG/WebP.

---

## 6. Local `pytest backend/tests` fails with `401` / `403`

**Symptom.** Tests that start sessions or fetch traces fail with `401 Missing bearer token.` or
`403` while the same calls work in the browser.

**Cause.** The root `.env` of a developer checkout can set `AUTH_ENABLED=true` (this repo's does).
`_resolve_env_files()` loads `<repo>/.env` for a source checkout, and
`Settings.resolved_auth_enabled` honours the explicit value over the deployment-mode default, so
`session_ownership_enforced` turns on and every session route now demands an identity.

**Fix.** Run the gates with explicit environment overrides (process env beats `.env`):

```powershell
$env:LLM_PROVIDER = "mock"
$env:AUTH_ENABLED = "false"
.venv\Scripts\python.exe -m pytest backend/tests -q
```

`LLM_PROVIDER=mock` is also set by `backend/tests/conftest.py`, but the auth flag is not — set it
yourself. Never edit `.env` down for a test run; other tools depend on it. Remember to clear the
variable in a new shell if you want the local app to test auth again.

---

## 7. Cloud BYOK is rejected as an unsafe URL

**Symptom.** Saving a custom model base URL or an OpenJev verifier URL returns `422`, for example
`Host '10.0.1.50' is blocked in cloud mode (non-public address).` or
`Cloud mode requires an https:// URL for custom LLM endpoints`.

**Cause.** `validate_outbound_url()` (`core/url_guard.py`) enforces strict anti-SSRF in cloud
mode:

1. `https://` only, no `user:pass@` in the URL.
2. `localhost`, `localhost.localdomain` and hosts ending `.local`, `.internal`, `.localhost`,
   `.home.arpa`, `.lan` are refused.
3. Literal IPs are refused when private, loopback, link-local (including cloud metadata),
   multicast, reserved or unspecified — including IPv4-mapped IPv6.
4. The five official hosts (`api.openai.com`, `openrouter.ai`, `api.anthropic.com`,
   `generativelanguage.googleapis.com`, `api.groq.com`) are allowlisted.
5. Any other host is DNS-resolved and **every** address must be publicly routable.
6. `kind="llm"` + `provider="ollama"` is refused because the server cannot reach the caller's
   machine.

`TRUSTED_PRIVATE_HOSTS` is read only by the **local-mode** helper `is_private_or_local_url()` and
by `get_llm_client()`'s "no key needed" check. It cannot whitelist a private address in cloud
mode, so listing the host there will not help.

**Fix.** In cloud, point BYOK at a public HTTPS endpoint with a valid certificate. A self-hosted
GPU box behind the Split-Tunnel VPN is a **local-mode** feature: run `designdojo serve` on a
workstation, set `TRUSTED_PRIVATE_HOSTS=<host>`, or rely on the built-in detection of RFC1918 /
CGNAT (`100.64.0.0/10`) / `*.ts.net` endpoints. Remember the key-isolation rule: a custom base URL
or a provider switch must also carry its own API key.

### Split-tunnel VPN drops on the cloud VM

If the self-hosted model becomes unreachable intermittently, the `uit-split` OpenVPN link is
dropping. The watchdog (`infrastructure/vpn/uit-vpn-watchdog.sh`, run by
`uit-vpn-watchdog.timer` every 2 minutes after a 90 s boot delay) does two things:

```text
1. if the default route has leaked onto tun* -> systemctl stop openvpn-client@uit-split.service
2. if GET http://192.168.20.166:8080/health fails (5 s timeout) -> restart the service
```

Check it with:

```bash
systemctl status uit-vpn-watchdog.timer
journalctl -u uit-vpn-watchdog.service -n 50
ip route show default            # must NOT name a tun* device
ip route get 192.168.20.166      # must show 'dev tun'
/usr/local/sbin/uit-vpn-watchdog.sh   # run by hand to see the probe result
```

Overrides live in `/etc/default/uit-vpn-watchdog` (`VPN_NAME`, `LLM_VPN_IP`, `LLM_VPN_PORT`,
`VPN_PROBE_URL`). If `setup-split-vpn.sh` aborted with `does NOT contain 'route-nopull'`, the
client config would hijack `0.0.0.0/0` and cut SSH; copy `uit-split.conf.example` and keep
`route-nopull` plus `pull-filter ignore "redirect-gateway"`. The setup script also arms a
180-second dead-man rollback (`designdojo-vpn-rollback`) before starting the VPN, so a bad route
stops itself.

---

## 8. Quick reference

| Symptom | First check |
|---|---|
| Panel replies look canned | `LLM_PROVIDER` is `mock` or no key is attached. |
| "Model unreachable — offline fallback used" | Provider key, base URL, or `LLM_TIMEOUT_SECONDS` (30 s). |
| `POST /api/config` returns `403` | Expected in cloud mode; use BYOK headers instead. |
| `Auth` routes return `404` | `AUTH_ENABLED` is unset/`false` on this deployment. |
| Share link says "invalid or has expired" | Revoked, past `AUTH_SHARE_TOKEN_DAYS` (30 days), or missing token. |
| Traces return `403` | Traces are owner-only and never accept share tokens. |
| Port already in use | `designdojo web` moved to the next free port and printed the URL. |
