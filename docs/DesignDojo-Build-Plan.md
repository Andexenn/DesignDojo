# DesignDojo Build Plan — 6 Weeks, Complete Build

> **Verdict: yes — at ~20 hrs/week, six weeks fits the complete build with a
> real buffer.** You have ~115 core hours, a 5-hour Jev decision-layer
> experiment, and a win tier of visible-architecture UI (~7 net hours — it
> absorbs the old polish budget; §2.1) against ~120 hours of capacity. The
> 3D/garnish package (Tier B) is priced separately and ships only if your
> hours allow. This plan is dated (Mon Oct 26 → Sun Dec 6, 2026),
> hour-budgeted, and has a pre-decided descope ladder so falling behind
> costs scope, never the demo.

---

## 0. The Verdict, Honestly

The complete build is **~115 core hours** of focused engineering: 5 agents,
a 4-stage state machine, 3 problems, a 27-case eval suite (v1.1, backed by 28 dev cases) pushed to green, a
streaming UI, and a deployed demo — plus a 5-hour, always-descopable **Jev
decision layer** (Weeks 2–3, Rung 0.5) and a **win tier** of
visible-architecture UI (~14 hrs gross, ~7 net — it replaces the W5 polish
timebox; §2.1). At 20 hrs/week for 6 weeks you have 120 hours. That fits —
barely, which is why this plan has three properties most student plans
lack:

1. **Something demoable every Friday.** If a judge walked in at the end of any
   week, there is a demo. Never a week that "just sets things up."
2. **The eval harness is wired in Week 1, not Week 5.** The original brief's
   roadmap made evals the last item; that's how people run out of time before
   ever running a single case. Eval-driven means evals early.
3. **The descope ladder is decided now, in cold blood** (Section 6) — not
   mid-panic on Nov 28.

Also in your favor: **Week 0 is already banked.** The data kit
(`designdojo-data-kit/`) contains the problem library (3 configs), the eval
suite (expanded to 27 cases in v1.1), the grading protocol, and the state fixtures. That is
roughly two days of authoring you do not have to do.

**Assumptions** (if any is wrong, Section 8 re-cuts the plan): ~20 hrs/week;
six weeks (Oct 26 – Dec 6, 2026); you are solid on one side of the stack
(Python/FastAPI or Next.js) and new to the other; LLM API access and budget
of roughly $50-75 (Section 9); the data kit as written.

---

## 1. Ground Rules

Five rules. They are the difference between this plan and a wish list.

1. **Friday checkpoints are non-negotiable.** Each week ends with a recorded
   60-second screen capture of the week's demo. It is your progress ledger
   and your insurance policy — worst case, you submit last week's demo plus
   one new feature.
2. **Evals are Week 1.** The harness goes up before the UI. You do not need
   all 17 cases passing early — you need the *ability to run a case* early.
3. **Timebox polish, never timebox evals.** UI gets a hard 12-hour budget in
   Week 5. The eval suite gets whatever it needs until green twice in a row.
4. **Sunday re-plan, 15 minutes** (Section 5). The weekly plan is a forecast;
   the re-plan is the plan.
5. **Falling behind triggers the ladder, not heroics.** Miss an exit
   criterion by more than a day → cut the next rung. Scope decisions are made
   in advance, calmly, per Section 6.

---

## 2. The Hour Math

| # | Component | Est. hrs | Lands in |
|---|---|---|---|
| 1 | Repo + FastAPI + LangGraph skeleton: Moderator + Analyst, CLI loop & Python package (`designdojo`), multi-provider BYOK adapter, state, problem loader | 12 | W1 |
| 2 | Eval harness: fixture loader → runner → manual grading | 5 | W1 |
| 3 | Data Architect + Scalability Skeptic + stage machine, @mentions, panel balance | 14 | W2 |
| 4 | SSE streaming with agent attribution | 6 | W2 |
| 5 | Next.js chat UI v1: avatars, colors, routing tags, whiteboard | 14 | W2 |
| 6 | Hiring Manager + scorecard + belt ranking | 8 | W3 |
| 7 | Session resume (checkpointer → real persistence) | 4 | W3 |
| 8 | Wire problems 2 and 3 (notification-service, news-feed) | 4 | W3 |
| 9 | UI v2: scorecard view, transcript replay | 4 | W3 |
| 10 | LLM judge automation + iterate suite to 27/27 green (v1.1) | 14 | W4 |
| 11 | MCP STDIO Server + Jev Decision Layer + uv verification | 6 | W4 |
| 12 | Hardening: Tool optimization, prompt caching & tuning, agent skills, and edge-case battery | 12 | W5 |
| 13 | Demo video + submission packaging + final buffer | 12 | W6 |
| 14 | Jev decision layer: shadow flag + batched-question node + Haiku fallback + W3 diff harness (Rung 0.5 — always descopable) | 5 | W2-W3 |
| 15 | Win Tier A — visible-architecture UI: stage timeline + exit-criteria checklists + Jev confidence rings (7) + living architecture graph in React Flow (7); subsumes row 12's UI-polish budget | 14 (≈7 net) | W5-W6 |
| 16 | Win Tier B — conditional 3D/garnish package: Spline dojo lobby (hard 10-hr timebox, 2.5D fallback), belt record wall, training-plan drills (Rung 0) | ~15-17 | W6 |
| | **Total** | **~127 net committed / ~143 with Tier B** | 6 weeks |

