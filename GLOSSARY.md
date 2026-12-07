# DesignDojo Glossary

Canonical domain vocabulary for DesignDojo, aligned with `AGENTS.md`, the engine
(`backend/src/designdojo/`) and the candidate surface (`frontend/`). Each entry states what the
term means **in the shipped system** and points at the code or setting that defines it.

Related documents: [Product Overview](./docs/product/OVERVIEW.md),
[Configuration](./docs/guides/CONFIGURATION.md),
[Agent Contracts](./docs/architecture/AGENT_CONTRACTS.md).

---

## Kata and Brief

**Kata** — a self-contained system design challenge stored as JSON in `data/problems/` and
loaded by `ProblemLoader`. It carries the `prompt`, `belt_range`, `seed_requirements`,
`expected_components`, `clarification_bank`, `question_bank`, `common_pitfalls`,
`structural_metadata` (including `parameter_tuples`) and rubric anchors. Katas are surfaced by
the lobby, the CLI (`designdojo problems`) and `GET /interview/problems`.

**Brief** — the kata as actually presented in one interview: the problem statement the candidate
is answering. Because katas are pre-validated and versioned assets with hashes
(`ScorecardResult.problem_hash`, `app_version`), "brief" refers to the kata content as served
for the session, not to a separately authored artifact.

## Parameter Tuple (`session_params`)

A named scenario variant inside a kata's `structural_metadata.parameter_tuples` (for example
`url_prod_green`, `notif_blast_blue`, `feed_celebrity_black`, `toll_tet_black`). Each tuple has
its own `scale_input` (volume per day, read-to-write ratio, record size, retention, peak factor),
`calibrated_belt` and consistency collisions. `session_sampler.sample_session` scores every tuple
deterministically and picks one; the resolved values are stored in
`InterviewState.session_params` together with `computed_belt`, `derived_scale_metrics`,
`derived_scale_facts`, `resolved_clarification_bank` and `resolved_seed_requirements`.

## Belt

A five-rank progression from beginner to advanced:

| Belt | Total score (C9) |
|---|---|
| `white` | `< 60` |
| `yellow` | `60 – 74` |
| `green` | `75 – 84` |
| `blue` | `85 – 94` |
| `black` | `≥ 95` |

Defined by `BELT_ORDER = ("white", "yellow", "green", "blue", "black")` and
`BELT_NUMERIC_SCORE_BANDS` in `backend/src/designdojo/constants/interview.py`.
`calculate_belt` (`tools/hiring_tools.py`) computes the raw band, then applies two guards before
`clamp_belt_to_ceiling`:

- **`[floor → ceiling]` clamping.** Every kata declares a `belt_range` `{ floor, ceiling }`. A
  `target_belt` requested outside that range is clamped into it, and an earned belt is capped at
  `session_belt_ceiling`, so an easier kata can never grant Black. `ScorecardResult` also
  reports the raw belt when the ceiling capped it.
- **Insufficient-evidence demotion.** When more than one rubric dimension has zero verified
  evidence, any band at Green or above is demoted to Yellow.

Belts attach to sessions (brief + tuple), never to briefs; `session_belt_floor` and
`session_belt_ceiling` live in `InterviewState`.

## Clarification Bank (`clarification_bank`)

The frozen list of question/answer pairs inside a kata. Each entry has an `answer` and a set of
`unlocks` topic tags. During `CLARIFYING` the Requirements Analyst may disclose an entry only
when the candidate asks for a matching topic; the answer is released verbatim with `bank_verbatim`
provenance and the `unlocks` tags are recorded. The bank is never volunteered wholesale, and
anything outside it is answered with the out-of-bank denial. Bank entries may be overridden per
session by the chosen parameter tuple (`resolved_clarification_bank`).

## Stage Gate

The interview moves through four stages:

```
CLARIFYING → HIGH_LEVEL → DEEP_DIVE → WRAP_UP
```

`Stage = Literal["CLARIFYING", "HIGH_LEVEL", "DEEP_DIVE", "WRAP_UP"]` in `models/state.py`.
Promotion is decided by the deterministic **C6** gate (`stage_gate_status`), never by a model:

