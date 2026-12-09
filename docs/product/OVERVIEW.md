# DesignDojo — Product Overview

> **The AI System Design Interview Panel that Fights Back.**

DesignDojo is a multi-agent system design interview simulator. Five opinionated specialist
personas run a stage-gated interview against a candidate, stress-test the candidate's
architecture on a live whiteboard, and finish with an evidence-backed scorecard and a belt
ranking. The panel is not a compliant chatbot: routing policy, stage gates, evidence scoring
and belt computation are deterministic Python, and every LLM utterance is fenced before it
reaches the candidate.

| Aspect | Summary |
|---|---|
| Candidate surface | Next.js web arena (`frontend/`), a terminal CLI kata (`designdojo interview`), and a Model Context Protocol server (`designdojo mcp`) |
| Interview engine | `backend/src/designdojo/` — a LangGraph turn pipeline over a Pydantic `InterviewState` |
| Panel | Moderator, Requirements Analyst, Data Architect, Scalability Skeptic, Hiring Manager |
| Stages | `CLARIFYING` → `HIGH_LEVEL` → `DEEP_DIVE` → `WRAP_UP` |
| Outcome | 100-point weighted score, five belt ranks, verbatim transcript evidence |

Related documents:

- [User Guide](./USER_GUIDE.md) — the web UI, CLI, and MCP walkthrough.
- [System Architecture](../architecture/SYSTEM_ARCHITECTURE.md) — topology and turn pipeline.
- [Agent Behavioral Contracts](../architecture/AGENT_CONTRACTS.md) — the C1–C9 invariants each agent enforces.

---

## 1. The five-agent panel

| Agent | Role | Behaviour |
|---|---|---|
| **Moderator** (`moderator`) | Supervisor and gatekeeper | Owns the floor. Enforces one specialist per turn, honours `@mentions`, evaluates stage exit criteria, and triggers promotions. Never answers technical questions itself. |
| **Requirements Analyst** (`analyst`) | Product Owner for the clarifying stage | Answers scope, scale, traffic and latency questions from the kata's frozen `clarification_bank`, and refuses to design. Insists on concrete numbers. |
| **Data Architect** (`architect`) | Storage and data-model interrogator | Probes partition keys, consistency models, replication, indexing and caching trade-offs, grounded in the kata's `question_bank.data_architect`. |
| **Scalability Skeptic** (`skeptic`) | Adversarial stress-tester | Injects 100× traffic bursts, regional outages, cache stampedes and single points of failure, grounded in `question_bank.scalability_skeptic`. |
| **Hiring Manager** (`hiring_manager`) | Rubric evaluator | Collects verbatim evidence across turns and issues the scorecard and belt at `WRAP_UP`. Refuses score manipulation and premature scoring. |

```mermaid
graph TD
    Candidate([Candidate]) <--> Moderator[Moderator]
    Moderator --> Analyst[Requirements Analyst]
    Moderator --> Architect[Data Architect]
    Moderator --> Skeptic[Scalability Skeptic]
    Moderator --> HM[Hiring Manager]
    Analyst -.answers from clarification_bank.-> Candidate
    HM -.evidence-backed scorecard.-> Candidate
```

The Moderator is implemented as a LangGraph supervisor node: every turn enters
`pre_turn_workers` → `moderator_supervisor`, which selects exactly one speaker
(`analyst`, `architect`, `skeptic`, `hiring_manager`, or `moderator`), and then runs
`post_turn_workers`. See [System Architecture](../architecture/SYSTEM_ARCHITECTURE.md) for the
full node list.

---

## 2. The four-stage state machine

| Stage | Focus | Deterministic exit gate (Python, `stage_gate_status`) |
|---|---|---|
| `CLARIFYING` | Scope, scale and constraints | ≥ 2 substantive functional requirements, ≥ 1 non-functional requirement, and ≥ 2 scale estimates that contain an actual quantity |
| `HIGH_LEVEL` | Core components and data flow | ≥ 2 components mentioned, **or** a whiteboard that is genuinely architectural (≥ 2 graph nodes, or arrow syntax / architecture keywords in a non-trivial text sketch) |
| `DEEP_DIVE` | Storage, partitioning, failures | Architect and Skeptic have each spoken ≥ 2 times, and `turnCount >= 12` |
| `WRAP_UP` | Evaluation | Terminal. The Hiring Manager produces the scorecard |

