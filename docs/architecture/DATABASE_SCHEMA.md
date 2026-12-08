# Database Schema

DesignDojo persists four kinds of data — interview checkpoints, identity, durable Free Tier
accounting and observability traces — over one of two backends selected at runtime. The
canonical, versioned schema is the OCI MySQL HeatWave set under
`backend/src/designdojo/migrations/mysql/`; the SQLite backend is created by the stores
themselves and mirrors the same tables.

Related documents:

- [Data and Storage](./DATA_AND_STORAGE.md) — paths, retention and purge behaviour.
- [Security and Quotas](./SECURITY_AND_QUOTAS.md) — how the quota and pacer tables are spent.
- [Configuration](../guides/CONFIGURATION.md) — `DEPLOYMENT_MODE`, `DATABASE_URL`, retention keys.

---

## 1. Dual backends

| | SQLite (local / packaged) | OCI MySQL HeatWave (cloud) |
|---|---|---|
| Selected by | `DEPLOYMENT_MODE=local` with no MySQL URL | `DATABASE_URL=mysql+pymysql://…` (`mysql://` normalized to `mysql+pymysql`) |
| Resolution | `designdojo.core.db.resolve_persistence_backend` | same |
| Schema creation | `CREATE TABLE IF NOT EXISTS` in each store on first use, plus in-place column/index migrations | Versioned SQL migrations, `designdojo.core.migrations` |
| Journal mode | `PRAGMA journal_mode = WAL` (checkpointer) | InnoDB, `utf8mb4_unicode_ci` |
| Session file | `checkpoint_db_path` (default `data/checkpoints/interviews.db`) | serialized `mysql+pymysql://host:3306/database` URL |

The store files' SQLite DDL and the MySQL migrations are kept in step column for column, so the
tables below are identical in shape on both backends (SQLite types are `TEXT`/`INTEGER`, MySQL
uses the declared types shown).

### Applying migrations

```
python -m designdojo.core.migrations apply --create-db
python -m designdojo.core.migrations status
python -m designdojo.core.migrations new <snake_case_slug>
```

`core/migrations.py`:

- Discovers `V<YYYYMMDDHHMMSS>__<slug>.sql` (14-digit UTC timestamp), rejects duplicates and bad
  names.
- Computes an LF-normalised SHA-256 `checksum_sha256` per file; a modified already-applied file
  raises `MigrationChecksumError`.
- Takes the MySQL advisory lock `GET_LOCK('designdojo_schema_migrations', 30)` for the whole run.
- `--create-db` runs `CREATE DATABASE IF NOT EXISTS … CHARACTER SET utf8mb4 COLLATE
  utf8mb4_unicode_ci` first.
- Splits each file on top-level semicolons (comment- and quote-aware), executes the statements,
  and records the file in `schema_migrations`.
- `status` reports `APPLIED`, `PENDING` or `CHECKSUM_MISMATCH` per file.

With no MySQL target (local mode or no `DATABASE_URL`) the CLI reports the backend as SQLite and
exits without applying anything.

### Migration history

| Version | File | Adds |
|---|---|---|
| 20261202091500 | `initial_schema` | `interview_checkpoints`, `interview_active_sessions`, `interview_idempotency`, `traces` |
| 20261202091600 | `add_query_indexes` | `idx_active_sessions_updated`, `idx_traces_status_created` |
| 20261204090000 | `add_trace_demo_session` | `traces.demo_session` (guarded, idempotent) |
| 20261204100000 | `add_identity_tables` | `users`, `oauth_accounts`, `refresh_tokens`; nullable `owner_user_id` on sessions, checkpoints and traces; `idx_sessions_owner_updated`, `idx_traces_owner_created` |
| 20261204120000 | `add_session_guest_and_share` | `guest_id`, `share_token_hash`, `share_expires_at`; `idx_sessions_guest`, `uq_sessions_share_token` |
| 20261205120000 | `add_usage_quotas` | `usage_quotas` |
| 20261205130000 | `add_session_metadata` | `display_title`, `pinned` |
| 20261206140000 | `add_rate_limit_pacers` | `rate_limit_pacers` |

Every additive migration uses `information_schema` guards so a rerun after a partial manual
change is safe.

---

## 2. Entity relationships

