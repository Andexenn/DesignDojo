# ADR 0001 — Code decides, the LLM renders

- **Status:** Accepted
- **Date:** 2026-12-07
- **Related:** [Agent Contracts](../architecture/AGENT_CONTRACTS.md),
  [System Architecture](../architecture/SYSTEM_ARCHITECTURE.md)

## Context

DesignDojo runs a five-speaker interview panel (Moderator, Requirements Analyst, Data Architect,
Scalability Skeptic, Hiring Manager) whose behaviour is graded by an eval suite. The panel has to be
reproducible and auditable: the same transcript must route to the same speaker, advance the same
stage, and earn the same rubric evidence, whether the backing model is the deterministic `mock`
provider in CI or a live model in production.

Language models are good at extraction and phrasing and bad at exact bookkeeping. Asking a model
to decide "is the CLARIFYING gate satisfied?", "did the candidate cover sharding?", or "may we say
this without leaking a score?" produces drift, nondeterminism, and prompt-injection surfaces. Those
decisions are also the ones the contracts constrain most tightly — C1 (single source of truth per
fact), C2 (one question per turn), C6 (stage gates) and C9 (no premature scoring).

## Decision

Split every turn into three slots and keep all judgment in code:

1. **Slot 3 — `TurnAnalyzerWorker`** (`graph/workers/turn_analyzer.py`) makes at most **one** LLM
   call per turn to extract structure into `TurnAnalysis`: intent, requirement items, scale quotes,
   rubric evidence quotes, detected conflicts. Every extracted quote is re-verified verbatim in
   Python. On `provider == "mock"`, on a degraded budget, or on an API error, it delegates to
   `analyze_turn_offline()` with zero LLM calls.
2. **Deterministic Python decides.** `ModeratorNode.decide()` is a pure-code router; its docstring
   states that no LLM is ever invoked to pick `next_speaker` or advance a stage. C6 stage gates
   (`tools/moderator_tools.py::stage_gate_status`), C9 rubric scoring
   (`tools/hiring_tools.py::calculate_score`, weighted 20/25/30/25 and capped by the session
   ceiling) and the difficulty/belt maths (`loaders/bank_math.py`) are plain functions. The
   `GraphBuilderWorker` and `CoverageTrackerWorker` update the whiteboard graph and coverage from
   the candidate's text with keyword/regex logic.
3. **Slot 1 — `PanelRenderer`** (`graph/panel_renderer.py`) turns the code-decided intent into
   concise persona prose. Its module docstring names the invariant directly: *"Code decides. The
   LLM renders."*

Every Slot-1 utterance then passes through **`OutputGuard`** (`graph/output_guard.py`), a
deterministic post-LLM fence that enforces C9 (no mid-interview praise or belt/score vocabulary),
C1 (no fabricated out-of-bank facts, no panel-derived QPS maths during CLARIFYING), C2 (a single
focused question, no rhetorical fillers) and the word caps (specialists ≤ 120 words, Moderator ≤ 60,
configurable in `Settings`). A violation is repaired deterministically or replaced with a
contract-compliant fallback; the UI shows an *OutputGuard Rescued* or *OutputGuard Fallback
Applied* badge.

## Consequences

**Positive**

- Routing, gating and scoring are deterministic, unit-testable and identical under `mock`; the
  frozen eval suite can assert them exactly.
- Switching or downgrading a model changes wording, not behaviour. `held_out` and `mq` suites
  measure generalization instead of gate logic.
- A prompt-injection turn cannot move the stage or award a belt, because no model output is
  consumed as a decision.
- `mock` mode is fully offline, which keeps CI fast and credential-free.

**Negative / costs**

- Each code-decided rule has to be maintained as explicit logic (stage criteria, guardrail
  patterns), and new kata vocabulary can require touching `constants/architecture.py` or
  `constants/guardrails.py`.
- Two model slots exist instead of one prompt, so a turn may pay for an analyzer call plus a
  render call; latency budgets must cover both (`LLM_TIMEOUT_SECONDS`, default 30 s).
- The renderer's prose is constrained; the panel cannot "explain itself" outside what the intent
  and guardrails permit, and genuinely conversational detours are deliberately unsupported.
- Offline extraction is less nuanced than a model, so anything the regex path misses surfaces only
  through the evaluator's evidence checks, not silent model improvisation.
