# DesignDojo — Security and Quotas

DesignDojo runs in two trust models. A **local** install is single-user: there are no accounts,
the session id is the capability, and the user supplies their own model credentials. A
**cloud** deployment is multi-tenant: every session has an owner, credentials are never stored
server-side, outbound URLs are validated, and Free Tier traffic is metered. This document
describes the controls as implemented.

- Authentication primitives: `core/auth.py`, `core/session_access.py`
- Request identity and session authorisation: `core/dependencies.py`
- BYOK headers: `core/credentials.py` · SSRF guard: `core/url_guard.py`
- Quotas and pacing: `core/usage_store.py`, `core/rate_limiter.py`
- Deployment boundary: `infrastructure/ingress/caddy/Caddyfile`,
  `infrastructure/deploy/docker-compose.yml`,
  `infrastructure/deploy/scripts/fetch_vault_secrets.sh`

Related: [API and Streaming](./API_AND_STREAMING.md) lists the status codes each control
produces; [Data and Storage](./DATA_AND_STORAGE.md) describes the quota tables.

---

## 1. Authentication and identity

### Two modes, one switch

`Settings.session_ownership_enforced` is `True` whenever `DEPLOYMENT_MODE=cloud`, or when
`AUTH_ENABLED` is explicitly set. Only then is a request identity required; a packaged local
install stays ownerless.

`Settings.resolved_auth_enabled` decides whether the `/auth/*` routes exist at all. Cloud
defaults it on; local defaults it off (and the routes then return `404`).

### Signing secret

`AUTH_JWT_SECRET` is a symmetric HS256 secret that signs both account access tokens and guest
tokens. In local mode, if it is unset the process generates an ephemeral development secret and
logs a warning. In cloud mode a missing secret raises at startup (fail-closed): there is no
silent fallback that would let every restart invalidate or forge tokens. The production value
is injected from OCI Vault as `designdojo-auth-jwt-secret` (§5).

### Tokens

| Token | Format | Lifetime (default) | Stored as |
|---|---|---|---|
| Access | HS256 JWT, claims `sub` (user id), `iat`, `exp`, `jti`, `type: "access"` | `AUTH_ACCESS_TOKEN_MINUTES` = **15 minutes** | Not stored; verified by signature and expiry |
| Refresh | Opaque `secrets.token_urlsafe(48)` | `AUTH_REFRESH_TOKEN_DAYS` = **30 days** | SHA-256 hex in `refresh_tokens`, with `family_id`, `replaced_by`, `revoked_at`, user agent and IP |
| Guest | HS256 JWT, `type: "guest"`, subject is a UUID guest id | `AUTH_GUEST_TOKEN_DAYS` = **30 days** | Not stored; the session row keeps `guest_id` |
| Share | Opaque `secrets.token_urlsafe(32)` | `AUTH_SHARE_TOKEN_DAYS` = **30 days** | SHA-256 hex in `interview_active_sessions.share_token_hash` + ISO `share_expires_at` |

Passwords are hashed with scrypt (`N=2^14`, `r=8`, `p=1`, 32-byte key, 16-byte random salt) and
verified in constant time.

