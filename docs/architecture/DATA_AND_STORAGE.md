# DesignDojo — Data and Storage

DesignDojo persists four kinds of data: conversation checkpoints, per-turn observability
traces, Free Tier usage counters, and diagram attachments. One shared abstraction
(`core/db.py`) selects between SQLite for local installs and OCI MySQL HeatWave for the hosted
deployment; attachments live either on local disk or in OCI Object Storage.

- Persistence selection code: `core/db.py`, `config.py`
- Schema: `core/migrations.py`, `migrations/mysql/*.sql`, `graph/checkpointer.py`
- Infrastructure: `infrastructure/terraform/modules/storage/main.tf`

---

## 1. Choosing the backend

`resolve_persistence_backend()` decides once per store instance:

| Condition | Backend |
|---|---|
| An explicit `db_path` is passed (tests, CLI tooling) | `sqlite` |
| An explicit `database_url` is passed and starts with `mysql://` or `mysql+pymysql://` | `mysql` |
| `DEPLOYMENT_MODE=cloud` **and** `DATABASE_URL` is a MySQL URL | `mysql` |
| Anything else (including a MySQL URL in local mode) | `sqlite` |

```python
# Settings.resolved_database_backend
if deployment_mode == "cloud" and url.startswith(("mysql://", "mysql+pymysql://")):
    return "mysql"
return "sqlite"
```

`parse_mysql_url()` accepts `mysql://user:pass@host:3306/db?ssl_mode=REQUIRED&ssl_ca=/path`,
defaults the port to 3306, extracts `ssl_mode`/`ssl-mode` and `ssl_ca`/`ssl-ca`, and exposes
`MySQLConfig.safe_dsn` (`mysql://host:port/db`) for logs and display, never credentials.

`open_db_connection()` returns a uniform `DBConnection` wrapper:

- SQLite: `sqlite3.connect(path, timeout=15.0)` with `PRAGMA busy_timeout`. Checkpointing also
  sets `PRAGMA journal_mode = WAL`. Transactions use `BEGIN IMMEDIATE`.
- MySQL: `pymysql.connect(...)`, `utf8mb4`, `autocommit=False`, 10 s connect / 30 s read and
  write timeouts, SSL derived from the URL (`DISABLED` → none; `ssl_ca` → CA bundle;
  `REQUIRED`/`PREFERRED` → TLS without hostname check).
- Placeholders are written as `?` and rewritten to `%s` for MySQL, so the same SQL serves both.
- The context manager rolls back on exception and always closes.

### SQLite layout

| Path | Contents |
|---|---|
| `CHECKPOINT_DB_PATH` (default `data/checkpoints/interviews.db`) | Checkpoints, active sessions, idempotency, `usage_quotas`, `rate_limit_pacers` |
| `TRACES_DB_PATH` (default `data/observability/traces.db`) | `traces` |
| `TRACES_FALLBACK_DB_PATH` (default `~/.designdojo/traces.db`) | Used when the traces directory is not writable |
| `OBJECT_STORAGE_LOCAL_DIR` (default `data/uploads`) | Diagram bytes |

The trace store probes its parent directory for writability (creating it, chmod `0o700` where
possible) and silently falls back to the user directory when the packaged install cannot write
next to its data files.

---

## 2. Interview checkpoints (`graph/checkpointer.py`)

`InterviewCheckpointer` is the single writer for interview state. It creates its schema on
first connection (`CREATE TABLE IF NOT EXISTS` for both backends) and additionally patches
older SQLite databases in place: ownership columns, then `display_title` and `pinned`.

| Table | Key | Columns | Purpose |
|---|---|---|---|
| `interview_checkpoints` | `(session_id, turn_count)` | `stage`, `state_json`, `created_at` | Full `InterviewState` snapshot per turn |
| `interview_active_sessions` | `session_id` | `problem`, `current_turn`, `current_stage`, `updated_at`, `owner_user_id`, `guest_id`, `share_token_hash`, `share_expires_at`, `display_title`, `pinned` | Session index, ownership, share link, sidebar metadata |
| `interview_idempotency` | `(session_id, client_turn_id)` | `turn_count`, `speaker`, `response_text`, `created_at` | Replay-safe turns |

### Checkpoint retention

