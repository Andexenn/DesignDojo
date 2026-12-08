# DesignDojo — System Architecture

DesignDojo is one Python process serving a statically exported Next.js client and a LangGraph
interview engine. The organising invariant is **"Code decides. The LLM renders."**: every
routing decision, stage promotion, evidence verification, score and belt is computed in
deterministic Python, and the language model is confined to classification (Slot 3) and
phrasing (Slot 1) behind a guard.

- Panel behaviour contracts: [Agent Contracts](./AGENT_CONTRACTS.md)
- Deployment diagram: [designdojo-oci-architecture.drawio](./designdojo-oci-architecture.drawio)
- HTTP surface: [API and Streaming](./API_AND_STREAMING.md)
- Persistence: [Data and Storage](./DATA_AND_STORAGE.md)
- Security, quotas and deployment boundary: [Security and Quotas](./SECURITY_AND_QUOTAS.md)
- MCP server: [MCP Server](./MCP_SERVER.md)

---

## 1. Full-stack topology

```mermaid
graph LR
    Browser[Browser] -->|HTTPS| Caddy[vm-caddy reverse proxy]
    Caddy -->|127.0.0.1:8000| App[designdojo-app<br/>FastAPI + LangGraph]
    App -->|StaticFiles| Static[static/ Next.js export]
    App -->|REST + SSE| API[api/v1 routers]
    API --> Svc[services/]
    Svc --> Graph[graph/ LangGraph]
    Graph --> Analyzer[Slot-3 analyzer LLM]
    Graph --> Renderer[Slot-1 interviewer LLM]
    Graph --> Jev[Optional OpenJev verifier]
    Svc --> DB[(SQLite WAL or MySQL HeatWave)]
    Svc --> Obj[(Local disk or OCI Object Storage)]
```

### The frontend is a static export

`frontend/next.config.mjs` sets `output: 'export'`, `trailingSlash: true` and
`images.unoptimized: true`. `npm run build` emits `frontend/out`; the deployment Dockerfile
copies it to `backend/src/designdojo/static`, which is build output and never edited by hand.
The build reads `NEXT_PUBLIC_API_BASE` (empty by default, so the API is same-origin) and
`NEXT_PUBLIC_SITE_URL` (OpenGraph metadata base).

The browser talks to the API with `fetch` (and a streaming reader for SSE), not a framework
server layer. There is no Node.js process at runtime.

### `create_app()`

`designdojo.main.create_app()` builds the FastAPI application:

1. Registers a lifespan handler that starts the shared async/sync HTTP connection pools, builds
   the app-scoped `InterviewService`, optionally opens the local SSH tunnel (`local` mode with
   `SSH_TUNNEL_ENABLED`), and tears everything down on shutdown.
2. Installs a `QuotaExceeded` exception handler that returns the standard `429` headers
   (`Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`) plus the
   machine-readable quota body.
3. Adds CORS from `CORS_ORIGINS` (wildcard is only allowed without credentials).
4. Includes `api_router` (six v1 routers, see [API and Streaming](./API_AND_STREAMING.md)).
5. If `static/index.html` exists, serves `/` with rewritten OpenGraph URLs and mounts
   `static/` as the document root; otherwise `/` returns a small JSON status payload.

In cloud mode, `main.py` reads `settings.resolved_auth_jwt_secret` at import time, so a
missing `AUTH_JWT_SECRET` fails the process instead of silently generating an ephemeral key.

### Reverse proxy

In cloud, `designdojo-app` binds `127.0.0.1:8000` and is reached only through `vm-caddy`,
which terminates TLS, caps request bodies at `6 MB`, flushes streaming responses immediately
(`flush_interval -1`, 180 s timeouts for stream paths), and forwards the real client IP. See
[Security and Quotas](./SECURITY_AND_QUOTAS.md) for why the loopback bind matters.

---

## 2. The turn pipeline

Every candidate turn runs one compiled LangGraph (`interview_workflow`) over an
`InterviewGraphState` (the `InterviewState` plus turn-local fields such as `user_message`,
`action`, `turn_analysis`, `active_speaker`, `response_text` and `meta`).

