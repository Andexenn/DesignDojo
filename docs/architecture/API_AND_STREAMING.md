# DesignDojo — API and Streaming

All routes are registered by `api/router.py`, which includes six v1 routers. There is no
`/api/v1` URL prefix: paths are mounted exactly as listed below. Interactive OpenAPI docs are
available at `/docs` on a running server.

- Pipeline that these routes drive: [System Architecture](./SYSTEM_ARCHITECTURE.md)
- Authorisation, quotas and BYOK rules: [Security and Quotas](./SECURITY_AND_QUOTAS.md)

Legend: `open` = no identity required · `identity` = session identity required when
`session_ownership_enforced` (cloud, or local with auth enabled) · `owner` = owner only for
writes; a valid share token also grants reads where noted.

---

## 1. System (`api/v1/system.py`)

| Method | Path | Auth | Response |
|---|---|---|---|
| `GET` | `/health` | open | `{"status": "healthy"}` |
| `GET` | `/api/benchmarks` | open | Benchmark summary object from `constants/benchmarks.py` |

`/health` is also the container and Caddy health endpoint.

---

## 2. Problems (`api/v1/problems.py`)

| Method | Path | Auth | Response |
|---|---|---|---|
| `GET` | `/interview/problems` | open | `ProblemListResponse` |

`ProblemListResponse` contains `problems` (the kata ids) and `details`, one `ProblemDetail` per
kata: `id`, `title`, `belt`, `belt_range {floor, ceiling}`, `floor_belt`, `ceiling_belt`,
`difficulty`, `prompt`, `canonical_architecture`.

---

## 3. Authentication (`api/v1/auth.py`)

Cloud-only. Every route below carries `_require_auth_enabled`, so on a deployment where
`resolved_auth_enabled` is false they return **`404`** `"Authentication is not enabled on this
deployment."`. In cloud mode each of these routes also charges the `auth` quota bucket per
client IP (hourly limit `AUTH_RATE_LIMIT_PER_HOUR`, default 30, with GCRA pacing).

| Method | Path | Auth | Status | Notes |
|---|---|---|---|---|
| `POST` | `/auth/signup` | open | `201` | Body `SignupRequest` → `TokenPair`. `422` invalid e-mail or password shorter than `AUTH_PASSWORD_MIN_LENGTH`; `409` e-mail already registered |
| `POST` | `/auth/login` | open | `200` | Body `LoginRequest` → `TokenPair`. `401` invalid credentials, `403` disabled account |
| `POST` | `/auth/refresh` | open | `200` | Body `RefreshRequest` → `TokenPair`. Rotates the refresh token; `401` for invalid, reused (family revoked) or expired tokens |
| `POST` | `/auth/logout` | open | `204` | Body `RefreshRequest`; revokes the refresh token |
| `POST` | `/auth/claim-guest` | bearer | `200` | Body `ClaimGuestRequest {guest_token}` → `ClaimGuestResponse {claimed, status}`. Idempotent. `401` when the bearer token is missing/invalid or the guest token is not a `guest` token |
| `GET` | `/auth/me` | bearer | `200` | `UserOut {user_id, email, display_name, created_at}`. `401` when missing or invalid |

`TokenPair` is `{access_token, token_type: "bearer", expires_in, refresh_token}`. Access tokens
are HS256 JWTs (`type: "access"`); refresh tokens are opaque URL-safe secrets stored only as
SHA-256 hex.

---

## 4. Interview (`api/v1/interview.py`)

Router prefix: `/interview`.

### Lifecycle and reads

| Method | Path | Auth | Status | Body / Response |
|---|---|---|---|---|
| `POST` | `/interview/start` | open / identity | `200` | `StartInterviewRequest {problem?, target_belt?, demo_stage?}` → `StartInterviewResponse`. In cloud, an anonymous start returns a `guest_token` the client must send back as a bearer token. `400` unknown kata or demo stage |
| `POST` | `/interview/turn` | owner | `200` | `TurnRequest` → `TurnResponse` (non-streaming) |
| `POST` | `/interview/{session_id}/turns/stream` | owner | `200` SSE | `TurnRequest` → `text/event-stream` (see §5) |
| `GET` | `/interview/sessions` | account | `200` | `?limit` (default 50) → `SessionListResponse`. Guests get `403`; history is account-only |
| `POST` | `/interview/sessions/lookup` | account | `200` | `SessionLookupRequest {session_ids}` (max 50) → `SessionListResponse`. Foreign ids are filtered out; guests get `403` |
| `GET` | `/interview/usage` | open / identity | `200` | `UsageResponse` |
| `GET` | `/interview/{session_id}` | identity + optional `share_token` query | `200` | `InterviewSessionResponse {session_id, state, checkpoints}` |
| `PATCH` | `/interview/{session_id}` | owner | `200` | `UpdateSessionRequest {title?, pinned?}` → `SessionMetadataResponse` |
| `POST` | `/interview/{session_id}/rewind` | owner | `200` | `RewindRequest {turn_count ≥ 2}` → `InterviewSessionResponse` |
| `POST` | `/interview/{session_id}/compact` | owner | `200` | `?prune_checkpoints=false` → compaction summary object |
| `DELETE` | `/interview/{session_id}` | owner | `200` | Deletes checkpoints, active session, idempotency rows, traces and stored attachments |