`compact_checkpoints(session_id=None, keep_last_n=None, vacuum=False)` prunes intermediate
checkpoints while preserving **turn 1** and the **latest N** turns, where N defaults to
`CHECKPOINT_KEEP_LAST_N` (default 5). Sessions with at most `N + 1` checkpoints are skipped.
`vacuum=True` runs `VACUUM` afterwards (SQLite only). This keeps the rewind window and the
latest state without unbounded growth.

### Write path and concurrency

`save_state(session_id, state, expected_turn=None, owner=None)`:

1. Serialises `state.model_dump()` to `state_json`.
2. Derives `owner_user_id` or `guest_id` from the `SessionOwner` passed at creation.
3. With `expected_turn` set, opens a transaction, locks the active row (`SELECT … FOR UPDATE`
   on MySQL) and raises `SessionConcurrencyError` if `current_turn` moved — the optimistic
   concurrency guard, translated by the service into `409` with `Retry-After: 1`.
4. Upserts both tables in one transaction: `INSERT OR REPLACE` / `ON CONFLICT` on SQLite,
   `INSERT … ON DUPLICATE KEY UPDATE` on MySQL.

On top of that, `InterviewService` admits at most one in-flight turn per session before any LLM
call, so a second tab receives `409` instead of queueing behind a long turn.

### Idempotency keys

A `TurnRequest.client_turn_id` is looked up before the pipeline runs. A hit returns the stored
`turn_count`, `speaker` and `response_text` without another LLM round trip. A regenerated turn
rewrites the cached responses for that turn (`update_idempotent_responses_for_turn`) so a
replay never returns the superseded answer.

### Session metadata, share links and guest adoption

- `update_session_metadata()` stores `display_title` (≤ 160 chars; an explicit `null` resets to
  the kata title) and `pinned`.
- `set_session_share()` stores only the SHA-256 of the share token plus an ISO expiry;
  `clear_session_share()` removes both; `get_session_id_by_share_token()` resolves a hash to a
  session for the public scorecard route.
- `claim_guest_sessions(user_id=…, guest_id=…)` moves sessions from a guest identity to a user
  account and returns the number of rows claimed; repeating the call claims nothing.
- `delete_session()` removes the session's checkpoint, active-session and idempotency rows and
  returns per-table counts.

### Memory compaction

`InterviewState.memory` (`summary`, `compacted_up_to_index`, `compaction_count`,
`cleared_tool_outputs`, `last_compacted_turn`) makes compaction durable *inside* the checkpoint,
so a resumed session continues with the same compacted view.

`MemoryCompactorWorker` runs every turn:

1. **Tool-output clearing.** Records older than `MEMORY_TOOL_CLEAR_MIN_TURN_AGE` (2) turns
   whose tool is refetchable (`stage_gate_status`, `estimate_qps`, `get_canon_pitfalls`,
   `simulate_load`, `get_consistency_reference`, `get_scale_facts`, `get_failure_catalog`) are
   marked `cleared` while keeping the newest `MEMORY_KEEP_RECENT_TOOLS` (4). Ledger records
   (`advance_stage`, `calculate_score`) are never cleared.
2. **Rolling summarisation.** Once uncompacted messages exceed `MEMORY_COMPACT_THRESHOLD` (10),
   older messages are folded into a deterministic summary (`MEMORY_MAX_SUMMARY_CHARS` 1600)
   built strictly from state and span text — no LLM, so no hallucinations — and
   `compacted_up_to_index` advances. The newest `MEMORY_KEEP_RECENT_MESSAGES` (6) stay verbatim.
3. **Verbatim transcript preserved.** `state.messages` is never truncated, because scorecard
   evidence is verified against it.

Cleared tool outputs are recoverable: `refetch_tool_call(record, state)` recomputes the result
from the pure tool implementations, and the MCP tool `refetch_tool_output` exposes this.

Session budget ceilings (`MAX_SESSION_TOKENS` default 100 000, `MAX_SESSION_TURNS` default 30)
set `budgetDegraded`, which suppresses optional LLM work (translation, scorecard prose) rather
than failing the session.

---

## 3. MySQL migrations (`migrations/mysql/`, `core/migrations.py`)

Cloud schema changes are versioned SQL files named `V<YYYYMMDDHHMMSS>__<slug>.sql` (Flyway
style). The runner discovers them, sorts ascending by timestamp, rejects duplicate timestamps
and malformed names, stores an LF-normalised SHA-256 checksum per file, and refuses to run when
an already-applied file has changed (`MigrationChecksumError`).