```mermaid
erDiagram
    users {
        char user_id PK
        varchar email UK
        varchar password_hash
        varchar display_name
        varchar email_verified_at
        varchar created_at
        varchar updated_at
        varchar last_login_at
        varchar disabled_at
    }
    oauth_accounts {
        char oauth_account_id PK
        char user_id FK
        varchar provider
        varchar provider_account_id
        varchar provider_email
        varchar created_at
        varchar updated_at
    }
    refresh_tokens {
        char token_id PK
        char user_id FK
        char token_hash UK
        char family_id
        varchar expires_at
        varchar created_at
        varchar revoked_at
        char replaced_by
        varchar user_agent
        varchar ip_address
    }
    interview_active_sessions {
        varchar session_id PK
        text problem
        int current_turn
        varchar current_stage
        varchar updated_at
        char owner_user_id FK
        char guest_id
        char share_token_hash UK
        varchar share_expires_at
        varchar display_title
        tinyint pinned
    }
    interview_checkpoints {
        varchar session_id PK
        int turn_count PK
        varchar stage
        longtext state_json
        varchar created_at
        char owner_user_id FK
    }
    interview_idempotency {
        varchar session_id PK
        varchar client_turn_id PK
        int turn_count
        varchar speaker
        longtext response_text
        varchar created_at
    }
    traces {
        varchar trace_id PK
        varchar session_id
        int turn_number
        varchar problem_id
        varchar stage
        varchar created_at
        double duration_ms
        varchar status
        varchar active_speaker
        varchar model
        varchar provider
        int total_tokens
        int prompt_tokens
        int completion_tokens
        text user_message
        text response_preview
        longtext trace_json
        tinyint demo_session
        char owner_user_id FK
    }
    usage_quotas {
        varchar subject_key PK
        varchar period_type PK
        bigint period_start PK
        bigint turns_used
        bigint sessions_used
        bigint tokens_used
        varchar updated_at
    }
    rate_limit_pacers {
        varchar subject_key PK
        varchar bucket PK
        bigint tat_ms
        varchar updated_at
    }
    schema_migrations {
        varchar version PK
        varchar description
        varchar script_name
        char checksum_sha256
        varchar applied_at
        int execution_ms
    }

    users ||--o{ oauth_accounts : "links"
    users ||--o{ refresh_tokens : "issues"
    users ||--o{ interview_active_sessions : "owns"
    users ||--o{ interview_checkpoints : "owns"
    users ||--o{ traces : "owns"
    interview_active_sessions ||--o{ interview_checkpoints : "turn history"
    interview_active_sessions ||--o{ interview_idempotency : "cached turns"
    interview_active_sessions ||--o{ traces : "turn spans"
```

Notes on relationships:

- Only `oauth_accounts.user_id` and `refresh_tokens.user_id` are declared `FOREIGN KEY … ON DELETE
  CASCADE`. The `owner_user_id` columns on sessions, checkpoints and traces are intentionally
  nullable and **not** FK-constrained, so pre-auth rows survive and ownership can be expanded
  before it is enforced.
- `interview_active_sessions`, `interview_checkpoints`, `interview_idempotency` and `traces` are
  joined by `session_id` with no FK; session deletes purge all four explicitly.
- `usage_quotas` and `rate_limit_pacers` hold no foreign keys: they are pure accounting and
  pacing state keyed by an opaque `subject_key`.

---

## 3. Table reference

### `interview_checkpoints` (session store)

Full `InterviewState` snapshot per turn. `_init_db` uses `INSERT OR REPLACE` on SQLite and
`INSERT … ON DUPLICATE KEY UPDATE` on MySQL.

| Column | Type | Notes |
|---|---|---|
| `session_id` | `VARCHAR(128)` | PK (composite) |
| `turn_count` | `INT` | PK (composite) |
| `stage` | `VARCHAR(64)` | `CLARIFYING` … `WRAP_UP` |
| `state_json` | `LONGTEXT` | JSON of `InterviewState` |
| `created_at` | `VARCHAR(64)` | ISO-8601 UTC |
| `owner_user_id` | `CHAR(36)` NULL | added by the identity migration |

**Primary key** `(session_id, turn_count)`. Written inside a transaction; when
`expected_turn` is passed the session's `current_turn` is read with `FOR UPDATE` on MySQL and a
mismatch raises `SessionConcurrencyError`.

### `interview_active_sessions` (session index)

| Column | Type | Notes |
|---|---|---|
| `session_id` | `VARCHAR(128)` | PK |
| `problem` | `TEXT` | kata id |
| `current_turn` | `INT` | latest turn |
| `current_stage` | `VARCHAR(64)` | stage |
| `updated_at` | `VARCHAR(64)` | recency sort key |
| `owner_user_id` | `CHAR(36)` NULL | account owner |
| `guest_id` | `CHAR(36)` NULL | anonymous owner |
| `share_token_hash` | `CHAR(64)` NULL | SHA-256 hex of a share token |
| `share_expires_at` | `VARCHAR(64)` NULL | ISO-8601 expiry |
| `display_title` | `VARCHAR(160)` NULL | user-set title, `NULL` falls back to the kata title |
| `pinned` | `TINYINT` DEFAULT `0` | sidebar pin |