### Sharing

| Method | Path | Auth | Status | Notes |
|---|---|---|---|---|
| `POST` | `/interview/{session_id}/share` | owner | `200` | Returns `{session_id, share_token, expires_at}`. Calling again rotates the token. `404` if the session is missing |
| `DELETE` | `/interview/{session_id}/share` | owner | `204` | Clears the stored token hash |
| `GET` | `/interview/shared/{token}` | open | `200` | `SharedScorecardResponse`. `404` invalid/expired token or missing session; `409` scorecard not finished yet |

`SharedScorecardResponse` is `{kata, title, belt, total_score, status, dimensions{}, strengths,
weaknesses, evidence[{rubric, turn, quote}]}` — never the transcript or traces.

### Attachments

| Method | Path | Auth | Status | Notes |
|---|---|---|---|---|
| `POST` | `/interview/{session_id}/attachments` | owner | `201` | Raw image body; `X-Attachment-Name` header carries the display name. Returns `ImageAttachmentRef` |
| `GET` | `/interview/{session_id}/attachments/{attachment_id}` | identity + optional `share_token` query (max 512 chars) | `200` | Returns the stored bytes with `Cache-Control: private, no-store`, `Vary: Authorization` and `X-Content-Type-Options: nosniff` |

Upload validation, in order:

1. Session authorisation (`403`, uniform denial).
2. Session existence (`404`).
3. `Content-Length` above `OBJECT_STORAGE_MAX_BYTES` → **`413`**.
4. Magic-number validation of the bytes; an unrecognised or empty image → **`400`**; too large
   → **`413`**.
5. An invalid session id or attachment id cannot produce a safe object key → **`400`**.

Success returns `ImageAttachmentRef {name, media_type, attachment_id, object_key, size_bytes}`;
the download route maps a missing object to `404` and an unparseable id to `400`.

### Authorisation summary

Every session route funnels through one helper. In cloud mode a missing, foreign or unowned
session yields the same **`403`** (`"You do not have access to this interview session."`), so a
caller cannot probe which ids exist. A malformed or expired bearer token is **`401`**, never a
silent downgrade to anonymous. A share token grants **read-only** access to that one session —
it never enables turns, compaction, metadata changes, deletion, or trace reads. The shared
scorecard route is the one public read that needs no token at all.

### Request and response models (`models/state.py`)

```text
StartInterviewRequest   { problem?: str = "url-shortener", target_belt?: str, demo_stage?: str }
StartInterviewResponse  { session_id, message, state: InterviewState, guest_token?: str }

TurnRequest  { session_id, user_message = "", whiteboard?: str, client_turn_id?: str,
               action: "chat"|"request_wrap_up"|"confirm_provisional"|"advance_stage" = "chat",
               attachments: ImageAttachment[] (max 1), regenerate_turn?: int ≥ 1 }
TurnResponse { session_id, speaker: AgentId, response: str, state: InterviewState }

ImageAttachment    { name, media_type: png|jpeg|webp, data_url?: "data:image/…", attachment_id? }
ImageAttachmentRef { name, media_type, attachment_id?, object_key?, size_bytes? }
```

`InterviewState.route` carries UI-facing metadata: `turn_messages` (the bubbles produced by the
current turn) and `suggested_replies` (2–4 engine-computed quick replies for the composer). Both
ride along on every response that returns `state` — start, turn, the SSE `done` frame and a
reloaded session — so the client never re-derives interview rules.

An attachment **must** carry either an inline `data_url` or a pre-uploaded `attachment_id`.
`client_turn_id` makes a turn idempotent: replaying it returns the stored speaker and response
without running the pipeline again. `regenerate_turn` re-runs an existing turn from its
pre-turn checkpoint instead of appending a new one.

---

## 5. Streaming contract (`services/turn_stream.py`)

`POST /interview/{session_id}/turns/stream` returns `text/event-stream; charset=utf-8`:

| Header | Value |
|---|---|
| `Cache-Control` | `no-cache, no-store, no-transform` |
| `X-Accel-Buffering` | `no` |
| plus | the quota headers (`X-RateLimit-*`) when the request is metered |

The body is strict WHATWG Server-Sent Events. Each frame is `event: <name>\ndata:
<single-line JSON>\n\n`; the payload is serialised with `ensure_ascii=False` and no spaces.

### Frame sequence

```text
retry: 3000
                                  ← first frame, lets EventSource reconnect
event: agent_status
data: {"step":"analyzing","detail":"Reading your answer and the whiteboard..."}

event: agent_status
data: {"step":"routing","detail":"Deciding who speaks next…"}

event: agent_status
data: {"step":"routing","detail":"Routing to the Data Architect…","speaker":"architect"}

event: agent_status
data: {"step":"rendering","detail":"Data Architect is drafting a reply…","speaker":"architect"}

event: agent_status
data: {"step":"speaking","speaker":"architect"}

event: token
data: {"delta":"Sharding requires precise "}
…                                 ← after the guard cleared the reply
event: done
data: { …TurnResponse…, "turn_count": 12, "stage": "DEEP_DIVE",
        "token_usage": {…turn_metrics…, "session_tokens_used": 8123},
        "quota_remaining": 17 }

: keepalive                        ← comment frame every 15 s while idle

event: error
data: {"message": "…", "status": 429, "retryable": true, "headers": {"Retry-After": "12"}}
```

| Event | Payload | Meaning |
|---|---|---|
| `agent_status` (analyzing) | `{step, detail}` | The turn started; the browser shows the progress detail |
| `agent_status` (speaking) | `{step, speaker}` | The panel picked a speaker; `speaker` drives the streaming bubble's identity |
| `token` | `{delta}` | A word-level chunk of the **already guarded** reply |
| `done` | full `TurnResponse` JSON plus `turn_count`, `stage`, `token_usage`, `quota_remaining` | Authoritative result; the client replaces the streamed bubble with the parsed state |
| `error` | `{message, status?, retryable?, headers?}` | The turn failed. `status` is present for `HTTPException`; `retryable` is true for `409`, `429`, `503`; `headers` carries `Retry-After` for quota failures. Any other exception is reported as `{message}` only — a `500` is never injected mid-stream |

### Chunking and pacing

The panel's LLM client is non-streaming, so token frames are produced by chunking the final,
guard-cleared reply. `chunk_reply()` splits on word runs (four words per frame by default) and
concatenating the deltas reproduces the reply byte-for-byte, including leading whitespace. A
pause of `STREAM_CHUNK_DELAY_MS` (default 18 ms; `0` disables it for tests and CI) is applied
between frames so the browser paints progressively. Because chunking happens **after** the
OutputGuard, no prompt-leak or contract-violating text can ever reach the browser.

### Keepalive and disconnects

While the turn runs, the server waits at most 15 s (`KEEPALIVE_SECONDS`) for the next frame;
on timeout it emits `: keepalive` so proxies and browsers do not drop the connection. If the
client disconnects, emission stops but the producer task is shielded so the turn still finishes
and its checkpoint is persisted — a refresh mid-turn does not lose the answer.

### Pre-stream failures

Authorisation, attachment materialisation and quota checks all happen **before** the first
byte, because a status code cannot be changed once the stream is open. So a `403` (not your
session), `409` (turn already running), `413`/`400` (bad attachment) or `429` (quota) is a
normal JSON HTTP error on this route, not an SSE `error` frame. `error` frames carry failures
that occur *after* the producer starts, such as a quota decision raised inside the pipeline.

### Quota accounting on the stream

For a metered Free Tier turn, the `tokens` bucket is incremented from the finished turn's real
`total_tokens` before `done` is emitted, and `quota_remaining` reflects the turn allowance left
after the pre-turn check.

---

## 6. Configuration (`api/v1/config.py`)

Router prefix: `/api/config`. None of these routes require a session.

| Method | Path | Auth | Behaviour in `local` | Behaviour in `cloud` |
|---|---|---|---|---|
| `GET` | `/api/config/capabilities` | open | Full capabilities | Full capabilities (`config_persistence_allowed: false`, `ollama_supported: false`, `ssh_tunnel_supported: false`) |
| `GET` | `/api/config` | open | Active provider, model, base URL, masked key, per-aspect status, OpenJev status | Sanitised: no keys or private URLs |
| `POST` | `/api/config` | open | Persists to `~/.designdojo/config.json` → `ConfigUpdateResponse` | **`403`** — server-side persistence is disabled |
| `POST` | `/api/config/jev/health` | open | Probes the verifier `/health` → `JevHealthCheckResponse` | Requires an `https://` verifier URL (`422` otherwise) |
| `POST` | `/api/config/models` | open | Lists model IDs → `ProviderModelsResponse` | Same, with private URLs and stored keys withheld |
| `GET` | `/api/config/ssh/status` | open | Tunnel status → `SshTunnelStatusResponse` | **`403`** |
| `POST` | `/api/config/ssh/connect` | open | Opens the tunnel | **`403`** |
| `POST` | `/api/config/ssh/disconnect` | open | Closes the tunnel | **`403`** |