```mermaid
graph TD
    Start([process_turn]) --> Sanitize[sanitize + truncate<br/>fast injection screen<br/>optional InputTranslator]
    Sanitize --> WG[pre_turn_workers]
    WG --> TA[TurnAnalyzerWorker<br/>Slot 3]
    TA --> JEV[OpenJevDecisionWorker<br/>off / shadow / active]
    JEV --> EX[RequirementsExtractor]
    EX --> GB[GraphBuilderWorker]
    GB --> FC[FactChecker]
    FC --> SUP[moderator_supervisor<br/>stage_gate_status + decide]
    SUP -->|route_speaker| SPK{active speaker}
    SPK --> A[analyst]
    SPK --> AR[architect]
    SPK --> SK[skeptic]
    SPK --> HM[hiring_manager]
    SPK --> M[moderator]
    A --> POST[post_turn_workers]
    AR --> POST
    SK --> POST
    HM --> POST
    M --> POST
    POST --> EV[EvidenceRecorder]
    EV --> CT[CoverageTracker]
    CT --> DD[DesignDocWorker]
    DD --> MC[MemoryCompactor]
    MC --> End([TurnResponse])
```

Node order and edges are exactly as compiled in `graph/workflow.py`:
`pre_turn_workers → moderator_supervisor → {analyst|architect|skeptic|hiring_manager|moderator}
→ post_turn_workers → END`. Inside `pre_turn_workers` the order is Slot-3 analysis, OpenJev,
extractor, `GraphBuilderWorker`, `FactCheckerWorker`, and skill detection; inside
`post_turn_workers` it is coverage, evidence, design doc, then memory compaction.

### Pre-graph stage in `graph/builder.process_turn()`

Before the graph runs, `builder.process_turn()`:

1. Sanitises the message and truncates it to `max_user_message_chars` (default 4000).
2. Increments `turnCount`, and flags `budgetDegraded` when `sessionTokensUsed ≥
   max_session_tokens` or `turnCount > max_session_turns`.
3. Screens the raw message **and** the whiteboard with the fast prompt-injection check before
   translation, so cross-lingual injection attempts skip Slot 3.
4. Optionally translates non-English input to technical English (`InputTranslatorWorker`,
   `ANALYZER` aspect, `INPUT_TRANSLATION_ENABLED`), keeping the original text in
   `ChatMessage.original_content`.
5. Appends the candidate message (with attachment *references*, never bytes) and opens a trace.

### Slot-3: `TurnAnalyzerWorker` (`graph/workers/turn_analyzer.py`)

One structured LLM call per turn (routing role `analyzer`) produces a `TurnAnalysis`:
intent (`normal`, `prompt_injection`, `score_manipulation`, `outsourcing`, `stall`,
`early_exit`, `confirm_provisional`, `advance_stage`, `scale_revision`, `self_answered`,
`early_scorecard_request`, `mid_interview_status`), extracted requirements, scale quotes,
rubric evidence proposals, conflicts and a requested speaker domain. Every extracted quote is
verified verbatim in Python.

Offline paths that make **zero** LLM calls: `provider == "mock"`, `budgetDegraded`, the
trivial-greeting fast path (`ANALYZER_TRIVIAL_FAST_PATH`), or an API error — in which case
`offline_analyzer.analyze_turn_offline` produces a deterministic analysis.

### Optional: `OpenJevDecisionWorker` (`graph/workers/jev_decider.py`)

An external NLI decision verifier that audits high-stakes turns.

| Setting | Values | Behaviour |
|---|---|---|
| `JEV_MODE` | `off` (default), `shadow`, `active` | `off` never calls OpenJev. `shadow` runs the verifier and records calibrated scores plus *hypothetical* overrides without changing routing. `active` applies vetoes and tie-breakers to the `TurnAnalysis`. |
| `JEV_STRATEGY` | `selective` (default), `always` | `selective` only invokes the verifier for gated situations (mentions, ambiguous stage gates, cross-domain risk). |
| `JEV_BASE_URL` | URL | Empty auto-routes to `:8081` on the configured non-SaaS LLM host. |
| `JEV_TIMEOUT_SECONDS`, `JEV_*_THRESHOLD` | numbers | Timeout and confidence thresholds. |

`USE_JEV_MODERATOR=true` is the legacy switch that implies `JEV_MODE=active`. When
`provider == "mock"` or the analysis is offline, the verifier is skipped entirely, so CI stays
deterministic. Every outcome is recorded as a `JevTurnReport` (mode, strategy, invoked, gates
fired, scores, applied vs. proposed changes, latency) in `meta["jev"]`.