Stage promotion is decided in code, not by the model. The candidate may also ask for
promotion explicitly (`action: "advance_stage"`), but the Moderator still applies the same
gate and explains what is missing when the gate is not met. A candidate may request an early
wrap-up (`action: "request_wrap_up"`), which is only granted as a **provisional** scorecard
after explicit confirmation (`action: "confirm_provisional"`).

The gate logic normalises requirement text (case, punctuation) and rejects padding: short
strings, strings without letters, and scale estimates without a quantity do not count.

---

## 3. The rubric and belt progression

The rubric has four dimensions with fixed integer weights:

| Dimension | Weight |
|---|---:|
| `requirements_gathering` Requirements Gathering | 20% |
| `data_modeling` Data Modeling | 25% |
| `scalability_reasoning` Scalability Reasoning | 30% |
| `trade_off_articulation` Trade-Off Articulation | 25% |

Each dimension is graded 1–5 from verified evidence and engine state, then weighted:
`total = round(Σ (grade / 5) × weight)`. Scores are 100% pure code — the LLM never computes,
modifies or overrides a score or a belt.

| Belt | Total score |
|---|---|
| White | `< 60` |
| Yellow | `60 – 74` |
| Green | `75 – 84` |
| Blue | `85 – 94` |
| Black | `≥ 95` |

Two additional rules apply on top of the score bands:

1. **Insufficient-evidence guard.** If more than one dimension has zero verified evidence, a
   belt of Green or higher is demoted to Yellow.
2. **Session ceiling.** Every kata declares a structural `[floor → ceiling]` belt range, and
   every sampled session carries `session_belt_ceiling`. An earned belt is clamped to that
   ceiling, so an easier kata can never grant Black.

### Belts attach to sessions, not briefs

Belts are bounded by a **parameterized session**: a brief plus one parameter tuple from the
brief's `structural_metadata.parameter_tuples` (for example `url_prod_green`,
`notif_blast_blue`, `feed_celebrity_black`, `toll_tet_black`). Each tuple carries its own
`scale_input` (writes/day or month, read-to-write ratio, record size, retention, peak factor)
and a calibrated belt. The session sampler (`session_sampler.sample_session`) resolves the
brief's `[floor, ceiling]` range, scores every tuple deterministically against the tuple's
calibration, and picks a tuple whose computed belt matches the requested target belt. The
session then carries `derived_scale_metrics` (QPS, storage growth, key-space runway) and
`derived_scale_facts`, which the panel uses for factual consistency checks.

A request may name a `target_belt` (`white` … `black`) or leave it unset ("Auto"), in which
case the sampler prefers the brief whose ceiling sits closest to the target difficulty.

---

## 4. The problem katas

Katas are JSON files in `data/problems/`, loaded by `ProblemLoader` and surfaced by the UI,
the CLI (`designdojo problems`) and the API (`GET /interview/problems`).

| Kata id | Title | Belt range | Parameter tuples |
|---|---|---|---:|
| `url-shortener` | Design a URL Shortener (TinyURL / Bitly) | `white → green` | 4 |
| `notification-service` | Design a Notification Service (push / email / SMS) | `white → blue` | 5 |
| `news-feed` | Design a News Feed (Twitter / Instagram) | `yellow → black` | 6 |
| `vietnam-toll-network` | Design an Automated Toll Bridge Collection System (Vietnam) | `yellow → black` | 5 |
| `rate-limiter` | Design a Distributed Rate Limiter | `white → blue` | 4 |
| `chat-messaging` | Design a Chat Messaging System | `yellow → black` | 4 |
| `ride-hailing` | Design a Ride-Hailing Platform | `yellow → black` | 4 |
| `video-streaming` | Design a Video Streaming Platform | `yellow → black` | 4 |
| `payment-ledger` | Design a Payment Ledger | `green → black` | 3 |
| `web-crawler` | Design a Web Crawler | `white → green` | 3 |

Each kata file provides the material the panel needs:

| Field | Used for |
|---|---|
| `prompt` | Opening challenge text shown to the candidate |
| `belt_range` | `{ "floor", "ceiling" }` eligibility and score ceiling |
| `seed_requirements` | Canonical scope anchors: scale, latency/consistency/durability, functional list |
| `expected_components` | Component set matched against `componentsMentioned` by Data Modeling scoring |
| `clarification_bank` | Frozen question/answer pairs — the Requirements Analyst answers from here, each with `unlocks` tags |
| `question_bank` | `data_architect`, `scalability_skeptic`, `hiring_manager` prompt material |
| `common_pitfalls` | Canon pitfalls the Data Architect can refuse to enumerate |
| `structural_metadata` | `template_id`, `canonical_architecture`, stakeholder count, completeness categories, breaking parameters, `parameter_tuples` |
| `rubric` / `rubric_anchors` / `c9_signals` | Anchor text consumed by the deterministic scorer |

### Requirements Analyst answers from the `clarification_bank`

The analyst does not invent numbers. When the candidate asks a scope question the kata
answers, the bank entry's `answer` is returned verbatim (with its provenance), and its
`unlocks` tags are recorded. Katas ship 4–6 bank entries — `vietnam-toll-network` has 6,
covering RFID identification, gate policy, external fee API SLA, idempotency, ledger and
holiday surge.

### Deep-dive coverage topics

The deep-dive checklist is fixed in code, not per-kata: `sharding`, `caching`,
`failure_resilience`, and `replication_consistency`. A topic is covered only when the
candidate **asserts** a decision about it during `DEEP_DIVE`; questions ("can we cache
fees?") never count, and the evidence quote is the assertion sentence. The checklist is
exposed as `coverage_topics` so the UI can show what is still outstanding before wrap-up.

---

## 5. Deployment modes at a glance

`Settings.deployment_mode` is `local` or `cloud` (`DEPLOYMENT_MODE`), and it changes who
supplies models, whether accounts exist, and how data is stored.

| Area | Local (`DEPLOYMENT_MODE=local`, the packaged default) | Hosted Cloud (`DEPLOYMENT_MODE=cloud`) |
|---|---|---|
| Who supplies models | **Nobody** — the deployment supplies no models. The user attaches their own provider per aspect (`analyzer`, `interviewer`, `vision`) via `~/.designdojo/config.json`, `.env`, the Settings modal, or per-request `X-LLM-*` / per-aspect headers. | The hosted service supplies and meters models behind a Free Tier; users may override at any time with their own keys (BYOK). |
| Accounts and auth | Off by default; the packaged app has no login and sessions are ownerless. `AUTH_ENABLED` can switch auth on for development. | On. HS256 access tokens, rotating refresh tokens, signed guest tokens, and revocable read-only share links. |
| Session ownership | Single-user; the session id is the capability. | Every session is owned by a user or guest; foreign access returns a uniform `403`. |
| Persistence | SQLite (WAL) at `data/checkpoints/interviews.db`; traces at `data/observability/traces.db` | OCI MySQL HeatWave (`mysql+pymysql://…`), versioned SQL migrations, OCI Object Storage for diagrams |
| BYOK credentials | Persisted locally by the user (or per-request headers). | Zero persistence: browser `sessionStorage` plus a per-request Python `ContextVar`; `POST /api/config` is locked (HTTP 403). |
| Free Tier pacing | Not applied. | Hourly quotas and GCRA pacing per subject, with HTTP `429` and `Retry-After`. |
| Local-only features | Ollama, managed SSH tunnel, OpenRouter OAuth PKCE, config persistence, on-disk traces | Ollama and SSH tunnels are rejected (HTTP 422 / 403); local models cannot be reached from the host. |

In both modes, `mock` remains the deterministic fallback provider when no credentials are
configured, so tests and offline demos need no network access.

---

## 6. What ships today

- **Interactive arena** with a live whiteboard, four-tab workspace, diagram attachments,
  scorecard modal, share links, and a trace inspector.
- **Evidence-backed scoring** with verbatim quote verification against candidate turns.
- **Memory management** — stale refetchable tool outputs are cleared and older dialogue is
  summarised deterministically, so a long session stays within its token budget.
- **Four static katas** with calibrated parameter tuples (20 tuples total).
- **Observability** — every turn writes a span tree (analyzer, OpenJev, moderator, speaker,
  overhead) to a local trace store.
- **Optional OpenJev verifier** (`off` / `shadow` / `active`) that audits high-stakes routing
  decisions; the pipeline runs identically without it.

Diagram *ingestion into the engine* (OCR / vision parsing of a pasted image) is **not**
shipped: attachments are validated, stored, and shown, but the panel does not read their
pixels. Speech-to-text is likewise not wired into the product. Both are planned work, not
current behaviour.