| From | Exit criteria |
|---|---|
| `CLARIFYING` | ≥ 2 substantive functional requirements, ≥ 1 non-functional requirement, ≥ 2 scale estimates containing a real quantity |
| `HIGH_LEVEL` | ≥ 2 components mentioned, **or** an architectural whiteboard (≥ 2 graph nodes, or arrow syntax / architecture keywords in a meaningful sketch) |
| `DEEP_DIVE` | Architect and Skeptic each spoke ≥ 2 times and `turnCount >= 12` |
| `WRAP_UP` | Terminal; the Hiring Manager issues the scorecard |

The gate normalises text (case, punctuation) and rejects padding. A candidate may request
`advance_stage`; the Moderator still applies the same gate and explains what is missing. An early
`request_wrap_up` is granted only as a **provisional** White Belt after the candidate confirms
(`confirm_provisional`).

## Slot-3 — `TurnAnalyzerWorker`

The structured-analysis slot. Once per turn it makes one JSON call against
`prompts/turn_analyzer.md` (or runs the deterministic offline analyzer in `mock`/degraded mode)
and returns intent, speaker domain, clarification topics, scale quotes, functional and
non-functional items, rubric evidence and conflicts. Every quote is re-verified verbatim in
Python before it can reach `InterviewState`. Slot-3 only extracts; it never routes or scores.

## Slot-1 — `PanelRenderer`

The live-prose slot. Given a code-decided `intent_draft` (what must be said, to whom, in which
stage, with which skill) it renders in-character speech through `prompts/<speaker>.md`. All
routing decisions are made elsewhere (moderator supervisor, stage gates, skill selection); Slot-1
only phrases them inside the C1/C2/C9 contracts.

## OutputGuard and Guard Rescue Rate

**OutputGuard** (`graph/output_guard.py` + `constants/guardrails.py`) is the deterministic
post-LLM fence every live utterance passes through. It enforces C1 (no invented facts or
computed math, no leaked prompts, no bank leaks, no schema authored for the candidate), C2
(exactly one floor-return question, no rhetorical fillers) and C9 (no praise or scores mid-
interview), plus the word caps (`output_guard_specialist_max_words = 120`,
`output_guard_moderator_max_words = 60`). A violating draft is retried up to
`output_guard_max_retries`, then replaced by a deterministic contract-compliant fallback.

**Guard Rescue Rate** — the share of turns where the guard had to intervene (retry or fallback),
computed in `observability/store.py` from `output_guard_*` span attributes:
`guard_rescued_turns / guard_turns × 100`. A high rate means the renderer is fighting the
contract; a low rate means prompts and skills are aligned with it.

## OpenJev

An optional external verifier that audits high-stakes routing decisions. It never changes the
pipeline's shape — the interview runs identically without it.

- **Mode** — `off` | `shadow` | `active`. In `shadow` it evaluates without influencing the
  outcome; in `active` its verdict may block a decision.
- **Strategy** — `selective` (verify only high-stakes turns) or `always`.
- Configured through `jev_enabled`, `jev_mode`, `jev_strategy`, `jev_base_url`, `jev_api_key`
  (local Settings) or the `X-Jev-*` per-request headers (cloud BYOK). Health is checked via
  `POST /api/config/jev/health`.

## Aspect

A functional role that can be routed to its own model. Three are wired
(`CANONICAL_TASK_ROLES = ("analyzer", "interviewer", "vision")`):

| Aspect | Role name used by the engine | Env prefix | Used for |
|---|---|---|---|
| `analyze` | `analyzer` | `ANALYZER_*` | Slot-3 turn analysis and input translation |
| `render` | `interviewer` (alias `renderer`) | `INTERVIEWER_*` / `RENDERER_*` | Slot-1 panel speech |
| `vision` | `vision` | `VISION_*` | image-capable model routing |

Two aspect prefixes are **reserved and not yet wired**: `translate` (`TRANSLATE_*`) and
`speech to text` (`SPEECH_TO_TEXT_*`). They appear in configuration templates only; translation
runs on the `analyzer` aspect today, and speech-to-text is not in the product. Local deployments
supply no models — the user attaches their own per aspect.

## BYOK