Refresh tokens **rotate** on every use: a refresh returns a new pair, marks the old token
`replaced_by`, and revokes the whole family if a superseded token is presented again ("Refresh
token reuse detected; session revoked.", `401`). The browser coalesces concurrent refreshes so a
rotating token is never replayed.

Guest tokens can own sessions but can never authenticate an account: `identity_from_token()`
maps `type: "guest"` to a guest identity only, and `POST /auth/claim-guest` rejects an access
token presented in the `guest_token` field. History surfaces are account-only: `/interview/sessions`,
`/interview/sessions/lookup` and every `/api/traces` route return `403` for a guest token, so a
lost or rotated guest token cannot expose old sessions or traces. Guests keep access to the
session they are currently running (`/interview/{sid}`, turns, attachments, scorecard).

### Guest adoption

An anonymous cloud start mints a guest identity and returns a `guest_token`. Once the visitor
signs up or logs in, `POST /auth/claim-guest {guest_token}` (with the user's access token)
reassigns the guest's sessions to the account and returns `{claimed, status}`. The call is
idempotent — repeating it claims nothing further — so a double submit or a retry is harmless.
Only the guest identity that owns a session can transfer it.

### Session authorisation

Every session-scoped route calls one function, `authorize_session_or_403()`, which delegates to
`session_access.authorize_session()`:

```text
local / no ownership      → allowed (the session id is the capability)
owner matches             → allowed
write == False and share token matches and not expired → allowed, read-only
anything else             → AccessDenied → HTTP 403 DENIED_DETAIL
```

Details that matter:

- **Uniform denial.** A missing session, someone else's session and an unowned legacy session
  all return the same `403` and message, so responses cannot be used to enumerate session ids.
- **Read vs write.** A share token grants reads only; turns, rewind, compaction, rename/pin,
  share creation/revocation and deletion require ownership.
- **Constant-time comparison.** Owner ids and share-token hashes are compared with
  `hmac.compare_digest`.
- **Expiry checked on read.** A share link whose ISO expiry is in the past is refused even if
  the hash was never cleared; revoking (DELETE) removes the hash outright.
- **Traces are owner-only.** Trace routes never accept a share token, because traces contain
  prompts and internal reasoning.
- **Malformed tokens fail loudly.** A non-bearer scheme or an invalid/expired bearer token is
  `401`; it is never downgraded to "anonymous".

### Password and account guards

Signup validates the e-mail shape (`422`), enforces `AUTH_PASSWORD_MIN_LENGTH` (default 8,
`422`) and returns `409` for an existing address (including a unique-index race). Login returns
`401` for wrong credentials and `403` for a disabled account. Account routes are throttled per
IP in cloud mode (`AUTH_RATE_LIMIT_PER_HOUR`, default 30, plus GCRA pacing) — §4.3.

---

## 2. Bring-your-own-key without persistence

The hosted service never stores a user's model credentials.

| Layer | Behaviour |
|---|---|
| Browser storage | `lib/byok-storage.ts` keeps the BYOK configuration in `sessionStorage` under `designdojo_byok_session_v1`, so it dies with the tab. In `local` mode `buildRequestAuthHeaders()` returns `{}` and the backend reads the user's own config file |
| Transport | In cloud mode the UI sends the credentials as request headers (`X-LLM-*`, `X-Analyzer-*`, `X-Interviewer-*`/`X-Renderer-*`, `X-Vision-*`, `X-Jev-*`) |
| Backend | `extract_request_credentials()` produces an immutable, frozen `RequestCredentials` dataclass that lives only for the request. Its `__repr__` reports `has_llm_key=True/False`, never the key |
| Scoping | The service binds it to the `_active_request_credentials` `ContextVar` with `scoped_request_credentials()` for exactly one turn, and resets it in `finally` — so concurrent requests cannot see each other's keys |
| Consumption | `get_llm_client(task=...)` prefers the request-scoped credentials over `Settings` |

Server-side configuration writes are disabled in cloud mode: `POST /api/config` returns **403**
("Server-side config persistence is disabled in cloud mode"), and `ConfigService` also strips
keys and private URLs from what `GET /api/config` and `POST /api/config/models` return.

The OpenRouter OAuth flow is a browser-side PKCE exchange: the code verifier lives in
`sessionStorage`, the S256 challenge is built with Web Crypto, and the resulting scoped key is
exchanged directly with OpenRouter — it never passes through the DesignDojo backend.

---

## 3. SSRF defense and key isolation

Any user-supplied endpoint (a custom model base URL or an OpenJev verifier URL) is validated by
`validate_outbound_url(raw_url, deployment_mode, kind, provider)`.

### Local mode

Only the scheme is enforced (`http://` or `https://`) and embedded credentials are rejected.
Private, LAN, VPN (including Tailscale `100.64.0.0/10` and `*.ts.net`) and SSH-forwarded
endpoints are legitimate self-hosted models, so they are allowed. `TRUSTED_PRIVATE_HOSTS` lets
local mode name additional private hosts explicitly.

### Cloud mode (strict)

1. Scheme must be `https://`.
2. Embedded `user:pass@` credentials are rejected.
3. Loopback names are rejected: `localhost`, `localhost.localdomain`, and any host ending in
   `.local`, `.internal`, `.localhost`, `.home.arpa`, `.lan`.
4. Literal IPv4/IPv6 addresses are classified immediately and rejected when private, loopback,
   link-local (including cloud metadata), multicast, reserved or unspecified — including
   IPv4-mapped IPv6 forms.
5. The official provider hosts are allowlisted:
   `api.openai.com`, `openrouter.ai`, `api.anthropic.com`, `generativelanguage.googleapis.com`,
   `api.groq.com`.
6. Any other hostname is resolved, and **every** returned address must be publicly routable;
   an unresolvable or partially private host is refused.
7. `kind="llm"` with `provider="ollama"` is refused outright — the host cannot reach a user's
   local model.

Every violation is `HTTP 422` with a specific reason.

### Key isolation (C-03)

A provider key must never follow a request to an endpoint it does not belong to:

- `Settings.resolve_task_target()` compares the per-aspect `base_url` origin with the primary
  origin. If they differ, the primary key is **not** attached unless the aspect supplies its own
  key.
- `get_llm_client()` repeats the check for request-scoped BYOK: an aspect override that points
  at a different origin, or switches to a different provider without its own key, gets
  `eff_key = ""`.
- Header validation independently rejects `X-LLM-Base-URL` without `X-LLM-API-Key`, and a
  per-aspect custom URL without that aspect's key.

The practical rule for callers: **a custom endpoint or a provider switch always needs its own
key.**

---

## 4. Free Tier quotas and pacing

The Free Tier is metered per **subject**, not per connection:

| Caller | Subject key |
|---|---|
| Signed-in user | `user:<id>` — carries across devices and IPs |
| Anonymous | `guest:<client-ip>` — rotating a guest token does not reset the budget |
| Pre-identity routes (auth) | `ip:<client-ip>` |

Order matters: the IP is only trusted because the app is bound to loopback behind Caddy (§6).

### 4.1 Hourly budgets

| Bucket | Setting | Default |
|---|---|---|
| Sessions | `FREE_TIER_SESSIONS_PER_HOUR` | 5 |
| Turns | `FREE_TIER_TURNS_PER_HOUR` | 20 |
| Tokens | `FREE_TIER_TOKENS_PER_HOUR` | 200 000 |

Each bucket keeps durable hourly counters in `usage_quotas`, incremented in the same write
transaction that enforces the limit, so concurrent turns cannot race past a cap and a restart
does not hand out a fresh allowance. Sessions are charged on `/interview/start`, and turns on
`/interview/turn` and `/interview/{id}/turns/stream`. Token spend is recorded from the finished
turn's real `total_tokens`. Demo sessions are excluded from quota.

### 4.2 GCRA pacing

Hourly caps alone still allow a burst that saturates the model host, so turn admission also
applies a per-subject **GCRA leaky-bucket pacer** (`FREE_TIER_TURN_PACER_BURST` default 3,
`FREE_TIER_TURN_PACER_INTERVAL_SECONDS` default 15), and an optional **Layer-2 global pacer**
across all Free Tier users (`GLOBAL_LLM_PACER_BURST` default 10,
`GLOBAL_LLM_PACER_INTERVAL_SECONDS` default `0.0` = **disabled**). Pacer state is durable
(`rate_limit_pacers.tat_ms`) and, on MySQL, read `FOR UPDATE`, so pacing survives restarts and
holds across workers.

Set `GLOBAL_LLM_PACER_INTERVAL_SECONDS` to a positive value to switch the shared queue on.

### 4.3 Authentication pacing

Auth routes use their own counters (`period_type = "auth_hour"`) and pacer
(`AUTH_RATE_LIMIT_BURST` default 3, `AUTH_RATE_LIMIT_INTERVAL_SECONDS` default 15), so a login
storm is throttled without spending an interview turn.

### 4.4 Responses

A rejected request is `HTTP 429` with:

```http
Retry-After: 12
X-RateLimit-Limit: 20
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1765000800
```

and a machine-readable body whose `code`, `dimension` and `reason` identify the cause:

| Reason | `code` | `dimension` | Trigger |
|---|---|---|---|
| `quota` | `QUOTA_EXCEEDED` | `turns` \| `sessions` \| `tokens` | An hourly budget is spent |
| `quota` (auth bucket) | `RATE_LIMITED` | `auth` | Auth hour budget is spent |
| `pacing` | `RATE_LIMITED` | the bucket | Per-subject GCRA burst exceeded |
| `global_pacing` | `RATE_LIMITED` | `global_llm` | The shared Layer-2 queue is saturated |

Quota bodies advertise `upgrade_options: ["byok", "pro"]`; pacing bodies advertise `["byok"]`.
Successful metered responses carry the `X-RateLimit-*` headers too, and `/interview/usage`
returns the server-truth snapshot the UI's usage meter renders.

### 4.5 BYOK is exempt

A request is metered only when the deployment is cloud **and** the request is not BYOK:

```python
def _uses_free_tier(settings, credentials) -> bool:
    return settings.deployment_mode == "cloud" and not (credentials and credentials.use_byok)
```

`use_byok` becomes true when the caller supplies their own key (or uses `ollama`). Those turns
skip the session/turn budgets, the pacers and the token accounting entirely, because the
caller pays the model provider directly.

---

## 5. Secrets at rest and in the process

Production secrets are fetched from **OCI Vault** at deploy time by
`infrastructure/deploy/scripts/fetch_vault_secrets.sh`:

- Authentication uses the VM's **OCI Instance Principal** (`--auth instance_principal`), so no
  static OCI API key has to live on disk.
- Each secret is read with `oci secrets secret-bundle get … --stage CURRENT` (by name via
  `get-secret-bundle-by-name`), base64-decoded, and rejected if it contains a newline.
- The output is written with `umask 077` to a temporary file, `chmod 600`, then atomically moved
  to **`/dev/shm/designdojo-vault.env`** — a RAM-backed tmpfs, so the secrets never touch disk.
- `docker-compose.yml` loads it as an extra `env_file` (`${VAULT_SECRETS_FILE:-/dev/null}`).
- Secrets listed in `OCI_VAULT_REQUIRED_SECRETS` abort the script when missing; optional ones are
  skipped with a warning.

Default secret names (prefix `designdojo`): `designdojo-openrouter-api-key`,
`-openai-api-key`, `-gemini-api-key`, `-anthropic-api-key`, `-groq-api-key`,
`-analyzer-api-key`, `-interviewer-api-key`, `-vision-api-key`, `-jev-api-key`,
`-langchain-api-key`, `-database-url`, `-auth-jwt-secret`, `-object-storage-access-key-id`,
`-object-storage-secret-access-key`. Each is mapped to the matching environment variable
(`OPENROUTER_API_KEY`, `DATABASE_URL`, `AUTH_JWT_SECRET`, `OBJECT_STORAGE_ACCESS_KEY_ID`, …).

Inside the application, secrets are scrubbed before they reach a log line or a trace: every span
attribute, error string and user message passes through `redact_secrets`, and the BYOK carrier
prints only presence flags.

---

## 6. The reverse-proxy boundary

The cloud deployment deliberately does not expose the app directly.

### Compose (`infrastructure/deploy/docker-compose.yml`)

```yaml
ports:
  - "127.0.0.1:8000:8000"
security_opt:
  - no-new-privileges:true
mem_limit: 2g
```

Binding to `127.0.0.1` is a security control, not a convenience. The quota subject for anonymous
callers is derived from `X-Forwarded-For` (first hop) or the socket peer. If port 8000 were
publicly reachable, a client could connect directly and spoof `X-Forwarded-For` to switch
subjects and escape its budget. Because the app is reachable only from the proxy, only the
proxy can set that header.

The app container attaches to an internal network and the external `vm-ingress` network shared
with `vm-caddy`; `init: true` reaps child processes and the health check probes
`http://127.0.0.1:8000/health`.

### Caddy (`infrastructure/ingress/caddy/Caddyfile`)

| Control | Setting |
|---|---|
| Request body cap | `request_body { max_size 6MB }` (4 MiB upload plus envelope) |
| Framing | `X-Frame-Options: DENY` |
| Headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `-Server` |
| Client IP trust | `trusted_proxies static private_ranges` + `client_ip_headers CF-Connecting-IP X-Forwarded-For X-Real-IP`, so a Cloudflare tunnel forwards the real visitor IP but arbitrary public clients cannot |
| Upstream | `{$DESIGNDOJO_UPSTREAM:designdojo-app:8000}`; `/health` handled separately |
| Streaming | `/interview/*/turns*` flushed immediately (`flush_interval -1`), 180 s read/response timeouts; other routes 120 s |
| Compression | `encode zstd gzip` |

The dedicated `DESIGNDOJO_DOMAIN` site and the primary fallback site both import the same
`designdojo_routes` fragment, so the controls apply on every hostname that reaches the app.

---

## 7. Control summary

| Threat | Control |
|---|---|
| Foreign session access | Uniform `403` from `authorize_session`; ownership or an unexpired share token required |
| Share-link privilege escalation | Share tokens are read-only; never turns, writes, traces or deletion |
| Session enumeration | Identical denial for missing, foreign and unowned sessions |
| Stolen access token | 15-minute lifetime; refresh rotation with family revocation on reuse |
| Guest-token abuse | Guest tokens cannot authenticate; adopting sessions requires a real access token |
| Key exfiltration to a hostile endpoint | Custom URLs require the caller's own key; origin/provider change drops the inherited key |
| SSRF to internal services or metadata | Cloud requires HTTPS, blocks loopback/private/link-local/reserved, resolves and checks every address, allowlists provider hosts |
| Credential persistence | `sessionStorage` plus a per-request `ContextVar`; `POST /api/config` returns `403` in cloud |
| Secret leakage in logs/traces | `redact_secrets` on every span attribute, error and message; secrets loaded into tmpfs |
| Forged signing key | `AUTH_JWT_SECRET` required in cloud; startup fails without it |
| Free Tier exhaustion and bursts | Durable hourly quotas plus GCRA pacing per subject, optional global queue; `429` with `Retry-After` |
| Quota bypass via header spoofing | App bound to `127.0.0.1`; only Caddy can set the client IP headers |
| Oversized payloads | 6 MB proxy cap, 4 MiB image ceiling, magic-number validation |