### Deterministic workers

| Worker | Module | Responsibility |
|---|---|---|
| `RequirementsExtractorWorker` | `workers/extractor.py` | Applies the verified `TurnAnalysis` to `requirements`, resolves the frozen `clarification_bank` entry, and detects dedup, stability, cross-requirement collisions, basis conflicts and completeness gaps |
| `GraphBuilderWorker` | `workers/graph_builder.py` | Parses `A -> B` whiteboard syntax into `whiteboardGraph` nodes/edges and updates `componentsMentioned` |
| `FactCheckerWorker` | `workers/fact_checker.py` | Checks claims against canon facts and classified consistency references; detects scale and magnitude mismatches |
| `ModeratorNode` | `graph/moderator.py` | `decide()` — stage gates, panel balance, stall escalation, meta intents, mention precedence, next speaker |
| `HiringManager` | `graph/workflow.py` + `tools/hiring_tools.py` | Deterministic rubric scoring, evidence verification, belt computation and clamping |
| `CoverageTrackerWorker` | `workers/coverage_tracker.py` | Marks deep-dive coverage only from candidate **assertions** in `DEEP_DIVE` (questions and clarifying turns never count) |
| `EvidenceRecorderWorker` | `workers/evidence_recorder.py` | Records rubric evidence only after the quote passes `verify_quote` |
| `DesignDocWorker` | `workers/design_doc.py` | Merge-only projection of state into the live Design Doc |
| `MemoryCompactor` | `workers/memory_compactor.py` | Clears stale refetchable tool outputs and folds older dialogue into a deterministic summary |

Skill triggers are arbitrated by fixed priority tables (for example
`ARCHITECT_SKILL_PRIORITY = (architect_consistency, architect_basis, architect_completeness)`),
so two simultaneous triggers resolve the same way every time.

### Slot-1: `PanelRenderer` + `OutputGuard`

`graph/panel_renderer.py` turns the code-decided intent draft into speech for a given
speaker using the static prompt for that persona (routing role `interviewer`), then fences the
output. `graph/output_guard.py` rejects or repairs text that breaks the runtime contracts:

- no mid-interview praise, scores or belt language (C9);
- no fabricated facts or panel-derived arithmetic outside the bank (C1);
- at most one focused floor-return question, no rhetorical filler questions (C2);
- no internal prompt leakage;
- word caps (`output_guard_specialist_max_words` 120, `output_guard_moderator_max_words` 60).

On a violation the guard retries once (`output_guard_max_retries`) and otherwise falls back to
a deterministic, contract-compliant reply. The guard outcome (`passed`, `repaired`,
`retries_used`, `violations`, `initial_violations`) is written to `state.route["output_guard"]`
and surfaced both in the transcript badge and in traces.

Some replies are deliberately never rendered by the LLM: security guardrails, the
score-manipulation refusal, the mid-interview status answer, and the provisional
wrap-up opt-out are emitted verbatim.

### Post-graph bookkeeping in `builder.process_turn()`

Token usage from the speaker, the analyzer, the moderator and the translator is summed into
`sessionTokensUsed`, `turn_metrics` is written to `state.route` (duration, latency, tokens,
context size, tok/s, compaction count, model, OpenJev invocation), and the trace records
per-stage spans: `turn`, `turn_analyzer`, `openjev.decide`, `moderator.route`,
`<speaker>.render`, and `turn.overhead`.

---

## 3. Per-aspect model routing

Models are resolved per **aspect** rather than per provider, so a deployment can run a cheap
classifier and a stronger renderer.

`Settings.resolve_task_target(task)` returns `(provider, model, base_url, api_key)` for a
task role, and `designdojo.llm.client.get_llm_client(task=...)` builds a
`UniversalLLMClient` from it.

| Role | Used by | Settings |
|---|---|---|
| `analyzer` | `TurnAnalyzerWorker`, `InputTranslatorWorker` | `ANALYZER_PROVIDER`, `ANALYZER_MODEL`, `ANALYZER_BASE_URL`, `ANALYZER_API_KEY` |
| `interviewer` (alias `renderer`) | `PanelRenderer`, scorecard narrative | `INTERVIEWER_*` / legacy `RENDERER_*` |
| `vision` | Reserved; no shipped call site | `VISION_*` |
| `default` | Everything unassigned | `LLM_PROVIDER` and the primary provider fields |

