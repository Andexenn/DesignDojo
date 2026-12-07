# ADR 0004 — Durable GCRA rate limiting with atomic hourly quotas

- **Status:** Accepted
- **Date:** 2026-12-07
- **Related:** [Security and Quotas](../architecture/SECURITY_AND_QUOTAS.md),
  [Data and Storage](../architecture/DATA_AND_STORAGE.md)

## Context

The hosted Free Tier funds every model call, so it must be metered. The first implementation kept a
per-IP `deque` of timestamps in process memory. Two problems followed:

- Every container restart handed visitors a fresh allowance, and a rolling deploy reset everyone's
  budget.
- Within an hour, a client could spend its whole allowance in a burst that saturated the shared
  model host, even though the hourly *total* was respected.

A correct fix has to be durable (survive restarts and hold across any process) and shaped (spread
traffic instead of allowing instantaneous bursts), without adding an external cache such as Redis
to a 2 GB single-VM deployment.

## Decision

Store both budgets and pacing in the same durable database that already holds session state.

1. **Hourly quota counters** live in `usage_quotas` (`core/usage_store.py`), one row per
   `(subject_key, period_type, period_start)` holding `turns_used`, `sessions_used` and
   `tokens_used`. Increment and limit check happen in **one write transaction** using a single
   atomic upsert — `ON CONFLICT … DO UPDATE` on SQLite, `ON DUPLICATE KEY UPDATE` on MySQL — so
   concurrent turns cannot race past a cap, and a rejected request (`HTTP 429`) rolls the
   increment back. Periods roll over automatically because `period_start` is the hour-aligned epoch
   bucket (`window_seconds = 3600`). Auth attempts share the table under their own
   `period_type = "auth_hour"` so a login storm never spends an interview turn.

2. **GCRA leaky-bucket pacing** lives in `rate_limit_pacers`, one row per `(subject_key, bucket)`
   storing the theoretical arrival time `tat_ms` in integer milliseconds. Each admitted request
   computes `tat = max(stored, now) + T`, `allow_at = tat - B·T`, and is rejected with
   `Retry-After = ceil((allow_at - now)/1000)` while `now < allow_at`. Burst `B` and interval `T`
   are configurable: `FREE_TIER_TURN_PACER_BURST` (default 3) and
   `FREE_TIER_TURN_PACER_INTERVAL_SECONDS` (default 15). Any `B ≤ 0` or `T ≤ 0` disables the pacer.
   The per-subject pacer is keyed by the usage subject; an optional Layer-2 pacer across all Free
   Tier users uses the reserved subject **`global:llm`** and is off unless
   `GLOBAL_LLM_PACER_INTERVAL_SECONDS > 0` (`GLOBAL_LLM_PACER_BURST`, default 10).

3. **Subjects** are stable identities, not connections: `user:<id>` for a signed-in account,
   `guest:<client-ip>` for anonymous traffic (so rotating a guest token does not mint a new
   budget), and `ip:<client-ip>` for pre-identity auth routes. Client IP comes from the first
   `X-Forwarded-For` hop or the socket peer, which is only trustworthy because the container binds
   to `127.0.0.1` behind Caddy.

4. **One transaction, all guards.** `check_and_record()` opens a write transaction, upserts the
   hourly bucket, checks the hourly limit and optional token ceiling, then runs the per-subject and
   global pacer steps on the same connection. On MySQL the pacer row is read `FOR UPDATE`, so
   concurrent requests serialise on it.

5. **BYOK is exempt.** Metering applies only when `DEPLOYMENT_MODE=cloud` and the request is not
   Bring-Your-Own-Key; a caller paying the model provider directly is not charged against the
   server's free tier.

The store follows the same backend resolution as the checkpointer: SQLite for local/packaged
installs, OCI MySQL HeatWave in cloud, with schema created at first use (and by migration
`V20261205120000__add_usage_quotas.sql` / `V20261206140000__add_rate_limit_pacers.sql`).

## Consequences

**Positive**

- A restart, redeploy or failover no longer resets a budget; the counters and pacer state are
  durable rows.
- No extra infrastructure: no Redis, no in-process cache to keep coherent across workers.
- Bursts are shaped without a token-bucket refill loop: one integer computation per request.
- The response contract is uniform: every 429 carries `Retry-After`, `X-RateLimit-Limit`,
  `X-RateLimit-Remaining` and `X-RateLimit-Reset`, plus a body whose `code` distinguishes
  `QUOTA_EXCEEDED` from `RATE_LIMITED` and whose `dimension` distinguishes `turns`, `sessions`,
  `tokens`, `auth` and `global_llm`.
- `GET /interview/usage` exposes the same server-truth snapshot the UI's usage meter renders.

**Negative / costs**

- Every metered turn performs a database write; on MySQL that is a row-level lock on the subject's
  counter and pacer rows, so a hot subject serialises its own requests (by design).
- The quota store is coupled to the persistence layer: losing the database also loses counters for
  the current hour, and clock skew between app hosts would misalign pacer maths.
- `UsageStore().reset()` is the only way to clear counters; it is intended for isolated tests and
  local development, not production.
- Token spend can only be recorded after a turn finishes (the real `total_tokens` is known then),
  so the token ceiling is enforced on the *next* request through `check_limit()`, not mid-turn.
