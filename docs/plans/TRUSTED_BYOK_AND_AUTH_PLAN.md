# Implementation Plan: Trusted Multi-User BYOK, Zero-Persistence Credentials & Local-Model Architecture

> **Status:** Implemented — verified by `backend/tests/test_byok_security.py` (`187 passed`).  
> **Related Docs:** [`QA_AUDIT_AND_SSE_ASYNC_PLAN.md`](../benchmarks/QA_AUDIT_AND_SSE_ASYNC_PLAN.md) (closes Finding `C-03`) · [`OCI_DEPLOYMENT_PLAN.md`](./OCI_DEPLOYMENT_PLAN.md)

---

## 1. Core Security Problem & Goal

DesignDojo currently supports single-user local credential persistence via `POST /api/config` → global `settings` mutation + `~/.designdojo/config.json` on disk. While ideal for local `uv` CLI/desktop usage, that model is **unsafe for a public multi-user cloud deployment**:

1. **Cross-User Key Leakage:** Mutating the global `settings` singleton causes User A's API key to serve User B's turns.
2. **Server-Side Secret Liability:** Storing user API keys on server disk (`config.json`) or in MySQL/SQLite creates breach liability and breaks user trust.
3. **Credential Exfiltration & SSRF (`C-03`):** Allowing unauthenticated custom `base_url` overrides while retaining the server's stored API key allows an attacker to exfiltrate the server's `Authorization: Bearer` secret or probe OCI Instance Metadata (`169.254.169.254`) and internal VCN subnets (`10.0.2.x`).
4. **Local Model Impossibility From Cloud:** A cloud-hosted backend on OCI **cannot** reach a user's `http://localhost:11434` (Ollama / LM Studio) or local OpenJev server behind their home NAT/firewall—and allowing `127.0.0.1` URLs in cloud mode turns into an SSRF vulnerability against the OCI VM itself.

**Goal:** Deliver a **verifiably trustworthy Hybrid Free Tier + Stateless BYOK** architecture where:
- **First-time visitors & evaluators** get 1-click **Included Free Tier** access (rate-limited server-sponsored key, zero friction).
- **Power users bringing their own LLM or OpenJev keys** get **zero server-side persistence** (`sessionStorage` + per-request HTTPS headers + optional OpenRouter OAuth PKCE budget-capped keys).
- **Zero-trust / local-model users** get a clear 1-command local `uv` path where keys and models never leave their machine.

---

## 2. Deployment Mode Separation (`DEPLOYMENT_MODE`)

Introduce an explicit runtime mode in `backend/src/designdojo/config.py`:

| Capability | `DEPLOYMENT_MODE=local` (Default for `uv` / localhost) | `DEPLOYMENT_MODE=cloud` (Public OCI / Web) |
| :--- | :--- | :--- |
| **`POST /api/config` (disk save)** | Enabled (`~/.designdojo/config.json`, `0600`) | **Disabled (`HTTP 403`)** — prevents global state mutation |
| **`GET /api/config/capabilities`** | Returns `mode="local"`, `ollama_supported=true`, `free_tier_available` | Returns `mode="cloud"`, `ollama_supported=false`, `free_tier_available=true`, `openrouter_oauth=true` |
| **User BYOK Storage** | `~/.designdojo/config.json` (local disk) | **Browser `sessionStorage` ONLY** (wiped on tab close; zero server storage) |
| **Credential Transport** | Loaded from local settings | Per-request HTTPS headers (`X-LLM-API-Key`, `X-Jev-API-Key`, etc.) |
| **`Ollama (Local)` in Web UI** | Shown & functional (`http://127.0.0.1:11434`) | **Hidden in dropdown** + clear inline hint pointing to `uvx designdojo serve` |
| **Outbound URL Guard** | Permits `127.0.0.1` / private LAN | **Strict HTTPS + DNS-resolved anti-SSRF blocklist** (no private/loopback/metadata IPs) |
| **Included Free Tier Limits** | Off | Durable per-subject limiter (`user:<id>`, else guest IP; `20 turns/hr`, `5 sessions/hr`, `200k tokens/hr`) persisted in SQLite/MySQL + existing `max_session_tokens` / `max_session_turns` ceilings |

### Auth enablement (prod vs local package)

Accounts are a **cloud** capability. The packaged local app (`pip install designdojo`, `uvx tool run
designdojo`, `designdojo`) must keep working with **no login screen and no auth requirement** — it is
a single-user tool on the user's machine. Local development still needs to exercise the auth flow.

Introduce a tri-state setting so auth is not welded to `DEPLOYMENT_MODE` (which also changes SSRF and
config-API behaviour):

