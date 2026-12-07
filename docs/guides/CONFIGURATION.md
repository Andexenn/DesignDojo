# Configuration

All settings live in one `pydantic-settings` model, `Settings` in `backend/src/designdojo/config.py`. Each field maps to an upper-case environment variable of the same name (`deployment_mode` → `DEPLOYMENT_MODE`). `interviewer_*` fields also accept the `renderer_*` alias, and `HOST` / `PORT` also accept `BACKEND_HOST` / `BACKEND_PORT`.

---

## 1. Precedence

Settings are layered. When the same key appears in more than one place, the higher layer wins:

1. **Explicit `Settings(...)` keyword arguments** — used by tests and programmatic callers.
2. **Process environment variables** — e.g. `LLM_PROVIDER=mock`, `PORT=8080`.
3. **The single app `.env` file** — `DESIGNDOJO_ENV_FILE` if set, otherwise `<repo>/.env`.
4. **Persisted user config** — `~/.designdojo/config.json`.
5. **Built-in class defaults** — the `Settings` field defaults.

A key absent from every layer falls back to the class default.

### 1.1 How the `.env` file is resolved

`_resolve_env_files()` picks exactly one `.env`:

- If `DESIGNDOJO_ENV_FILE` is set (and non-empty), that path is used (deployments and tests).
- Else, if the checkout root contains `pyproject.toml`, `<repo>/.env` is used.
- Else, **no `.env` is read at all**.

A packaged install (no `pyproject.toml` beside the package) therefore resolves to nothing on purpose: it relies on `~/.designdojo/config.json` plus process environment only. This means a `.env` sitting in whatever directory the user launched `designdojo` from can never silently reconfigure the app.

### 1.2 Where to put secrets