| Version | File | Adds |
|---|---|---|
| `V20261202091500` | `initial_schema.sql` | `interview_checkpoints`, `interview_active_sessions`, `interview_idempotency`, `traces` — every table with an explicit primary key (a HeatWave requirement) |
| `V20261202091600` | `add_query_indexes.sql` | `idx_active_sessions_updated`, `idx_traces_status_created` |
| `V20261204090000` | `add_trace_demo_session.sql` | `traces.demo_session` (idempotent conditional DDL) — lets aggregate statistics exclude demo runs |
| `V20261204100000` | `add_identity_tables.sql` | `users`, `oauth_accounts`, `refresh_tokens`; nullable `owner_user_id` on sessions, checkpoints and traces; `idx_sessions_owner_updated`, `idx_traces_owner_created` |
| `V20261204120000` | `add_session_guest_and_share.sql` | `guest_id`, `share_token_hash`, `share_expires_at`, `idx_sessions_guest`, unique `uq_sessions_share_token` |
| `V20261205120000` | `add_usage_quotas.sql` | `usage_quotas` — durable hourly counters per subject |
| `V20261205130000` | `add_session_metadata.sql` | `display_title`, `pinned` |
| `V20261206140000` | `add_rate_limit_pacers.sql` | `rate_limit_pacers` — durable GCRA pacing state |

Every file is safe to re-run: conditional DDL is guarded by `information_schema` checks, and
the add-only migrations keep all existing rows valid.

### Running migrations

```bash
# Apply pending migrations, creating the database if needed
python -m designdojo.core.migrations apply --create-db

# Against an explicit URL, or a custom directory
python -m designdojo.core.migrations apply --database-url "mysql+pymysql://user:pass@host/db"
python -m designdojo.core.migrations apply --dir path/to/migrations

# Inspect state (APPLIED | PENDING | CHECKSUM_MISMATCH)
python -m designdojo.core.migrations status

# Scaffold a new timestamped file
python -m designdojo.core.migrations new add_session_tags
```

Behaviour:

- `apply` acquires a MySQL advisory lock (`GET_LOCK('designdojo_schema_migrations', 30)`) before
  touching anything, so concurrent deploys cannot interleave.
- `--create-db` runs `CREATE DATABASE IF NOT EXISTS … utf8mb4 / utf8mb4_unicode_ci` after
  validating the database name against `[A-Za-z0-9_]+`.