| Index | Columns | Kind |
|---|---|---|
| `PRIMARY` | `session_id` | primary key |
| `idx_active_sessions_updated` | `updated_at` | index |
| `idx_sessions_owner_updated` | `owner_user_id, updated_at` | index |
| `idx_sessions_guest` | `guest_id` | index |
| `uq_sessions_share_token` | `share_token_hash` | unique |

`list_sessions` joins the checkpoint at `current_turn` for previews and orders by
`pinned DESC, updated_at DESC`. Guest adoption (`claim_guest_sessions`) is
`UPDATE … SET owner_user_id = ?, guest_id = NULL WHERE guest_id = ? AND owner_user_id IS NULL`,
so it is idempotent and cannot adopt a session already owned by a user.

### `interview_idempotency` (cached turns)

| Column | Type | Notes |
|---|---|---|
| `session_id` | `VARCHAR(128)` | PK (composite) |
| `client_turn_id` | `VARCHAR(128)` | PK (composite) — the browser's `web-{ts}` |
| `turn_count` | `INT` | turn this response belongs to |
| `speaker` | `VARCHAR(64)` | agent id |
| `response_text` | `LONGTEXT` | rendered reply |
| `created_at` | `VARCHAR(64)` | ISO-8601 UTC |

Written with `INSERT OR IGNORE` / `INSERT IGNORE`, so a retried `client_turn_id` returns the
stored reply instead of replaying the LLM. `update_idempotent_responses_for_turn` keeps rows in
sync after a regeneration.

### `traces` / trace spans (observability)

`traces` stores the trace summary; the full span tree (including `output_guard_*` telemetry) lives
inside `trace_json`, so there is no separate span table.

| Column | Type | Notes |
|---|---|---|
| `trace_id` | `VARCHAR(128)` | PK |
| `session_id` | `VARCHAR(128)` | session scope |
| `turn_number` | `INT` | turn |
| `problem_id` | `VARCHAR(128)` | kata id |
| `stage` | `VARCHAR(64)` | stage at the turn |
| `created_at` | `VARCHAR(64)` | ISO-8601 UTC |
| `duration_ms` | `DOUBLE` | wall time |
| `status` | `VARCHAR(32)` | e.g. `OK` |
| `active_speaker` | `VARCHAR(64)` | speaking agent |
| `model` | `VARCHAR(128)` | model id |
| `provider` | `VARCHAR(64)` | provider id |
| `total_tokens` / `prompt_tokens` / `completion_tokens` | `INT` | token accounting |
| `user_message` | `TEXT` | secret-redacted |
| `response_preview` | `TEXT` | secret-redacted |
| `trace_json` | `LONGTEXT` | sanitized, redacted span tree |
| `demo_session` | `TINYINT` DEFAULT `0` | 1 for fixture-seeded traces |
| `owner_user_id` | `CHAR(36)` NULL | account owner |

| Index | Columns | Kind |
|---|---|---|
| `PRIMARY` | `trace_id` | primary key |
| `idx_traces_session` | `session_id` | index |
| `idx_traces_created` | `created_at` | index (descending on SQLite) |
| `idx_traces_status_created` | `status, created_at` | index |
| `idx_traces_owner_created` | `owner_user_id, created_at` | index |

Aggregate statistics (`get_stats`) always filter `demo_session = 0`; the guard rescue rate is
derived from `output_guard_repaired`, `output_guard_retries`, `output_guard_initial_violations`
and `output_guard_violations` in each span.

### `users`, `oauth_accounts`, `refresh_tokens` (identity)

**`users`** — `user_id CHAR(36)` PK, `email VARCHAR(320)` unique (`uq_users_email`),
`password_hash VARCHAR(255)` NULL, `display_name VARCHAR(120)` DEFAULT `''`,
`email_verified_at`, `created_at`, `updated_at`, `last_login_at`, `disabled_at`
(`VARCHAR(64)`).

**`oauth_accounts`** — `oauth_account_id CHAR(36)` PK, `user_id CHAR(36)` FK → `users` (cascade),
`provider VARCHAR(32)`, `provider_account_id VARCHAR(255)`, `provider_email VARCHAR(320)` NULL,
timestamps. Unique `uq_oauth_provider_account (provider, provider_account_id)`, index
`idx_oauth_user (user_id)`.

**`refresh_tokens`** — rotating refresh-token family:

| Column | Type | Notes |
|---|---|---|
| `token_id` | `CHAR(36)` | PK |
| `user_id` | `CHAR(36)` | FK → `users` (cascade) |
| `token_hash` | `CHAR(64)` | unique `uq_refresh_token_hash` |
| `family_id` | `CHAR(36)` | the rotation family |
| `expires_at` / `created_at` / `revoked_at` | `VARCHAR(64)` | ISO-8601; `revoked_at` NULL while valid |
| `replaced_by` | `CHAR(36)` NULL | the token that superseded this one |
| `user_agent` | `VARCHAR(255)` DEFAULT `''` | truncated to 255 on write |
| `ip_address` | `VARCHAR(64)` DEFAULT `''` | truncated to 64 on write |

Indexes `idx_refresh_user (user_id)` and `idx_refresh_family (family_id)`. Reuse detection
revokes a whole family with `revoke_refresh_family`.

### `usage_quotas` (Free Tier accounting)

| Column | Type | Notes |
|---|---|---|
| `subject_key` | `VARCHAR(191)` | PK — `user:<id>` or `guest:<ip>` / `ip:<ip>` |
| `period_type` | `VARCHAR(16)` | PK — `hour` for turns/sessions/tokens, `auth_hour` for auth attempts |
| `period_start` | `BIGINT` | PK — hour-aligned epoch seconds |
| `turns_used` | `BIGINT` DEFAULT `0` | |
| `sessions_used` | `BIGINT` DEFAULT `0` | |
| `tokens_used` | `BIGINT` DEFAULT `0` | |
| `updated_at` | `VARCHAR(64)` | ISO-8601 UTC |

**Primary key** `(subject_key, period_type, period_start)`. Increments are a single atomic
upsert (`ON CONFLICT … DO UPDATE` on SQLite, `ON DUPLICATE KEY UPDATE` on MySQL), so concurrent
turns cannot lose counts and the hour rolls over by writing a new `period_start`.

### `rate_limit_pacers` (GCRA state)

| Column | Type | Notes |
|---|---|---|
| `subject_key` | `VARCHAR(191)` | PK — the paced subject |
| `bucket` | `VARCHAR(32)` | PK — the paced bucket (e.g. `turns`, `auth`) |
| `tat_ms` | `BIGINT` DEFAULT `0` | Theoretical Arrival Time, epoch milliseconds |
| `updated_at` | `VARCHAR(64)` | ISO-8601 UTC |

**Primary key** `(subject_key, bucket)`. `INSERT IGNORE`/`INSERT OR IGNORE` seeds a row at
`tat_ms = 0`; MySQL reads it `FOR UPDATE` inside the write transaction.

### `schema_migrations` (migration ledger)

| Column | Type | Notes |
|---|---|---|
| `version` | `VARCHAR(32)` | PK — `YYYYMMDDHHMMSS` |
| `description` | `VARCHAR(255)` | slug with spaces |
| `script_name` | `VARCHAR(255)` | file name |
| `checksum_sha256` | `CHAR(64)` | LF-normalised SHA-256 |
| `applied_at` | `VARCHAR(64)` | ISO-8601 UTC |
| `execution_ms` | `INT` | wall time of the file |

Created by `_ensure_schema_migrations_table`; also exists on SQLite so `status` works uniformly.

---

## 4. Retention and pruning

| Table | Policy | Setting |
|---|---|---|
| `interview_checkpoints` | `compact_checkpoints` keeps the first turn plus the most recent N; older intermediate rows are deleted. `VACUUM` on SQLite after a pruning pass. | `CHECKPOINT_KEEP_LAST_N` (`checkpoint_keep_last_n`, default `5`) |
| `interview_idempotency` | No automatic pruning; rows are removed on rewind (`turn_count > keep_turn`), on session delete, and via regeneration updates. | — |
| `interview_active_sessions` | Retained until the session is deleted (`DELETE /interview/{sid}` purges checkpoints, the active row and idempotency together). | — |
| `traces` | `prune_old_traces` keeps the most recent N by `created_at`; it runs at startup and every 50 finished traces. Rewind also calls `clear_traces_after_turn`. | `TRACES_KEEP_LAST_N` (`traces_keep_last_n`, default `200`) |
| `usage_quotas` | Old hour buckets are never back-filled; queries always target the current `period_start`, so stale rows are dead weight only. `UsageStore.reset()` clears everything. | — |
| `rate_limit_pacers` | One small row per `(subject_key, bucket)`; `tat_ms` is overwritten on every paced request and never grows. | — |
| `users`, `oauth_accounts`, `refresh_tokens` | Append/update only; refresh-token families are revoked rather than deleted, so reuse can be detected after expiry. | `auth_refresh_token_days` (30) |
| `schema_migrations` | Append-only. | — |