`CapabilitiesResponse` fields: `mode` (`local`|`cloud`), `auth_enabled`,
`config_persistence_allowed`, `ollama_supported`, `ssh_tunnel_supported`, `free_tier_available`,
`openrouter_oauth`, `free_tier_turns_per_hour`, `free_tier_sessions_per_hour`,
`free_tier_tokens_per_hour`.

---

## 7. Traces (`api/v1/traces.py`)

Router prefix: `/api/traces`. Requires a **signed-in account** when ownership is enforced
(guests get `403`), and in
cloud mode every response is bounded to the caller's own sessions. Share tokens never grant
trace access, because traces expose prompts and internal reasoning.

| Method | Path | Query | Response |
|---|---|---|---|
| `GET` | `/api/traces` | `session_id?`, `status?`, `limit` (50), `offset` (0) | `TraceListResponse {traces[], count}` |
| `GET` | `/api/traces/stats` | — | Aggregated latency, token, error and guard statistics for owned sessions |
| `GET` | `/api/traces/{trace_id}` | — | Full `TraceDetail`; the owning session is authorised before returning it |
| `DELETE` | `/api/traces` | `session_id?` | `TraceClearResponse {status, deleted_count}` |

A `session_id` filter for a session the caller does not own returns `403`. In single-tenant
local mode the caller can read and clear freely.

---

## 8. Stateless per-request BYOK headers (`core/credentials.py`)

Cloud clients may send their own model credentials on any interview request. Nothing is stored
server-side: `extract_request_credentials()` parses the headers into an immutable
`RequestCredentials`, the service binds it to a `ContextVar` for the duration of the turn, and
`get_llm_client()` prefers it over `Settings`.

### Primary model

| Header | Meaning |
|---|---|
| `X-LLM-Provider` | Provider id — must be one the client library knows, else `422` |
| `X-LLM-Model` | Model id |
| `X-LLM-Base-URL` | Custom endpoint |
| `X-LLM-API-Key` | User's key. Required whenever a provider or model is overridden |
| `X-LLM-Disable-Thinking` | `true`/`false`/`1`/`0`/`yes`/`no`/`on`/`off` |

### Per-aspect overrides

| Aspect | Headers |
|---|---|
| analyzer | `X-Analyzer-Provider`, `X-Analyzer-Model`, `X-Analyzer-Base-URL`, `X-Analyzer-API-Key` |
| interviewer | `X-Interviewer-*`, or the legacy aliases `X-Renderer-*` |
| vision | `X-Vision-Provider`, `X-Vision-Model`, `X-Vision-Base-URL`, `X-Vision-API-Key` |

### OpenJev verifier

`X-Jev-Enabled`, `X-Jev-Mode` (`off`|`shadow`|`active`), `X-Jev-Strategy` (`selective`|`always`),
`X-Jev-Base-URL`, `X-Jev-API-Key`.

### Validation rules (all `422`)

- An unknown provider name in any `*-Provider` header.
- `X-LLM-Provider: ollama` in cloud mode — local models are unreachable from the host.
- `X-LLM-Base-URL` without `X-LLM-API-Key` (unless the provider is `ollama`): server keys are
  never sent to a user-supplied endpoint.
- An aspect's provider/model/base URL override without a BYOK primary key.
- A per-aspect base URL on a different origin without that aspect's own key.
- Switching an aspect to a different provider without that aspect's own key (cloud).
- `X-Jev-Enabled: true` without `X-Jev-Base-URL` and `X-Jev-API-Key`.

All outbound URLs pass `validate_outbound_url()`, which in cloud mode requires `https://`,
rejects embedded credentials, blocks loopback/private/link-local/link-local-metadata and
`.internal`-style suffixes, allowlists the official provider hosts, and resolves every other
hostname to confirm all addresses are publicly routable. See
[Security and Quotas](./SECURITY_AND_QUOTAS.md#3-ssrf-defense-and-key-isolation).

### Effect on quotas

A request with `use_byok: true` (a key was supplied, or the provider is `ollama`) is exempt
from the Free Tier turn quota and pacing. Because a metered turn is the only path that records
the `tokens` bucket, a BYOK turn does not spend either counter.