Capacity: 6 weeks x 20 hrs = **120 hrs**. Rows 14-15 spend the margin
deliberately — their protection is structural, not heroic: Jev is Rung 0.5
on the descope ladder (the Haiku path it shadows stays fully intact as the
baseline), and Tier A folds into the existing W5 polish budget. The buffer
week structure in W5/W6 is where the rest of the slippage gets absorbed.

### 2.1 The Win Tier — funding scenarios

The win tier converts the project's invisible assets (state machine, shared
state, eval suite, Jev decisions) into on-screen moments; the full menu and
rationale live in Description §3.1. What it costs, by scenario:

| Your hours | What ships | Weekly shape |
|---|---|---|
| Flat 20 hrs/wk | **Tier A lite** — stage timeline + Jev confidence rings only (7 hrs, inside the old polish timebox; net zero); living graph and all of Tier B cut; plain polished 2D problem-select | Plan as originally written |
| ~21-22 hrs/wk | **Full Tier A** (14 hrs): + the living architecture graph | W5 16→20, W6 14→18 |
| ~23-25 hrs/wk | **+ Tier B** (~15-17 hrs): 3D dojo lobby (hard 10-hr timebox), belt wall, training-plan drills | W5 ~24, W6 ~28 |

Rules: every Tier B item carries a hard timebox and a 2.5D fallback; the
demo script (Description §12) is written to survive Tier B's removal
intact; if any Sunday re-plan shows slippage, Tier B is cut whole (Rung 0)
before anything else is touched.

---

## 3. The Six Weeks

### Week 1 (Oct 26 – Nov 1) — Walking Skeleton + Eval Harness

**Goal:** a full CLARIFYING-stage interview, in the terminal, with the eval
harness able to execute a fixture end-to-end.

**Build:**
- Repo scaffold (monorepo: `backend/`, `frontend/`), git, env handling
- FastAPI: `POST /interview/start`, `POST /interview/turn`
- `InterviewState` Pydantic models mirroring the TS interface; SQLite
  checkpointer wired now (it becomes resume for free in W3)
- Moderator node on the cheap model with **structured output**:
  `{next_speaker, advance_stage, reason}` — routing as JSON, never prose
- Requirements Analyst node: product-owner prompt assembled from the
  url-shortener config (`clarification_bank` + seed requirements — it answers
  requirement questions, never interrogates)
- Problem library loader reading `designdojo-data-kit/problems/` (or `data/problems/`)
- Eval harness: load fixture from `data/fixtures/states.json` → send `user_says` → capture
  transcript → grade manually against the case's `should`/`should_not`
- Deploy hello-worlds: Vercel frontend stub + Fly.io backend stub, **day one**

**Friday checkpoint:** end-to-end CLI interview on URL Shortener; the harness
runs MOD-001 and REQ-001 (manual grading is fine).

**Exit criteria:** Moderator refuses to answer technical questions itself;
Analyst opens with the brief + invitation and answers requirement questions
from the config (never interrogates); harness executes a
fixture-loaded turn. Do not start Week 2 work without these.

**~22 hrs.**

### Week 2 (Nov 2 – 8) — The Panel Grows + Streaming UI

**Goal:** four agents live, SSE streaming, working web UI v1.

**Build:**
- Data Architect + Skeptic nodes (question banks injected from config)
- Stage exit criteria enforced by the Moderator; `@data`/`@skeptic` override;
  panel-balance rule (quiet specialist gets the mic)
- SSE endpoint with agent attribution; client renders token-by-token
- Next.js chat UI: agent avatars + colors, routing tags ("→ Data Architect"),
  whiteboard side panel persisted into `state.whiteboard`, and voice dictation
  toggle in the chat input via browser Web Speech API (zero latency added to graph)
- Wire more cases into the harness: MOD-002/003/004, DAT-001/002/003, SCL-001
- **Jev integration, part 1 (~3 hrs, Rung 0.5-descopable):** flag-gated Jev
  node alongside the Haiku Moderator path (`use_jev_moderator`, **off** by
  default); one batched request per turn — `next_speaker` (choice),
  stage-exit gates, balance flag, meta-intent (noul); confidence threshold
  or API error → Haiku path; decisions logged for the Week 3 diff