- **Local / dev:** copy `.env.example` to `.env` and fill values. Use `designdojo config` to write `llm_provider` and keys into `~/.designdojo/config.json`.
- **Cloud:** use the template `infrastructure/deploy/.env.cloud.example`, and prefer [OCI Vault](#7-cloud-secrets-oci-vault) so keys never land on disk. See [DEPLOYMENT.md](./DEPLOYMENT.md).

---

## 2. Deployment modes

`DEPLOYMENT_MODE` is `local` (default) or `cloud`, and it changes several derived behaviours:

| Derived property | `local` | `cloud` |
| :--- | :--- | :--- |
| `resolved_auth_enabled` | `false` unless `AUTH_ENABLED` is set | `true` unless `AUTH_ENABLED` is set |
| `resolved_auth_jwt_secret` | Ephemeral random secret if unset (logged warning) | **Required** — raises at startup if unset |
| `session_ownership_enforced` | `false` (single user) unless auth is enabled | Always `true` (multi-tenant, guests included) |
| `resolved_database_backend` | SQLite | MySQL only when `DATABASE_URL` starts with `mysql://` or `mysql+pymysql://`; else SQLite |
| Outbound URL policy | Private/VPN/loopback endpoints allowed | Strict anti-SSRF: blocks private ranges, loopback, metadata; Ollama rejected |
| Server secret mutation (`POST /api/config`) | Allowed | Blocked (`403`) |

`AUTH_ENABLED` is an explicit override of the mode default: leave it unset to inherit from the mode, or set `true`/`false` to force it.

---

## 3. Model supply & per-aspect routing

**Who supplies the models depends on the deployment mode.**

- **`DEPLOYMENT_MODE=cloud` (remote / hosted)** — the host supplies and meters models behind a Free Tier plus optional BYOK (bring-your-own-key). Users can attach their own provider per aspect; the Free Tier turn/session/token budgets and GCRA pacers shape shared usage.
- **`DEPLOYMENT_MODE=local` (self-hosted)** — the host supplies **no** models. The user attaches their own endpoints/keys per aspect. If nothing is attached, provider resolution falls through to `LLM_PROVIDER=mock` (see §3.3), so the app runs offline.

### 3.1 Wired task aspects

The engine resolves a `(provider, model, base_url, api_key)` tuple per aspect via `resolve_task_target()`. Three aspects are wired to their own `LLMTaskRole`:

| Aspect | `LLMTaskRole` | `task=` label used by the engine | Env prefix | Aliases |
| :--- | :--- | :--- | :--- | :--- |
| analyze | `analyzer` | `analyzer` | `ANALYZER_*` | — |
| render | `interviewer` | `interviewer` (internally normalized to `interviewer`) | `INTERVIEWER_*` | `RENDERER_*` (`renderer` → `interviewer`) |
| vision | `vision` | `vision` | `VISION_*` | — |

Each aspect takes four keys: `PROVIDER`, `MODEL`, `BASE_URL`, `API_KEY` (e.g. `ANALYZER_PROVIDER`, `ANALYZER_MODEL`, `ANALYZER_BASE_URL`, `ANALYZER_API_KEY`).

`CANONICAL_TASK_ROLES` is exactly `("analyzer", "interviewer", "vision")`. Any other role name normalizes to `default`, which uses the primary provider.

### 3.2 Reserved (not yet wired) aspect prefixes

Two aspect prefixes appear in configuration templates but are **not** separate `LLMTaskRole` entries:

- **translate — `TRANSLATE_*`** is a reserved aspect prefix. Input translation currently runs on the **`analyzer`** aspect (`INPUT_TRANSLATION_ENABLED`, default `true`); there is no dedicated `translate` role.
- **speech to text — `SPEECH_TO_TEXT_*`** is a reserved aspect prefix with no wired task role yet.

Do not assume a `TRANSLATE_*` or `SPEECH_TO_TEXT_*` variable routes independently today; those prefixes are placeholders for future wiring.

### 3.3 Attachment rules

When resolving a non-default aspect:

- **Blank inherits the primary.** An aspect left blank (`PROVIDER`, `MODEL`, `BASE_URL`, `API_KEY`) falls back to the primary provider, its model, and its base URL. Leaving every aspect blank is normal: the whole panel runs on the primary provider.
- **Distinct origin blocks primary keys (`C-03`).** If an aspect sets a `BASE_URL` whose origin (`scheme://host[:port]`) differs from the primary provider's, the primary API key is **not** sent; you must supply that aspect's own `API_KEY`. Likewise, switching to a different OpenAI-compatible gateway never reuses `OPENAI_API_KEY`; the shared key is only inherited for `anthropic`, `gemini`, and `ollama` on the same provider.
- **SSRF protection.** Every user-supplied or BYOK endpoint URL passes `validate_outbound_url()` (`backend/src/designdojo/core/url_guard.py`). In `cloud` mode it rejects embedded credentials, non-HTTP(S) schemes, private/loopback/link-local/metadata ranges, `*.local`/`*.internal` hostnames, Tailscale CGNAT, and Ollama. `TRUSTED_PRIVATE_HOSTS` (comma-separated) lets `local` mode treat specific private hosts as self-hosted endpoints.
- **`LLM_PROVIDER=mock` overrides every aspect.** It short-circuits resolution to the mock provider with no URL or key, regardless of any per-aspect override. Use it for offline testing of everything.

### 3.4 Primary provider auto-detection

`LLM_PROVIDER=auto` (the default) infers a provider from whatever credentials are present, in order: an OpenRouter-style `OPENAI_BASE_URL` or `OPENROUTER_API_KEY` or `sk-or-v1-` key → **openrouter**; else `OPENAI_API_KEY` → **openai**; else `GROQ_API_KEY` → **groq**; else `ANTHROPIC_API_KEY` → **anthropic**; else `GEMINI_API_KEY` → **gemini**; else → **mock**. Set `LLM_PROVIDER` explicitly to a provider (`openrouter`, `openai`, `anthropic`, `gemini`, `groq`, `ollama`, `mock`) to skip inference.

Provider defaults (`backend/src/designdojo/constants/providers.py`):

| Provider | Default model | Default base URL |
| :--- | :--- | :--- |
| `openrouter` | `openai/gpt-4o-mini` | `https://openrouter.ai/api/v1` |
| `openai` | `gpt-4o-mini` | `https://api.openai.com/v1` |
| `anthropic` | `claude-3-5-sonnet-20241022` | `https://api.anthropic.com/v1` |
| `gemini` | `gemini-1.5-flash` | `https://generativelanguage.googleapis.com/v1beta` |
| `groq` | `llama-3.3-70b-versatile` | `https://api.groq.com/openai/v1` |
| `ollama` | `qwen2.5-coder:7b` | `http://localhost:11434` |
| `mock` | `mock-analyst` | *(none)* |

---

## 4. Environment variables

Every variable below exists as a `Settings` field. Defaults are the field defaults from `config.py`. Booleans accept `true`/`false`; unset means the default.

### 4.1 Deployment, auth & rate limiting

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `DEPLOYMENT_MODE` | `local` | `local` or `cloud`. |
| `OPENROUTER_OAUTH_ENABLED` | `true` | Enable OpenRouter OAuth PKCE sign-in. |
| `FREE_TIER_TURNS_PER_HOUR` | `20` | Per user/IP hourly turn budget (cloud Free Tier). |
| `FREE_TIER_SESSIONS_PER_HOUR` | `5` | Per user/IP hourly session budget. |
| `FREE_TIER_TOKENS_PER_HOUR` | `200000` | Per user/IP hourly token budget. |
| `TRUSTED_PRIVATE_HOSTS` | *(empty)* | Comma-separated hosts treated as self-hosted in `local` mode. |
| `AUTH_ENABLED` | *(unset)* | Overrides the mode default (cloud→on, local→off). |
| `AUTH_JWT_SECRET` | *(empty)* | HS256 signing secret. Required in cloud; ephemeral in local. |
| `AUTH_ACCESS_TOKEN_MINUTES` | `15` | Access-token lifetime. |
| `AUTH_REFRESH_TOKEN_DAYS` | `30` | Refresh-token lifetime. |
| `AUTH_PASSWORD_MIN_LENGTH` | `8` | Minimum password length. |
| `AUTH_RATE_LIMIT_PER_HOUR` | `30` | Auth-endpoint hourly cap. |
| `AUTH_RATE_LIMIT_BURST` | `3` | Auth GCRA burst capacity (B). |
| `AUTH_RATE_LIMIT_INTERVAL_SECONDS` | `15.0` | Auth GCRA seconds between slots (T; `<=0` disables). |
| `FREE_TIER_TURN_PACER_BURST` | `3` | Free-tier turn GCRA burst. |
| `FREE_TIER_TURN_PACER_INTERVAL_SECONDS` | `15.0` | Free-tier turn GCRA interval. |
| `GLOBAL_LLM_PACER_BURST` | `10` | App-wide LLM pacer burst (all Free Tier users). |
| `GLOBAL_LLM_PACER_INTERVAL_SECONDS` | `0.0` | App-wide pacer interval; `0.0` disables. |
| `AUTH_GUEST_TOKEN_DAYS` | `30` | Guest identity / unclaimed-session lifetime. |
| `AUTH_SHARE_TOKEN_DAYS` | `30` | Read-only share-link lifetime. |

**GCRA / leaky-bucket pacing.** `B` is burst capacity; `T` is the seconds between slots. `B=1` gives strict zero-burst spacing; `T<=0` disables pacing and leaves only the hourly caps.

### 4.2 LLM providers & per-task overrides

Plus the provider defaults listed in §3.4.

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | `auto` | `auto`, `openrouter`, `openai`, `anthropic`, `gemini`, `groq`, `ollama`, `mock`. |
| `ANTHROPIC_API_KEY` | *(empty)* | |
| `ANTHROPIC_MODEL` | `claude-3-5-sonnet-20241022` | |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com/v1` | |
| `OPENAI_API_KEY` | *(empty)* | |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | |
| `OPENAI_MODEL` | `gpt-4o-mini` | |
| `OPENROUTER_API_KEY` | *(empty)* | |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | |
| `OPENROUTER_MODEL` | *(empty)* | Falls back to `OPENAI_MODEL` if non-default, else `openai/gpt-4o-mini`. |
| `GROQ_API_KEY` | *(empty)* | |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | |
| `GROQ_MODEL` | *(empty)* | Falls back to `OPENAI_MODEL` if non-default, else `llama-3.3-70b-versatile`. |
| `GEMINI_API_KEY` | *(empty)* | |
| `GEMINI_MODEL` | `gemini-1.5-flash` | |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta` | |
| `OLLAMA_HOST` | `http://localhost:11434` | `/v1` is appended for OpenAI-compat calls when missing. |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | |
| `ANALYZER_PROVIDER` / `_MODEL` / `_BASE_URL` / `_API_KEY` | *(empty)* | `analyze` aspect override. |
| `INTERVIEWER_PROVIDER` / `_MODEL` / `_BASE_URL` / `_API_KEY` | *(empty)* | `render` aspect override. `RENDERER_*` is an accepted alias. |
| `VISION_PROVIDER` / `_MODEL` / `_BASE_URL` / `_API_KEY` | *(empty)* | `vision` aspect override. |

### 4.3 Generation tuning & fast-paths

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `LLM_TIMEOUT_SECONDS` | `30.0` | Per-call timeout. |
| `LLM_DEFAULT_TEMPERATURE` | `0.4` | Base temperature. |
| `LLM_DEFAULT_MAX_TOKENS` | `500` | Base token cap. |
| `LLM_ENABLE_PROMPT_CACHING` | `true` | Provider prompt caching. |
| `LLM_DISABLE_THINKING` | `true` | Suppress reasoning traces where supported. |
| `STREAM_CHUNK_DELAY_MS` | `18.0` | Token-frame pacing for SSE; `0` disables (tests/CI). |
| `MODERATOR_MODEL` | `claude-3-5-haiku-20241022` | Moderator model id. |
| `MODERATOR_TEMPERATURE` | `0.0` | |
| `ANALYST_TEMPERATURE` | `0.3` | |
| `ANALYST_MAX_TOKENS` | `300` | |
| `HIRING_GRADER_TEMPERATURE` | `0.0` | |
| `HIRING_GRADER_MAX_TOKENS` | `150` | |
| `MEMORY_COMPACTOR_TEMPERATURE` | `0.0` | |
| `MEMORY_COMPACTOR_MAX_TOKENS` | `260` | |
| `EXTRACTOR_LLM_ENABLED` | `true` | LLM-backed requirement extraction. |
| `EXTRACTOR_TEMPERATURE` | `0.0` | |
| `EXTRACTOR_MAX_TOKENS` | `220` | |
| `INPUT_TRANSLATION_ENABLED` | `true` | Translate-to-English (runs on the `analyzer` aspect). |
| `ANALYZER_TRIVIAL_FAST_PATH` | `true` | Answer contentless greetings/acks ("hi", "ok", "thanks") in pure code. |

### 4.4 OpenJev verifier (optional decision layer)

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `LANGCHAIN_TRACING_V2` | `false` | |
| `LANGCHAIN_API_KEY` | *(empty)* | |
| `LANGCHAIN_PROJECT` | `designdojo` | |
| `USE_JEV_MODERATOR` | `false` | Legacy toggle; `true` implies `JEV_MODE=active`. |
| `JEV_MODE` | `off` | `off` / `shadow` / `active`. |
| `JEV_STRATEGY` | `selective` | `selective` / `always`. |
| `JEV_BASE_URL` | *(empty)* | Empty auto-routes to `:8081` on the configured LLM host (or `http://127.0.0.1:8081`). |
| `JEV_API_KEY` | *(empty)* | |
| `JEV_TIMEOUT_SECONDS` | `45.0` | |
| `JEV_EARLY_EXIT_THRESHOLD` | `0.75` | |
| `JEV_ADVANCE_THRESHOLD` | `0.80` | |
| `JEV_DOMAIN_THRESHOLD` | `0.70` | |
| `JEV_INJECTION_THRESHOLD` | `0.85` | |
| `JEV_STALL_THRESHOLD` | `0.70` | |

`JEV_MODE=off` is the default so CI stays deterministic.

### 4.5 Server & networking

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `HOST` (alias `BACKEND_HOST`) | `0.0.0.0` | Bind interface for `designdojo serve`. |
| `WEB_HOST` | `127.0.0.1` | Bind interface for `designdojo web`. |
| `PORT` (alias `BACKEND_PORT`) | `8000` | Bind port (auto-advances if busy). |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed browser origins. |

### 4.6 Persistence, checkpoints, traces & object storage

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `DATABASE_URL` | *(empty)* | Empty keeps SQLite. MySQL is used only in cloud mode with a `mysql[+pymysql]://` URL. |
| `PROBLEMS_DIR` | *(empty)* | Override the problem bank directory. |
| `PROMPTS_DIR` | *(empty)* | Override the prompt directory. |
| `DEMO_STATES_PATH` | *(empty)* | Override demo state fixtures. |
| `CHECKPOINT_DB_PATH` | `data/checkpoints/interviews.db` | LangGraph checkpoint SQLite. |
| `CHECKPOINT_KEEP_LAST_N` | `5` | Checkpoints retained per session. |
| `TRACES_DB_PATH` | `data/observability/traces.db` | Local trace store. |
| `TRACES_FALLBACK_DB_PATH` | *(empty)* | Fallback path (`~/.designdojo/traces.db` when unset). |
| `TRACES_KEEP_LAST_N` | `200` | Traces retained. |
| `OBJECT_STORAGE_PROVIDER` | `local` | `local` (disk) or `oci_s3` (S3-compatible bucket). |
| `OBJECT_STORAGE_ENDPOINT` | *(empty)* | S3-compatible endpoint (e.g. OCI `https://<namespace>.compat.objectstorage.<region>.oraclecloud.com`). |
| `OBJECT_STORAGE_REGION` | *(empty)* | |
| `OBJECT_STORAGE_BUCKET` | *(empty)* | |
| `OBJECT_STORAGE_ACCESS_KEY_ID` | *(empty)* | S3 Customer Secret Key id (store in Vault in cloud). |
| `OBJECT_STORAGE_SECRET_ACCESS_KEY` | *(empty)* | S3 secret (store in Vault in cloud). |
| `OBJECT_STORAGE_LOCAL_DIR` | `data/uploads` | Local-disk upload directory. |
| `OBJECT_STORAGE_MAX_BYTES` | `4194304` | Reject uploads above 4 MiB. |
| `OBJECT_STORAGE_URL_TTL_SECONDS` | `300` | Presigned download-URL lifetime. |

### 4.7 OutputGuard

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `OUTPUT_GUARD_ENABLED` | `true` | Enable the renderer output fence. |
| `OUTPUT_GUARD_SPECIALIST_MAX_WORDS` | `120` | Word cap for specialist agents. |
| `OUTPUT_GUARD_MODERATOR_MAX_WORDS` | `60` | Word cap for the moderator. |
| `OUTPUT_GUARD_MAX_RETRIES` | `1` | Regeneration attempts before fallback. |

### 4.8 Input bounds, stall escalation & session caps

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `MAX_USER_MESSAGE_CHARS` | `4000` | |
| `MAX_WHITEBOARD_CHARS` | `8000` | |
| `STALL_ESCALATION_THRESHOLD` | `3` | Consecutive stalls before escalation. |
| `MAX_BANK_TOPICS_PER_TURN` | `3` | |
| `MAX_SESSION_TURNS` | `30` | |
| `MAX_SESSION_TOKENS` | `100000` | |

### 4.9 Memory compaction & tool-output clearing

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `MEMORY_KEEP_RECENT_MESSAGES` | `6` | Messages kept verbatim. |
| `MEMORY_COMPACT_THRESHOLD` | `10` | Message count that triggers compaction. |
| `MEMORY_KEEP_RECENT_TOOLS` | `4` | Recent tool outputs kept. |
| `MEMORY_TOOL_CLEAR_MIN_TURN_AGE` | `2` | Minimum turn age before clearing a tool output. |
| `MEMORY_MAX_SUMMARY_CHARS` | `1600` | Cap on the compacted summary. |

### 4.10 Optional local SSH tunnel

A managed SSH port-forward for `local` mode, to reach LLM/OpenJev on a remote VM.

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `SSH_TUNNEL_ENABLED` | `false` | |
| `SSH_TUNNEL_HOST` | *(empty)* | Remote SSH host. |
| `SSH_TUNNEL_USER` | *(empty)* | SSH user. |
| `SSH_TUNNEL_PORT` | *(unset)* | Optional SSH port. |
| `SSH_TUNNEL_IDENTITY_FILE` | *(empty)* | Path to the SSH private key. |
| `SSH_TUNNEL_LOCAL_PORT` | `8080` | Local listen port. |
| `SSH_TUNNEL_REMOTE_HOST` | `127.0.0.1` | Remote forward target host. |
| `SSH_TUNNEL_REMOTE_PORT` | `8080` | Remote forward target port. |

---

## 5. Persisted user config

`~/.designdojo/config.json` (mode `0600`) stores user preferences from `designdojo config` and in-app provider setup. Keys are matched case-insensitively against `Settings` fields; unknown keys are ignored. It sits *below* the `.env` and process environment, so an operator can always override a user's persisted preference. Save via `save_user_config()` (with `merge` to keep existing keys).

---

## 6. Cloud secrets (OCI Vault)

In cloud deployments, prefer OCI Vault over plaintext. The CD pipeline runs `infrastructure/deploy/scripts/fetch_vault_secrets.sh` via Instance Principal and writes the values into a RAM-only `/dev/shm/designdojo-vault.env` (`chmod 600`), leaving keys blank in `.env.cloud`.

- Secret prefix defaults to `designdojo` (`OCI_VAULT_SECRET_PREFIX`).
- Each secret is stored as **Plain-Text** in OCI Vault and must be single-line (the fetch script rejects embedded newlines).
- Default secret set: `openrouter-api-key`, `openai-api-key`, `gemini-api-key`, `anthropic-api-key`, `groq-api-key`, `analyzer-api-key`, `interviewer-api-key`, `vision-api-key`, `jev-api-key`, `langchain-api-key`, `database-url`, `auth-jwt-secret`, `object-storage-access-key-id`, `object-storage-secret-access-key`.
- `OCI_VAULT_REQUIRED_SECRETS` lists env names that must resolve or the fetch fails. `OCI_VAULT_SECRET_MAP` overrides the mapping (`ENV_VAR=secret-name-or-ocid,...`).

See [DEPLOYMENT.md](./DEPLOYMENT.md) for the full Vault and Terraform setup.

---

## 7. Overriding at runtime

The in-app configuration endpoints (`services/config_service.py`) apply provider, per-aspect, and OpenJev changes in memory and persist the delta to `~/.designdojo/config.json`. In `cloud` mode, `POST /api/config` (server-secret mutation) is disabled and returns `403`; per-user BYOK is supplied per request instead, and always passes `validate_outbound_url()`.

Templates: [`.env.example`](../../.env.example) (local/dev) and [`infrastructure/deploy/.env.cloud.example`](../../infrastructure/deploy/.env.cloud.example) (cloud).