Role normalisation is explicit: `renderer` maps to `interviewer`, an unknown role maps to
`default`. A blank per-aspect field inherits the primary provider, model, URL and key.

Two isolation rules protect keys:

- **C-03 key isolation.** `resolve_task_target()` never hands the primary key to a different
  custom endpoint. If the per-aspect `base_url` has a different origin than the primary URL,
  the key is emptied unless the aspect supplies its own.
- **Request scoping.** When a request carries BYOK credentials, `get_llm_client()` prefers the
  request-scoped `ContextVar` (`core/credentials.py`) over `Settings`; a per-aspect override
  pointing at a different origin or provider drops the inherited key the same way.

`UniversalLLMClient` speaks four wire formats — OpenAI-compatible (`openai`, `openrouter`,
`groq`, `ollama`), Anthropic Messages, Gemini `generateContent`, and a deterministic `mock`
provider — and normalises usage, latency and decode speed across all of them. Private/LAN or
tunnelled OpenAI-compatible endpoints without a key are treated as self-hosted and sent a
placeholder key.

Provider selection (`resolve_provider("auto")`) picks `openrouter` for `sk-or-v1-` keys or an
OpenRouter base URL, then `openai`, `groq`, `anthropic`, `gemini`, and finally `mock`.

---

## 4. Package structure

```text
backend/src/designdojo/
├── main.py                 # create_app(), lifespan, static mount
├── cli.py                  # designdojo web|interview|config|problems|serve|traces|mcp
├── config.py               # Settings, task routing, precedence chain
├── api/
│   ├── router.py           # aggregates the v1 routers
│   └── v1/                 # system, auth, problems, interview, config, traces
├── core/                   # auth, session_access, credentials, dependencies, db,
│                           # migrations, object_storage, url_guard, usage_store,
│                           # rate_limiter, sanitizer, ssh_tunnel, network
├── graph/
│   ├── builder.py          # process_turn() entry point
│   ├── workflow.py         # compiled LangGraph
│   ├── moderator.py        # supervisor decision logic
│   ├── panel_renderer.py   # Slot-1 renderer
│   ├── output_guard.py     # post-LLM fence
│   ├── checkpointer.py     # checkpoint/active-session/idempotency store
│   └── workers/            # turn_analyzer, offline_analyzer, translator, extractor,
│                           # graph_builder, fact_checker, evidence_recorder,
│                           # coverage_tracker, design_doc, memory_compactor, jev_decider
├── llm/                    # client.py, openjev_client.py, http_pool.py
├── services/               # interview, auth, catalog, config, trace, turn_stream
├── loaders/                # problem_loader, session_sampler, bank_math, demo_sessions
├── tools/                  # analyst, architect, skeptic, moderator, hiring tools
├── prompts/                # Markdown persona prompts + registry
├── skills/                 # skill registry and directives
├── models/                 # state.py (InterviewState), analysis.py (TurnAnalysis)
├── schemas/                # request/response models
├── observability/          # tracer, trace store, span models
├── migrations/mysql/       # versioned V<timestamp>__*.sql
└── mcp/server.py           # STDIO MCP server
```

`scripts/` at the repository root holds developer tooling (eval runner, data validation); the
packaged CLI is `designdojo.cli`.

---

## 5. Request lifecycle

1. Caddy (cloud) or the browser (local) reaches the router.
2. Dependencies resolve settings, the identity (cloud), optional BYOK credentials and the
   checkpointer; session routes authorise the caller.
3. The service layer takes a per-session admission slot (a second concurrent turn on the same
   session gets `409`) and a per-session lock, then binds the request credentials to a
   `ContextVar`.
4. `process_turn()` runs the LangGraph pipeline off the event loop (`asyncio.to_thread`).
5. The new state is persisted as a checkpoint keyed by `(session_id, turn_count)`, the active
   session row and any idempotency record are updated atomically, and the response returns.
6. For the streaming route, the same turn runs in a producer task while the client receives
   `agent_status`, post-guard `token`, and `done` frames.