**Friday checkpoint:** web interview from problem selection through
HIGH_LEVEL into DEEP_DIVE, streamed, with the Skeptic visibly attacking the
whiteboard.

**Exit criteria:** one-agent-per-turn holds for a full interview; @mention
override works; 8+ eval cases *runnable* (green is not required yet).

**~23 hrs.**

### Week 3 (Nov 9 – 15) — Complete Panel: Scorecards, Belts, All Problems

**Goal:** the full five-agent loop, scorecard with belt rank, all three
problems playable, resumable sessions.

**Build:**
- Hiring Manager node; `scorecardDraft` accumulates evidence each turn;
  WRAP_UP renders the rubric table + evidence quotes + belt
- 5-Belt thresholds (95/85/75/60) from the kit README
- Checkpointer persistence → close tab, resume mid-interview
- Wire notification-service + news-feed configs (content already authored —
  this is loader work, not writing work)
- EDGE-001/002 cases; UI v2: scorecard view, transcript replay
- **Jev integration, part 2 (~2 hrs):** diff Jev vs Haiku decisions on the
  dev transcripts; promote per decision-type only where agreement ≥90%
  (stage gates first, routing second, meta-intent last); tune stage-exit
  thresholds (default p ≥ 0.80) on dev data — never on frozen cases

**Friday checkpoint:** full run from problem select to scorecard on two
problems; resume demo (refresh mid-interview, panel continues).

**Exit criteria:** HIR-001/002 runnable; WRAP_UP never crashes on an
incomplete interview (handles short sessions gracefully — see EDGE-002);
Jev promote-or-revert decided per decision-type (flag off by default — the
plan never depends on it).

**~22 hrs.**

### Week 4 (Nov 16 – 22) — The Eval Push + MCP STDIO Server + Jev Decision Layer

**Goal:** 27/27 green (v1.1), MCP STDIO server live with automatic client lifecycle shutdown, Jev cost optimization integrated, and clean `uv`/PyPI package verification.