- Each file is split into statements on top-level semicolons (ignoring comments, `'`, `"`,
  `` ` `` and escaped quotes) and applied statement by statement, then recorded in
  `schema_migrations` (`version`, `description`, `script_name`, `checksum_sha256`, `applied_at`,
  `execution_ms`) and committed.
- When the target is SQLite, or `DATABASE_URL` is unset in local mode, the command prints that
  it is skipping and exits 0 — the SQLite schema is created by the stores themselves.

---

## 4. Observability traces (`observability/store.py`)

`LocalTraceStore` opens and reads the `traces` table directly rather than asking an external
service. It follows the same backend selection as the checkpointer, so cloud traces land in
MySQL and local traces in SQLite.

| Column group | Fields |
|---|---|
| Identity | `trace_id`, `session_id`, `turn_number`, `problem_id`, `stage`, `created_at` |
| Outcome | `duration_ms`, `status`, `active_speaker` |
| Model | `model`, `provider`, `total_tokens`, `prompt_tokens`, `completion_tokens` |
| Content | `user_message`, `response_preview` |
| Detail | `trace_json` (the full `Trace` document, including every span) |

`trace_json` is the source of truth for the trace inspector; the flat columns exist for listing,
filtering and aggregation. Secrets are redacted before a span attribute or message is written.
Every LLM credential is scrubbed by `redact_secrets` / `redact_secrets_in_obj`.

Retention uses `LocalTraceStore.prune_old_traces(keep_last_n=None, vacuum=False)`, which keeps
the newest `TRACES_KEEP_LAST_N` (default 200) traces and can `VACUUM` afterwards. It runs
automatically at application startup and every `PRUNE_EVERY_WRITES` (50) finished traces, so a
long-running process stays bounded without scanning the table on every turn. `DELETE /api/traces`
clears everything, or only one session.

Demo-seeded sessions are flagged so that aggregate statistics can exclude them.

---

## 5. Problem kata files (`data/problems/*.json`)

Katas are immutable JSON documents read by `ProblemLoader`, which resolves the problems
directory from `PROBLEMS_DIR` (validated) or a list of candidate paths, caches each file, and
rejects unknown ids with the list of available ones.

```jsonc
{
  "id": "news-feed",
  "title": "Design a News Feed (Twitter / Instagram)",
  "belt_range": { "floor": "yellow", "ceiling": "black" },
  "prompt": "Design the home timeline for a Twitter-scale social network…",
  "structural_metadata": {
    "template_id": "fanout_timeline",
    "canonical_architecture": "Post Service -> Pure Fan-out-on-Write Workers -> …",
    "stakeholders": 2,
    "completeness_categories": ["push_vs_pull_hybrid_boundary", "celebrity_hot_key_fanout", "…"],
    "breaking_parameters": ["10M-follower celebrity posts blow up pure fan-out-on-write …"],
    "parameter_tuples": [
      {
        "tuple_id": "feed_celebrity_black",
        "calibrated_belt": "black",
        "scale_input": {
          "posts_per_day": 500000000,
          "feed_reads_per_day": 15000000000,
          "read_write_ratio": 30.0,
          "record_bytes": 200,
          "retention_years": 5,
          "peak_factor": 3.0
        }
      }
    ]
  },
  "seed_requirements": { "scale": "…", "latency": "…", "consistency": "…", "functional": ["…"] },
  "expected_components": ["Feed Service (read path)", "…"],
  "expected_decisions": ["…"],
  "common_pitfalls": ["…"],
  "question_bank": {
    "data_architect": ["…"], "scalability_skeptic": ["…"], "hiring_manager": ["…"]
  },
  "post_session_signals": { "…": "…" },
  "clarification_bank": [
    { "question": "…", "answer": "…", "unlocks": ["scope:ranking"] }
  ],
  "rubric": {
    "requirements_gathering": 20, "data_modeling": 25,
    "scalability_reasoning": 30, "trade_off_articulation": 25
  },
  "rubric_anchors": { "…": "…" },
  "c9_signals": { "…": "…" },
  "coach_report_anchors": { "…": "…" },
  "reference_sources": ["…"]
}
```

| Field | Consumed by |
|---|---|
| `belt_range` | `get_brief_belt_range()` → eligibility, sampler clamp, score ceiling |
| `structural_metadata.parameter_tuples` | `extract_parameter_tuples()` → session sampling. A legacy `parameter_presets` dict is also accepted |
| `scale_input` | `derive_scale_metrics()` (QPS, peak load, storage growth, key space) and the Skeptic's simulated 100× load |
| `seed_requirements` | Opening context, the Analyst's anchors, canonical completeness checks |
| `expected_components` | Data Modeling scoring (`expected ∩ componentsMentioned`) |
| `clarification_bank` | Verbatim answers plus `unlocks` tags; frozen per session as `resolved_clarification_bank` |
| `question_bank` | Fallback question rotation per specialist |
| `common_pitfalls` | `get_canon_pitfalls()` — used to refuse recital and to probe gaps |
| `rubric`, `rubric_anchors`, `c9_signals` | Deterministic scorer and narrative anchors |

When a session is sampled, the resolved tuple is snapshot into `session_params`: `tuple_id`,
`preset`, `computed_belt`, `derived_scale_metrics`, `derived_scale_facts`,
`resolved_clarification_bank`, `resolved_seed_requirements`, and the difficulty breakdown. That
means editing a kata file later never changes the meaning of an existing session.

---

## 6. Diagram object storage (`core/object_storage.py`)

Diagrams are stored as opaque blobs behind a small protocol
(`put_bytes`, `get_bytes`, `delete_prefix`, `presign_get`) with two implementations.

### Backends

| Provider | Class | Notes |
|---|---|---|
| `local` (default) | `LocalObjectStorage` | Files under `OBJECT_STORAGE_LOCAL_DIR`. Writes are atomic (temp file + `os.replace`). Keys are resolved safely: absolute paths, drive letters and `..` are rejected, and the resolved path must stay inside the root. `presign_get` returns `None` because the API serves the bytes |
| `oci_s3` | `S3CompatibleObjectStorage` | Path-style S3 over `httpx`. Requests are signed with a **pure-stdlib AWS SigV4** implementation (`sign_s3_headers`, `presign_s3_get_url`): canonical URI/query, signed header set, `x-amz-content-sha256`, `x-amz-date`, HMAC signing-key chain. Zero extra dependencies |

`get_object_storage(settings)` fails loud when `oci_s3` is selected but any of
`OBJECT_STORAGE_ENDPOINT`, `_REGION`, `_BUCKET`, `_ACCESS_KEY_ID`, `_SECRET_ACCESS_KEY` is
blank, rather than silently degrading.

`delete_prefix` recurses into subdirectories on local disk (pruning emptied directories) and
paginatically lists and deletes keys (`list-type=2`, continuation tokens) on S3.

### Validation

`validate_image_bytes(data, max_bytes)` is the only trust boundary. The declared content type
is ignored; the bytes decide:

| Magic number | Type | Extension |
|---|---|---|
| `89 50 4E 47 0D 0A 1A 0A` | `image/png` | `.png` |
| `FF D8 FF` | `image/jpeg` | `.jpg` |
| `RIFF…WEBP` | `image/webp` | `.webp` |

Empty input and unknown signatures raise `InvalidImageError` (HTTP `400`); anything above
`OBJECT_STORAGE_MAX_BYTES` (default 4 194 304 = 4 MiB) raises `ImageTooLargeError` (HTTP `413`).
Display names are decoded, reduced to a printable basename and capped at 120 characters.

### Identifiers and keys

```text
attachment_id  = <uuid4 hex (32 lowercase hex)>.<png|jpg|webp>       honoured only if
                                                                    ^[a-f0-9]{32}\.(png|jpg|webp)$
object_key     = sessions/{session_id}/{attachment_id}
```

`validate_session_id()` rejects empty ids, `/`, `\`, `..`, whitespace and control characters, so
one session's purge can never touch another session's prefix. `media_type_for_attachment_id()`
derives the response type from the validated extension, never from stored metadata.

### Lifecycle

1. **Presigned upload route** — `POST /interview/{id}/attachments` validates and stores the
   bytes immediately and returns the reference.
2. **Inline materialisation** — a turn may carry an inline `data:image/…;base64,…` item instead.
   `_materialize_turn_attachments()` decodes it, validates it, mints an id, writes it to storage,
   and replaces the item with a reference before the pipeline runs. Pre-uploaded
   `attachment_id` items only need their canonical key and media type resolved; the byte size is
   read from the store when omitted.
3. **Checkpoint metadata only.** `ChatMessage.attachments` holds `ImageAttachmentRef` records
   (`name`, `media_type`, `attachment_id`, `object_key`, `size_bytes`). Image bytes never enter
   a checkpoint.
4. **Read** — `GET /interview/{id}/attachments/{attachment_id}` streams the object back, gated
   by session authorisation (a share token grants read access).
5. **Purge** — `DELETE /interview/{session_id}` calls `delete_prefix("sessions/{session_id}/")`
   on a best-effort basis after the database rows are removed; a storage error is logged and
   never blocks the delete.

### OCI bucket lifecycle

`infrastructure/terraform/modules/storage/main.tf` creates a private bucket
(`access_type = "NoPublicAccess"`, `Standard` tier, versioning disabled) and a lifecycle rule
that **deletes every object under `sessions/` after `retention_days`** — default **30 days** —
so abandoned uploads cannot accumulate against the Always Free storage allowance. The rule
needs an identity policy allowing the Object Storage service principal to manage the object
family; `manage_lifecycle = false` disables it for deployments that prune objects themselves.

---

## 7. Free Tier counters and pacers

Usage data lives next to the session data, in the checkpoint database (SQLite) or MySQL, and is
created on first use by the stores themselves.

| Table | Key | Columns |
|---|---|---|
| `usage_quotas` | `(subject_key, period_type, period_start)` | `turns_used`, `sessions_used`, `tokens_used`, `updated_at` |
| `rate_limit_pacers` | `(subject_key, bucket)` | `tat_ms` (theoretical arrival time), `updated_at` |

`period_type` is `hour` for interview counters and `auth_hour` for authentication attempts, so
login throttling never consumes interview budget. `period_start` is the hour-aligned epoch.
Counters are incremented by a single atomic upsert inside a write transaction; a rejected
request rolls the whole transaction back.

`rate_limit_pacers` holds GCRA state as integer milliseconds. The step is
`tat = max(tat, now) + interval`, the burst allowance is `interval × burst`, and a request is
admitted only when `now ≥ tat − allowance`; otherwise it is rejected with a computed
`Retry-After`. MySQL reads the row `FOR UPDATE`, so the step is serialised across workers.
Both tables are pure derived state and can be dropped safely; see
[Security and Quotas](./SECURITY_AND_QUOTAS.md#4-free-tier-quotas-and-pacing).