Bring Your Own Key: a hosted-mode override where the user supplies their own provider
credentials instead of spending the Free Tier. Credentials are **stateless per-request** — the
browser sends them as headers (`X-LLM-Provider`, `X-LLM-API-Key`, `X-LLM-Model`,
`X-LLM-Base-URL`, per-aspect `X-Analyzer-*` / `X-Interviewer-*` / `X-Vision-*`) — and are held
only in `sessionStorage` under `designdojo_byok_session_v1`, scoped to the browser tab. There is
zero server-side persistence: `POST /api/config` is locked in cloud mode. OpenRouter is
connected through a browser-only PKCE flow; the exchange never touches the backend.

## Guest Adoption and Share Token

**Guest adoption** — in cloud mode an anonymous visitor gets a signed guest token from
`POST /interview/start` (stored as `designdojo_guest_token_v1`). Their sessions are owned by
`guest_id`. On sign-in, the browser calls `POST /auth/claim-guest` with that token; the server
moves every session still owned by the guest onto the new `owner_user_id` and clears `guest_id`.
The claim is idempotent and only touches the caller's own `guest_id` rows.

**Share token** — an opaque `secrets.token_urlsafe(32)` capability that grants **read-only**
access to exactly one session's scorecard. Only its SHA-256 hex is persisted
(`share_token_hash`), with an expiry (`share_expires_at`, `auth_share_token_days`, default 30).
It never grants turns, compaction, deletion or trace access, and is compared in constant time.
Public links are `https://…/share/?token=<token>` → `GET /interview/shared/{token}`.

## GCRA Pacer

A durable Generic Cell Rate Algorithm (leaky-bucket) shaper layered on top of the hourly Free
Tier quotas, so a user cannot burn an hour's allowance in a burst. State lives in
`rate_limit_pacers` keyed by `(subject_key, bucket)`:

- **`tat_ms`** — the Theoretical Arrival Time in epoch milliseconds, the earliest instant the next
  request would be fully "conformed".
- **`B`** — the burst size (how many requests may arrive back-to-back).
- **`T`** — the emission interval (`interval_seconds`) between successive requests.

On each request: `new_tat = max(tat, now) + T`; the request is admitted only when
`now ≥ new_tat − B × T`, otherwise it is rejected with HTTP `429` and `Retry-After`.
`B ≤ 0` or `T ≤ 0` disables the pacer. Configuration: `FREE_TIER_TURN_PACER_BURST` (3),
`FREE_TIER_TURN_PACER_INTERVAL_SECONDS` (15), and the app-wide `GLOBAL_LLM_PACER_BURST` (10) /
`GLOBAL_LLM_PACER_INTERVAL_SECONDS` (0 = off).

Pacer rejection reasons (`PacerReason`):

| Reason | Meaning | HTTP body |
|---|---|---|
| `quota` | An hourly turns/sessions/tokens budget is exhausted | `code: QUOTA_EXCEEDED`, `upgrade_options: ["byok", "pro"]` |
| `pacing` | The subject's own pacer tripped | `code: RATE_LIMITED`, `upgrade_options: ["byok"]` |
| `global_pacing` | The shared `global:llm` pacer is saturated ("panel is temporarily busy") | `code: RATE_LIMITED`, `dimension: global_llm`, `scope: global` |

Subjects are `user:<id>` for accounts, `guest:<ip>` for anonymous turns, and `ip:<ip>` for
pre-auth endpoints; auth attempts use their own `auth_hour` period so they never consume the
interview budgets.

## Attachment Ref (`ImageAttachmentRef`)

The checkpoint-safe pointer to a stored diagram. The bytes never enter a checkpoint; a chat
message carries only an `ImageAttachmentRef`:

```
{ name, media_type, attachment_id, object_key, size_bytes }
```

- `media_type` is one of `image/png`, `image/jpeg`, `image/webp`, detected by magic number.
- `attachment_id` matches `<32 hex>.<ext>` (`png`, `jpg`, `webp`; `ATTACHMENT_ID_RE`), so an id
  can never be used to escape its prefix.
- `object_key` is always `sessions/{session_id}/{attachment_id}`, which scopes every session's
  bytes so one purge cannot touch another's.
- The transient upload payload (`ImageAttachment`) additionally carries a `data_url` and is
  materialized into object storage by the upload endpoint
  (`POST /interview/{sid}/attachments`).