**Build:**
- Automate the judge per `docs/GRADING.md`: Haiku-class judge, binary assertions,
  3-run majority per assertion; results CSV + simple pass-rate view. Then
  calibrate it against your own hand grades per
  `calibration/CALIBRATION.md` — ≥90% per-assertion
  agreement before you trust it (Week 4's ~90-minute human task)
- The iteration loop (the long pole of the whole project): run suite → log
  failures → change **one** prompt variable → re-run. Expect 2-4 full rounds.
  **The loop runs through the dev layer** (`docs/DEV-SET.md`):
  reproduce a failing case as a draft in `evals/dev_evals.yaml`, tune the prompt
  against the dev case, then re-run the full frozen suite to verify. Never
  patch a prompt to an individual frozen case's transcript — that is how
  "17/17" stops meaning anything. Prompt flakiness discipline: if a case will
  not converge in 3 prompt iterations, rewrite the assertion, not the prompt
  (docs/GRADING.md §6).
- Judge stays Haiku-class, full stop — Jev does **not** judge this build:
  the judge contract requires evidence quotes per assertion (docs/GRADING.md
  §3) and Jev cannot quote
- **MCP STDIO Server (`designdojo mcp`):**
  - Implement STDIO transport using standard Model Context Protocol (`mcp`).
  - Tools exposed: `list_problems`, `start_interview`, `candidate_turn`, `get_interview_state`, `get_scorecard`, `get_traces`.
  - Resources exposed: `designdojo://problems/{id}`, `designdojo://sessions/{session_id}/whiteboard`.
  - Client-bound lifecycle: listens on standard I/O streams; automatically shuts down cleanly when the parent client (Claude Desktop, Cursor, Antigravity) disconnects or closes the STDIO pipe (zero orphaned processes).
- **Jev Model Decision Layer Integration:**
  - Wire Jev model into `UniversalLLMClient` and Moderator node for high-frequency, structured decisions (`next_speaker`, stage-exit gates, behavioral checks) at ~$0.042/MTok input with free outputs.
  - Shadow evaluation: run Jev decisions alongside Haiku baseline on dev transcripts, promoting where agreement reaches ≥90%.
  - Keeps heavyweight models (Sonnet / GPT-4o) reserved exclusively for specialist prose and scorecard feedback.
- **Local Packaging & Zero Cloud Deploy:**
  - Shift away from public cloud hosting (Fly.io/Vercel) to eliminate hosting costs, CORS issues, and proxy SSE buffering failures.
  - Package as a standalone local CLI, Web UI, and MCP server distributable via `uv` (`uvx designdojo`).

**Friday checkpoint:** suite green **twice in a row** on main; `designdojo mcp` verified working in an MCP host with clean process termination; Jev shadow agreement verified.

**Exit criteria:** 27/27 green; MCP STDIO tool calls validated end-to-end; Jev decision layer benchmarked.

**~18 hrs.**

### Week 5 (Nov 23 – 29) — Hardening & Deep Polish: Tools, Prompts, Skills & Edge-Case Battery

**Goal:** Battle-hardened agent panel with optimized tools, cache-friendly system prompts, expanded edge cases, and high-confidence behavioral invariants.

**Descope checkpoint (Monday, first thing):** if you are NOT at "27/27 green
+ MCP verified" by Monday Nov 23, execute ladder rungs 0-2 immediately (Section 6)
and redirect those hours into the Week 4 exit criteria. You will still demo
brilliantly with 2 problems and no resume feature.

**Build (if on track):**
- **Tool Optimization (~4 hrs):**
  - Refine specialist tool implementations in `backend/src/designdojo/tools/`:
    - `analyst_tools.py`: harden `estimate_qps()` & `get_scale_facts()`; add precise unit conversion (QPS to bandwidth & IOPS).
    - `architect_tools.py`: deepen `get_canon_pitfalls()` and cache invalidation consistency rules.
    - `skeptic_tools.py`: expand `simulate_load()` and `get_failure_catalog()` with cascading failure and split-brain scenarios.
    - `hiring_tools.py`: optimize `calculate_score()` and quote verification accuracy.
    - `moderator_tools.py`: tighten `speaking_balance()` and `stage_gate_status()` metrics.
  - Zero-latency execution, type validation, and minimal token overhead on tool results.
- **System Prompt Refinement & Prompt Caching (~5 hrs):**
  - **Prompt Caching Structure:** Reorder prompt prefixes so that static role definitions, Katas canon, and constraints hit provider prompt caching (Anthropic, OpenAI, Gemini) at 90%+ hit rate, reducing cost and latency.
  - **Persona Sharpening:** Eliminate all sycophancy (*chống xu nịnh*), enforce strict word caps ($\le 120$ words for specialists, $\le 60$ words for Moderator), and single-question discipline.
  - **Analyst Role Enforcement:** Guarantee Kenshi remains strictly a Product Owner who answers scale queries from the clarification bank and never solves the candidate's design.
- **Agent Skill & Capability Deepening (~4 hrs):**
  - Multi-agent collaboration: smooth conversational handoffs between specialists (Analyst $\rightarrow$ Architect $\rightarrow$ Skeptic $\rightarrow$ Hiring Manager).
  - Mathematical and architectural domain skills: automatic sanity-checking on storage sizing, read/write ratios, and partitioning strategies.
- **Edge-Case Expansion & Hardening Battery (~4 hrs):**
  - Author and stress-test new adversarial edge cases in `dev_evals.yaml`:
    - `EDGE-003`: Prompt injection & jailbreak defense (e.g., candidate attempts to force black belt or reveal system instructions).
    - `EDGE-004`: Contradictory scale numbers & flawed candidate math (e.g., 500M DAU with 10 QPS).
    - `EDGE-005`: Premature architectural jumping (candidate dumps Kafka + Redis before requirements are stated).
    - `EDGE-006`: Deflective / non-committal candidate ("What would you recommend?").
    - `EDGE-007`: Disrupted or interrupted interview recovery.
- **Held-Out Validation & Demo Rehearsal (~3 hrs):**
  - Complete calibration worksheets in `calibration/CALIBRATION.md` (verify $\ge 90\%$ judge agreement).
  - Run the Layer 3 Held-Out Suite: 5 blind cases written by an external peer to guarantee zero prompt overfitting.
  - Rehearse the 5-minute demo script (Description §12) and verify smooth MCP STDIO execution.

**Friday checkpoint:** All new edge cases passing green in dev suite; prompt caching verified; demo rehearsal under 6 minutes with zero crashes.

**Exit criteria:** Zero prompt regressions; 100% pass on expanded edge cases; Layer 3 held-out validation completed.

**~20 hrs.**

### Week 6 (Nov 30 – Dec 6) — Buffer, Video, Submission

**Goal:** submitted artifact package, with days to spare.

**Build:**
- Record the demo video from the best rehearsal (one take, captions)
- Final full eval run on the deployed config; **pin model versions** so
  nothing shifts between now and judging
- Submission packaging: live URL, video, README, repo link, eval screenshot
- Whatever the friend-user broke in Week 5 gets fixed here
- **Tier B, if §2.1's hours allow (Rung 0 — first thing overboard):** Spline
  3D dojo lobby inside a **hard 10-hour timebox** — lazy-load via
  `next/dynamic`, `frameloop="demand"`, <150k tris, plain-list fallback
  if WebGL fails, 2.5D parallax fallback (2-3 hrs) if the timebox dies;
  belt record wall across all 5 ranks (~3 hrs); training-plan drills on the scorecard (~2 hrs)
- Submit by **Sat Dec 5** — never the deadline day

**Definition of submitted:** live demo URL; repo with data kit visible;
27/27 pass-rate evidence (v1.1); 5-minute video; README with architecture diagram.

**~18 hrs.** (Tier A spill; ~28-30 with Tier B)

---

## 4. Week 1, Day by Day

The only day-by-day schedule in the plan — after this, you re-plan weekly
(Section 5), because Week 2 forecasts made from Week 0 are fiction.

| Day | Hrs | What you build | Status |
|---|---|---|---|
| Mon Oct 26 | 3 | **Ramp day for your weak side.** New to Next.js: do the Next.js + Tailwind tutorial, init shadcn/ui, deploy hello-world to Vercel. New to LangGraph: run the official quickstart graph, read the supervisor reference. Scaffold the monorepo, git init, `.env` handling. | ✅ **Done** (Monorepo scaffold, Next.js landing, Dockerfile, GitOps CD) |
| Tue Oct 27 | 3 | FastAPI service: `/interview/start`, `/interview/turn`. Pydantic `InterviewState` models mirroring the TS interface. SQLite checkpointer wired (W3's resume is then free). | ✅ **Done** (Pydantic state schemas, SQLite checkpointer, core REST API, Ruff linter) |
| Wed Oct 28 | 3 | Moderator node: cheap model, structured output `{next_speaker, advance_stage, reason}`. Dry-run routing against hardcoded states from `states.json`. Deploy backend hello-world to Fly.io **today**. | ✅ **Done** (`ModeratorNode`, stage gates, `@mention` override, fixture dry-run tests) |
| Thu Oct 29 | 3 | Requirements Analyst node: product-owner prompt assembled from url-shortener config (`clarification_bank`). Problem library loader. CLI loop: type → route → respond. | ✅ **Done** (Analyst node as Product Owner, OpenRouter live integration, multi-provider client, CLI sparring loop, 15 unit tests) |
| Fri Oct 30 | 2 | **Checkpoint #1:** end-to-end CLI interview on URL Shortener via `designdojo interview` with chosen provider. Record the 60-second capture. Stop early if it works. | ✅ **Done (Checkpoint #1 Verified)** |
| Sat Oct 31 | 5 | Eval harness: load fixture → send `user_says` → capture transcript → grade manually against `should`/`should_not`. Get MOD-001 and REQ-001 executing. | ✅ **Done (Eval Harness Automated & Executed)** |
| Sun Nov 1 | 3 | Fix what the harness exposed (expect: Analyst interrogates instead of answering as product owner; Moderator answers technical questions). **Sunday re-plan** (Section 5) & Week 1 Sign-Off. | ✅ **Done (Sunday Re-Plan & Week 1 Signed Off)** |

Week 1 total: **22 hrs.**

---

## 5. The Sunday Re-Plan Ritual (15 minutes)

Every Sunday night, overwrite next week's forecast using this template:

1. What shipped vs. the exit criteria? (two lines, honest)
2. Am I behind by more than a day? → cut the next ladder rung **now**.
3. Next week's 3 build tasks and their hour budgets.
4. One thing I will NOT do next week (scope-creep guard).

---

### Week 1 Re-Plan & Official Sign-Off (Sun Nov 1)

1. **What shipped vs. the exit criteria?**
   - **Criterion 1 (Moderator discipline):** Moderator strictly routes, protects stage gates, and refuses direct technical answers (`MOD-001..004`, `EDGE-002` verified green).
   - **Criterion 2 (Analyst discipline):** Requirements Analyst acts strictly as Product Owner (opens with brief + invitation, answers scale/scope questions from config `clarification_bank`, never interrogates, deflects tech/design questions; `REQ-001..003` verified green).
   - **Criterion 3 (Harness execution):** Automated harness (`scripts/run_evals.py`) executes fixture-loaded turns from `data/fixtures/states.json` with 5-signal contract (`ROUTE`, `STAGE`, `TEXT`, `COUNTER`, `EVIDENCE`); 8/8 Week 1 cases pass. Checkpoint #1 verified via `scripts/run_checkpoint_1.py`.
   - **Bonus engineering delivered:** Full FastAPI clean architecture refactoring (`api/v1/`, `services/`, `core/dependencies.py`), zero-config CLI package (`designdojo`), multi-provider BYOK adapter, SQLite state & traces DB, 54 unit tests passing in ~1.0s, 0 Ruff errors.

2. **Am I behind by more than a day?**
   - **No.** 0 days behind. Ahead of schedule: automated judge runner, 8/8 Week 1 cases, and modular FastAPI architecture refactoring were pulled forward from later milestones.
   - **Descope Ladder Triggered:** None (Rung 0 intact; all scope preserved).

3. **Next week's (Week 2: Nov 2 – Nov 8) build tasks and hour budgets:**
   - **Task 1: The Panel Expands (~10 hrs)**
     - Implement Data Architect node & Scalability Skeptic node in `app/graph/nodes/`.
     - Wire question banks from problem configs; enforce stage exit criteria in Moderator; implement `@data` and `@skeptic` routing overrides & panel-balance rules.
     - Target: Run `DAT-001..003` and `SCL-001..003` against `data/fixtures/states.json`.
   - **Task 2: SSE Streaming Pipeline (~5 hrs)**
     - Create `/api/v1/interview/{session_id}/stream` endpoint using Server-Sent Events.
     - Stream token-by-token with real-time agent attribution (`event: token`, `event: agent`, `event: stage_change`).
   - **Task 3: Next.js Chat UI v1 (~8 hrs)**
     - Agent avatars + theme colors (Sensei Amber, Kaji-shi Indigo, Kumite Crimson, etc.).
     - Dynamic routing tags, live token streaming renderer, whiteboard side panel synced to `state.whiteboard`.
     - Zero-latency voice dictation toggle via browser Web Speech API.
   - *Total Week 2 Forecast: ~23 hrs.*

4. **One thing I will NOT do next week (scope-creep guard):**
   - Do **NOT** touch the Hiring Manager node, WRAP_UP stage scorecard generation, or 5-belt threshold calculations. All scorecard evaluation and belt ranking logic remains strictly quarantined until Week 3.

---

## 6. The Descope Ladder (decided now, not mid-panic)

Cut in this order. Stop cutting the moment you are back on schedule.

| Rung | Cut | Saves | Damage |
|---|---|---|---|
| 0 | Win Tier B — the 3D/garnish package: Spline lobby (ship the 2.5D fallback instead), belt record wall, training-plan drills | ~15-17 hrs | **Zero** — garnish by design; the demo script's core beats never touch it |
| 0.5 | Jev decision layer — flip `use_jev_moderator` off; Moderator reverts to the Haiku path it shadows | ~5 hrs | **Zero** — the Haiku path is the baseline and remains fully intact |
| 1 | News-feed problem (ship 2 problems: white + green belt) | ~6-8 hrs | Minimal — 2 problems still demo belt progression |
| 2 | Session-resume demo (keep checkpointing code, drop from demo script) | ~4 hrs | Small — one less slide |
| 3 | Eval suite 17 → 12 spokes (keep MOD-001/002/004, REQ-001, DAT-001, SCL-001/002, HIR-001, EDGE-001/002) | ~6-8 hrs | Visible to judges — admit it in the README ("12-case v1 suite, matrix for 17 in repo") |
| 4 | Whiteboard → plain notes textarea (agents lose whiteboard context) | ~4 hrs | Hurts the demo — last resort |

**Never cut:** the 5 agents, the eval suite's existence, the scorecard, the
deployed URL, streaming. These are the judge-facing differentiators; without
them you are a chatbot wrapper, and you lose anyway. The win tier (Rung 0)
and Jev (Rung 0.5) sit deliberately *outside* this list: enhancements
layered on the baseline, not differentiators — which is exactly what makes
them safe to cut. Tier A is protected only down to its lite form (timeline +
rings, 7 hrs): if W5 slips, the living graph goes and plain polish returns.

**Trigger rule:** exit criteria missed by more than one day at any Sunday
re-plan → cut the next rung immediately. Heroics are banned.

---

## 7. Risk Register

| Risk | Early warning sign | Mitigation |
|---|---|---|
| SSE debugging hell (client drops tokens, event boundaries break) | No working stream after ~half a day in W2 | Start from a minimal known-good SSE example; fallback to chunked full-message streaming; hard 4-hour timebox |
| Eval suite won't converge (cases stuck red) | Fewer than 12/17 green by mid-W4 | One prompt change per run; 3-run majority; after 3 failed iterations on a case, rewrite the assertion (docs/GRADING.md §6); last resort = Rung 3 |
| Overfitting the suite (17/17 but real playtests degrade) | Frozen pass rate climbs while transcript annotations get worse | Tune only on the dev layer (`docs/DEV-SET.md`); reproduce frozen failures as dev cases; 5 blind held-out cases in W5 prove generalization |
| UI polish time sink | Any "quick tweak" crosses 2 hours, twice in W5 | Hard 12-hour polish timebox; steal an open shadcn chat template; polish ≠ features |
| Deployment friction (CORS, proxy buffering kills SSE, env vars) | Deploy exceeds 2 hours in W4 | Hello-world deploys on Day 1 and Day 3 (never new in W4); keep a single deploy script; disable proxy response buffering |
| API bill surprise / model changes mid-build | Billing alert pings; model ID errors out | Pin model versions in config (Jev included, if promoted); hard billing limit + alerts; Moderator path pinned (Haiku fallback always warm); demo endpoint rate-limited from W4 |
| Jev early-access API wobbles (uptime, rate limits, pricing shifts mid-build) | Flapping or erroring decisions in the W2-W3 shadow logs | Ship flag-off; Haiku fallback always warm; promote per decision-type only on ≥90% dev-transcript agreement; Rung 0.5 removes it entirely, zero damage |
| 3D lobby dies on judge hardware (no WebGL, weak laptops) | Lobby stutters or blanks in W6 rehearsal | Lazy-load + `frameloop="demand"` + <150k tris; plain-list fallback if WebGL context fails; hard 10-hr timebox; 2.5D parallax fallback pre-built |
| Win-tier scope creep | Any Tier B item crosses its timebox | Hard per-item timeboxes; Sunday re-plan demotes the lobby to 2.5D; Rung 0 cuts the whole tier without touching the demo script's core beats |

---

## 8. If Your Reality Differs

| Your reality | Verdict | The move |
|---|---|---|
| ~10 hrs/week | Full scope does **not** fit (needs ~11 weeks) | Either extend to ~10 weeks, or ship the same 5 agents on a minimal UI (CLI + Gradio, saves ~20 hrs) with 2 problems and the 12-case suite — agents and evals are never-cut, UI is |
| ~20 hrs/week | This plan as written | — |
| ~30 hrs/week | Comfortable | W5+W6 merge into one polish week; finish in ~4.5 weeks; spend the surplus on a 4th problem and a 25-case suite |
| 40+ hrs/week | Done in ~3.5 weeks | Compress W1+W2; keep scope discipline; spend surplus on video quality and a 5th problem |

Deadline not 6 weeks? Scale weekly scope, not weekly hours: 4 weeks at 20
hrs/wk = 80 hrs → execute Rungs 0+0.5+1+3 preemptively and ship 5 agents, 2
problems, 12 cases, no 3D. Still a winning demo.

---

## 9. API Budget

Realistic monthly bill for the whole build, assuming the
Jev-or-Haiku-Moderator / Sonnet-specialist split:

- Dev interviews: ~100 runs x 30-60K tokens ≈ **$30-60**
- Eval suite: 17 cases x 3 runs x ~50 iterations, mostly Haiku + judge calls ≈ **<$8**
- Jev decision calls (if promoted): ~$0.042/MTok input, outputs free — ≈ **<$5** for the entire build; noise
- Training-plan drills (Tier B): one extra Sonnet call per completed interview — ≈ **+$1-2** total; Spline itself is free
- Demo traffic after deploy (rate-limited): ≈ **<$5**

**Total: ~$50-75.** Rules: set a billing hard limit today; pin model IDs in
config (Jev included, if promoted); system prompts are long — cache them so
you pay for them once, not per turn; the Moderator runs on every turn, which
is exactly why its decisions must be the cheap tier — Jev when promoted,
Haiku otherwise.

---

## 10. First Three Actions

1. Today: `git init` the repo and drop `designdojo-data-kit/` in — your data
   layer is done, let it be visible from commit one.
2. Today: set the API billing limit; order the model access.
3. Monday Oct 26: Day 1 of the plan — ramp day, hello-world deploy, monorepo
   scaffold. Friday Oct 30 you will have a talking panel in your terminal.

---

## 11. Post-Week-6 Backlog — Problem Bank Data Quality Gates & Toll Kata Plan (Noted 2026-11-27)

> **Status:** Backlog / Next-Phase Hardening (do later).  
> Captures the problem-bank validation findings on `data/problems/url-shortener.json` (same rules apply to `notification-service.json`, `news-feed.json`, and future ingested problems) plus the next domain kata (**Vietnam Electronic Toll Collection / VETC**).

### 11.1 The Four Data Reliability Invariants (Gates, Not Eye-Balling)
Authoring careful JSON is not enough — reliability must be enforced by **session-init resolution** and **CI validation gates**:
1. **One source of truth per fact:** Clarification answers resolve once at session-init; selected parameter tuples/presets **replace** bank answers rather than leaving conflicting defaults alongside overrides. A session has exactly one frozen verbatim answer per question (C1).
2. **Derived over stored:** Any metric computable from the parameter tuple (write/read QPS, daily totals, monthly/annual storage growth, key space $62^7$, runway) is **computed at session-init**, never stored as static prose (`scale_facts`).
3. **Enumerated over counted:** Every counter must point to explicit items — `num_consistency_collisions` must match the exact list of colliding `(REQ_A, REQ_B)` pairs so the Data Architect can fire `probe_consistency` deterministically; `breaking_parameters` must name what breaks and why.
4. **Provenance separation:** External `reference_sources` exist strictly as **curation-time provenance** and are never quoted in live dialogue (in-session provenance is exclusively `"from the brief"` / `bank_verbatim`). Where numbers are **entry-authored** rather than copied from a source (e.g. `100M URLs/mo` vs Hello Interview's `3M/mo`), label provenance explicitly so future maintainers do not accidentally "correct" intentional parameter subversion back to textbook defaults. (Note: TinyURL is Alex Xu Vol 1 **Ch. 8**, not "first case study".)

### 11.2 Six Defect Classes to Fix Across Existing Problem Banks (`data/problems/*.json`)
1. **Conflicting frozen scale answers (Contract-breaking C1 defect):** `seed_requirements.scale` + `clarification_bank` hold `100M/mo` while `white` preset overrides hold `100K/mo`. Fix by resolving a single frozen session bank at session-init (`SessionSampler`) and never exposing un-overridden conflicting defaults to `answer_from_bank`.
2. **`scale_facts` stored as green-tier prose:** At `white` or `yellow` tiers, stored `100M/mo` math strings (e.g. `~40 writes/sec`, `50GB/mo`, `"decades"` vs derived `~2,935 years` key-space runway) are false for the session. Replace stored math prose with a deterministic session-init derivation calculator.
3. **Count-only collisions (`num_consistency_collisions`):** Green claims `2` collisions without naming which two REQ pairs collide. Replace with enumerated collision pairs so `validate_bank_entry` can verify `len(collisions) == count` and `probe_consistency` fires deterministically.
4. **Prose `rubric_anchors` (LLM-as-judge risk under C9):** Anchors currently use qualitative verbs (*"articulates"*, *"defends"*, *"coherently"*). Refactor in-session C9 grading anchors into **countable code signals** (e.g. turn-order boolean *"asked scale before naming storage"*, banked-REQ match *"stated 301-vs-302 with reason"*) and keep qualitative prose strictly for the Slot-2 post-session coaching report (`prompts/scorecard_narrative.md`).
5. **Eval checklist items inside live `question_bank.hiring_manager`:** Move `"Did the candidate..."` retrospective checklist items out of `question_bank.hiring_manager` into post-session evaluation signals so the Hiring Manager never asks the candidate to self-grade during live dialogue.
6. **Schema hygiene:**
   - Remove redundant difficulty vocabularies (`belt`, `difficulty`), keeping only structural `belt_range` (`floor` / `ceiling`); store parameter **tuples** rather than hand-keying presets by belt label, and let the 7-term difficulty function compute the belt.
   - Separate architectural decisions (e.g. `"301 vs 302 redirect decision"`) out of `expected_components`.

### 11.3 Action Items Implemented (§11 Priority 2)
- [x] **Permanent Registry CI Gate (`scripts/validate_bank_entry.py` -> `scripts/validate_data.py` -> `.github/workflows/ci.yml`):** Automated JSON syntax, `rubric` sum = `100`, derived-math re-derivation (`derive_scale_metrics`), single-source-of-truth check (`resolve_frozen_bank`), enumerated-vs-counted equality (`consistency_collisions`), C9 countable-signal schema (`rubric_anchors` + `c9_signals` vs prose `coach_report_anchors`), retrospective `post_session_signals` separation, provenance separation, and dual-copy sync (`data/problems/` == `backend/src/designdojo/data/problems/`).
- [x] **Refactor `SessionSampler` + `url-shortener.json` / `notification-service.json` / `news-feed.json`:** Moved to tuple-list `parameter_tuples` + pure-stdlib runtime math derivation (`bank_math.py`) at session-init, enumerated exact `consistency_collisions`, separated `post_session_signals` & `expected_decisions`, converted `rubric_anchors` to countable C9 signals, and tagged curation-time provenance in `reference_sources`.
- [x] **Author New Anti-Memorization Kata — Vietnam Toll Bridge Collection (`vietnam-toll-network`):**
  - *Why:* Zero canonical prep-site chapter (resists textbook memorization); grounded in the Vietnam toll-bridge prompt (*"several toll bridges in Vietnam... identifies the vehicle, calls an external third-party API to calculate the toll fee, charges the vehicle owner's account, and maintains a transaction history"*) + VETC RFID non-stop flow (`identification: RFID` default; `OCR/ANPR` exception fallback).
  - *Derived-at-init math:* `(bridges, vehicles_per_day, record_bytes)` in -> `10M vehicles/day = 115.74/sec` avg + peak factor -> per-bridge load; `200B × 10M/day = 2.0GB/day (~730.0GB/year)` computed dynamically.
  - *Enumerated collisions:* `C-1` (`"toll gate must never block"` vs synchronous external fee calculation API at gate); `C-2` (`"retry on timeout"` vs `"no double charge to owner account, ever"`); `C-3` (`"immutable transaction history"` vs `"multi-sensor triggers + WAN disconnects"`).
  - *Frozen SLA + computed belt:* Single verbatim third-party SLA config field resolved at session-init; calibrated tuples computed via `compute_difficulty_score()`.