```python
deployment_mode: Literal["local", "cloud"] = "local"
auth_enabled: bool | None = None  # None -> derive from deployment_mode

@property
def resolved_auth_enabled(self) -> bool:
    if self.auth_enabled is not None:
        return self.auth_enabled
    return self.deployment_mode == "cloud"
```

| Environment | `DEPLOYMENT_MODE` | `AUTH_ENABLED` | Behaviour |
| :--- | :--- | :--- | :--- |
| Packaged local (`uvx designdojo`) | `local` | unset | Auth endpoints not mounted, no login UI, anonymous local sessions |
| Local development | `local` | `true` | Auth endpoints + login UI enabled for testing, still local SQLite |
| Cloud / prod | `cloud` | unset (or `true`) | Auth enabled; guest sessions allowed until claimed (#17), ownership enforced (#16) |

`AUTH_ENABLED=false` on a cloud host disables account login only; guest identity and session
ownership stay enforced (#16). The flag is wired in #14 and the UI in #19; #13 is schema-only with
nullable owners so local data is untouched.

#### Session ownership (#16)

Ownership lives on the session row (`interview_active_sessions`), so the #17 claim is one `UPDATE`
rather than a rewrite of every checkpoint and trace:

| Column | Meaning |
| :--- | :--- |
| `owner_user_id` | Signed-in owner (`users.user_id`) |
| `guest_id` | Anonymous owner minted at `POST /interview/start` |
| `share_token_hash` | SHA-256 of an opaque, expiring read-only share token |
| `share_expires_at` | ISO-8601 expiry |

- `session_ownership_enforced` is true in `cloud` **or** when `AUTH_ENABLED=true` — i.e. whenever
  callers have identities. The packaged local app (`AUTH_ENABLED` unset) stays single-tenant and
  anonymous, with the session id as the capability.
- A cloud start without a bearer token mints a guest id and returns a signed `guest_token`
  (`type=guest`, `AUTH_GUEST_TOKEN_DAYS`, default 30). The browser sends it as
  `Authorization: Bearer` (`designdojo_guest_token_v1` in `localStorage` until #19); a user access
  token and a guest token are never interchangeable.
- Every session-scoped endpoint authorizes through `core/session_access.authorize_session`.
  Missing, foreign and unowned (legacy) sessions all return the same `403` detail, so responses
  cannot be used to probe which session ids exist.
- `GET /interview/{id}?share_token=…` is the only share-token read path. Shares never authorize
  turns, compaction, deletes, session listing or `/api/traces`.
- Trace reads are scoped to the sessions the caller owns (`/api/traces`, `/stats`, `/{id}`,
  `DELETE`) because traces expose prompts and internal reasoning.
- `POST`/`DELETE /interview/{id}/share` rotate or revoke the link; only the owner may call them.

#### Account UI and guest adoption (#19, #17)

`GET /api/config/capabilities` now reports `auth_enabled`, so the packaged local app (unset) renders
no account UI while cloud or local-with-auth does.

- A guest sees one quiet **Save progress** control in the arena header once a session exists (never a
  blocking wall). It opens a sign-up/sign-in modal in one click; the lobby header carries a plain
  **Sign in** entry.
- Signing in calls `POST /auth/claim-guest` with the stored guest token before the account is saved
  client-side. The endpoint moves every session still owned by that guest onto the user
  (`owner_user_id` set, `guest_id` cleared), is idempotent, and never touches a session already
  owned by someone else. If adoption fails the modal stays open and nothing is half-saved.
- Signed-in requests prefer the 15-minute access token; a single-flight refresh rotates the 30-day
  refresh token only when it is within 30 seconds of expiry, and a rejected refresh clears the
  account locally. Guest tokens remain the fallback for anonymous sessions.
- The account menu shows the display name/email and **Sign out**, which revokes the refresh token
  server-side (`POST /auth/logout`), clears `designdojo_auth_v1` and returns to the lobby at the top.
- A signed-in sidebar uses `GET /interview/sessions` (server-side owner list) instead of the local
  browser id list, which is the #18 read path; guests keep the id-list lookup.

---

## 3. Stateless Ephemeral Pass-Through Architecture

```mermaid
sequenceDiagram
    autonumber
    participant U as User Browser
    participant SS as sessionStorage (Tab-Only)
    participant API as FastAPI Cloud Backend (OCI)
    participant LLM as Upstream Provider (OpenAI / OpenRouter / Gemini)
    participant JEV as User or Demo OpenJev

    Note over U,SS: User pastes spending-capped key OR signs in via OpenRouter OAuth PKCE
    U->>SS: Store key in tab memory only (wiped on tab close)
    U->>API: POST /interview/turn (HTTPS TLS 1.3)<br/>Headers: X-LLM-Provider, X-LLM-Model, X-LLM-API-Key, X-Jev-*
    API->>API: Build immutable RequestCredentials (request-scoped RAM only)<br/>Run SSRF & allowlist check · NEVER touch global settings/DB/logs
    API->>LLM: Outbound HTTPS with user's key (in-memory only)
    opt User Enabled OpenJev
        API->>JEV: Outbound HTTPS /decide with user's X-Jev-API-Key
    end
    API->>API: Save sanitized state & traces (0 secret fields ever written)
    API-->>U: TurnResponse (request finishes -> RequestCredentials GC'd)
```

### 3.1 Request-Scoped Credentials Model (`backend/src/designdojo/core/credentials.py`)
Create an immutable, non-serializable credential carrier injected via FastAPI `Depends(get_request_credentials)`:
- Fields: `use_byok: bool`, `llm_provider`, `llm_model`, `llm_base_url`, `llm_api_key`, `jev_enabled`, `jev_mode`, `jev_strategy`, `jev_base_url`, `jev_api_key`.
- Override `__repr__` and `__str__` to **always mask keys** (`RequestCredentials(provider='openrouter', has_llm_key=True, jev_enabled=True)`) so accidental logging or traceback dumps can never print raw secrets.
- **Strict Isolation Rule:** Never pair a user-supplied `X-LLM-Base-URL` with the server's demo `OPENAI_API_KEY`! If `X-LLM-Base-URL` is provided in `cloud` mode, `X-LLM-API-Key` is mandatory—completely eliminating Bearer-token exfiltration.
- Pass `credentials: RequestCredentials | None = None` cleanly through `InterviewService` → `process_turn()` → `UniversalLLMClient` & `OpenJevClient` (using request-scoped client parameters instead of mutating module singletons).

### 3.2 Zero-Leak Log & Trace Scrubbing (`backend/src/designdojo/core/sanitizer.py`)
- Add `redact_secrets(text: str) -> str` stripping common key patterns (`sk-[A-Za-z0-9_-]{12,}`, `sk-or-v1-...`, `sk-ant-...`, `AIza...`, `Bearer\s+\S+`) before writing any exception message or span attribute to `LocalTraceStore` (`traces.db`) or application logs.
- Guarantee `InterviewState` and `Trace` models contain **zero** credential fields.

---

## 4. Strict Anti-SSRF Outbound Guard (`backend/src/designdojo/core/url_guard.py`)

Whenever `DEPLOYMENT_MODE=cloud` and a request supplies a custom `X-LLM-Base-URL` or `X-Jev-Base-URL`:
1. **Scheme Enforcement:** Reject anything other than `https://` (`http://`, `file://`, `gopher://` rejected with HTTP `422`).
2. **Provider Allowlist (Default for LLM):** Accept official provider domains by default (`api.openai.com`, `openrouter.ai`, `api.anthropic.com`, `generativelanguage.googleapis.com`, `api.groq.com`).
3. **DNS-Resolved IP Validation (For Custom HTTPS / User OpenJev Hosts):**
   - Resolve target hostname via `socket.getaddrinfo()` and verify **every** returned IP using Python `ipaddress.ip_address()`:
   - Reject `is_private`, `is_loopback`, `is_link_local` (blocks OCI/AWS/GCP metadata `169.254.169.254`!), `is_multicast`, `is_reserved`, and `is_unspecified`.
   - Disable automatic HTTP redirects (`follow_redirects=False`) on outbound `httpx` calls so an external server cannot 302-redirect into `http://169.254.169.254` or `10.0.2.x`!

---

## 5. Gold-Standard Browser Trust: OpenRouter OAuth PKCE

To remove the psychological barrier of pasting a master API key into a third-party web app:
- Add a **"Connect with OpenRouter (Budget-Capped)"** button inside `ConfigModal.tsx`:
  1. Frontend generates a random `code_verifier` and SHA-256 `code_challenge` in browser memory.
  2. Redirects user to `https://openrouter.ai/auth?callback_url=<app_url>&code_challenge=<challenge>&code_challenge_method=S256`.
  3. On `openrouter.ai`, the user chooses a strict spending cap (e.g., `$1.00`) and approves.
  4. OpenRouter redirects back with `?code=...`; the browser exchanges the code directly against `https://openrouter.ai/api/v1/auth/keys` and stores the scoped, revocable key strictly in `sessionStorage`—your backend never touches the user's OpenRouter account.

---

## 6. Why Cloud Web Apps Cannot Connect to Local Models (and How to Support Them Cleanly)

### Why It Fails by Design
When DesignDojo runs on your OCI VM (`https://designdojo.yourdomain.com`), the FastAPI backend executes inside Oracle's data center. If a user types `http://localhost:11434` (Ollama) or `http://127.0.0.1:8010` (local OpenJev):
- `localhost` resolves to **your OCI VM**, not the user's laptop.
- The user's home router/NAT blocks unsolicited inbound connections from OCI to their machine.
- Allowing loopback/private URLs in cloud mode creates an SSRF attack vector against your OCI VM.

### Clean Support Matrix for Local Models (Ollama / LM Studio / Local OpenJev)

| Approach | Works With Cloud Backend? | Security & UX Verdict |
| :--- | :---: | :--- |
| **1. Local `uv` Self-Host (`uvx designdojo serve`)** | Runs 100% on user's machine | **Recommended.** Backend + Ollama + OpenJev all share the user's `localhost`; keys/prompts never leave the laptop. |
| **1b. Local Backend + Remote VM over VPN / Managed SSH Tunnel** | Runs in `DEPLOYMENT_MODE=local` | **Supported first-class.** Direct private/VPN endpoints (e.g. `http://192.168.20.166:8080/v1`) and managed SSH port-forwards (`~/.ssh/config` aliases like `counting-server` → `127.0.0.1:8080`) are treated as local self-hosted models (API key optional). |
| **2. Browser-Direct `fetch("http://localhost:11434")`** | Requires moving LangGraph/`OutputGuard` into browser | **Not recommended.** Breaks HTTPS Mixed Content rules, requires user to reconfigure `OLLAMA_ORIGINS` CORS, and duplicates Python orchestration logic. |
| **3. User HTTPS Tunnel (`cloudflared tunnel` + Bearer Token)** | Yes (public `https://` URL) | **Optional power-user path.** Works seamlessly with our cloud anti-SSRF guard because the tunnel resolves to Cloudflare's public IP over HTTPS + Bearer auth. |

### Exact UI Behavior in `ConfigModal.tsx`
- When `capabilities.mode === "cloud"`:
  - Show a clean segmented mode toggle: **`Free Tier (Included)`** | **`Bring Your Own Key`**.
  - Hide `Ollama (Local)` from the provider dropdown and display a quiet 1-line tip: *"Want to use local Ollama or keep keys offline? Run `uvx designdojo serve` locally."*
  - Under **Bring Your Own Key**, display a crisp privacy notice: *"Stored only in this browser tab (`sessionStorage`). Sent over HTTPS per turn; never saved on our server or logs."* + a **Clear Key** button.
  - Keep **OpenJev Mode** toggle dynamic (default `Off` → uses LLM; `On` → requires HTTPS Endpoint URL + Access Token).

---

## 7. Phased Execution & Security Verification Plan

1. **Phase 1 — `DEPLOYMENT_MODE` & `RequestCredentials`:** Add `deployment_mode: Literal["local", "cloud"] = "local"` in `config.py`, create `core/credentials.py` + `core/url_guard.py`, disable `POST /api/config` in `cloud` mode, expose `GET /api/config/capabilities`.
2. **Phase 2 — Pass-Through Wiring & Log Scrubbing:** Thread `RequestCredentials` through `InterviewService` → `process_turn()` → `UniversalLLMClient` / `OpenJevClient` without mutating global `settings`; add `redact_secrets()` in `core/sanitizer.py`; add per-IP demo rate limiter (`slowapi` or lightweight token bucket).
3. **Phase 3 — Frontend `sessionStorage` BYOK & OpenRouter PKCE:** Update `ConfigModal.tsx` and `page.tsx` to read `capabilities`, store BYOK keys strictly in `sessionStorage` (when `cloud`), attach `X-LLM-*` / `X-Jev-*` headers per turn, add **Clear Key** button, and hide `Ollama (Local)` in `cloud` mode.
4. **Phase 4 — Security Verification Suite (`backend/tests/test_byok_security.py`):**
   - Assert `POST /api/config` returns `403` when `DEPLOYMENT_MODE=cloud`.
   - Assert User A and User B concurrent turns with distinct `X-LLM-API-Key` headers stay 100% isolated.
   - Assert `interviews.db`, `traces.db`, and error payloads contain **zero** occurrences of submitted user API keys.
   - Assert SSRF targets (`http://127.0.0.1:8010`, `http://169.254.169.254/opc/v2/`, `http://10.0.2.5:3306`, custom `base_url` without user key) are rejected with HTTP `422`.
   - Assert `follow_redirects=False` blocks 302 SSRF redirects.
