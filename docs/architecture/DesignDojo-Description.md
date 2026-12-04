# Project Brief: DesignDojo 🥋 — The Complete Build

> A panel of AI engineering specialists that conducts realistic system design
> mock interviews — a five-agent panel, a four-stage state machine, a final
> scorecard with belt rankings, and an automated eval suite that proves the
> panel behaves. Built end-to-end. Competition-ready.

---

## 1. Overview

**DesignDojo** is a multi-agent AI training ground for software engineers
preparing for system design interviews — FAANG loops, internship rounds,
senior promotions.

You don't chat with a bot. You sit in front of an **interview panel**: five
specialized agents, each obsessed with a different dimension of system design,
coordinated by a Moderator that decides who speaks next and drives the
interview through its natural stages. When the panel is satisfied it has
stress-tested your design, the Hiring Manager delivers the scorecard: four
rubric dimensions, evidence-backed feedback, and a belt ranking.

This brief describes the **complete build** — the finished product as it will
be demonstrated and submitted. Everything listed here ships: the full
five-agent panel, a three-problem library spanning white to blue belt katas with 5-belt candidate ranking, the
four-stage interview loop with resumable sessions, a streaming multi-agent
chat UI with a live whiteboard panel, scorecards with belt progression, and a
17-case automated eval suite whose pass rate is tracked like CI. There is no
MVP scope in this document.

Three things a judge should remember about this project:

1. **Multi-agent orchestration.** A moderator-driven panel over a shared state
   machine — implemented with LangGraph's supervisor pattern, not five
   chatbots behind an if-statement.
2. **A real state machine.** Interviews progress through stages with explicit
   exit criteria; sessions are resumable; the user can @mention any specialist
   and the Moderator yields.
3. **Eval-driven development.** The panel's behavior is pinned by a behavioral
   test suite with a tracked pass rate. The agents ship with regression tests,
   exactly like production software.

---

## 2. The Problem

The skill tested in a system design round is not "knowing the answers." It is
**defending trade-offs under pressure, from multiple angles, out loud, while
the clock runs.** Reading architecture diagrams teaches you nothing about
that. Watching explainer videos teaches you nothing about that.

The current ways to actually practice are all bad:

* **Practicing alone is impossible.** There is no pushback, no follow-up
  question, nobody saying "sure — but what happens at 100x traffic?"
* **Human mocks are expensive and scarce.** Real engineers charge real money:
  a mock session on interviewing.io — the best-known practice platform —
  starts around $179. A weekly human-mock habit is not a realistic option for
  a student prepping for internship season.
* **Existing AI mock tools interview politely.** Most AI interviewers are a
  single agent that scores what you say. They do not pressure-test: they will
  not interrupt an unsupported claim, they will not attack your architecture
  from three directions at once, and they will never behave like an
  opinionated interview loop panel.

Students need a sparring partner. Better: a sparring *panel* — for the price
of API tokens.

---

## 3. Complete Build Scope

Definition of done for the competition submission. No "v2 later" — everything
below is built and demonstrated.

| Capability | Delivered as |
|---|---|
| Five-agent panel | Moderator + Requirements Analyst + Data Architect + Scalability Skeptic + Hiring Manager — all live, exactly one speaking per turn |
| Interview state machine | Four stages with explicit exit criteria; stage transitions surfaced in the UI |
| Problem library | 3 parameterized briefs with structural `[floor, ceiling]` belt ranges: URL Shortener (`white → green`), Notification Service (`yellow → blue`), News Feed (`yellow → black`) |
| Streaming chat UI | Next.js chat with per-agent avatars and colors, token streaming over SSE, whiteboard side panel |
| Visible-architecture UI | Stage timeline with live exit-criteria checklists + Jev confidence rings; living architecture graph that grows with the design and flashes under attack (§3.1) |
| Scorecard & belts | Evidence-backed rubric scores, 5-belt ranking (white → yellow → green → blue → black), transcript replay |
| Python package & CLI | Packaged for `pip` and `uv` distribution (`designdojo`); zero-friction setup with bundled problem library and terminal sparring CLI (`designdojo interview`) |
| Multi-provider LLM support | Universal BYOK adapter layer supporting Anthropic, OpenAI, Google Gemini, Groq, OpenRouter, and local Ollama; candidates configure keys independently (§11.2) |
| Resumable sessions | LangGraph checkpointer — close the tab mid-interview, resume later |
| Eval suite | 17 behavioral test cases, automated LLM-judge grading, pass-rate dashboard |
| Deployed demo | Public URL: frontend on Vercel, backend on Fly.io, judge-ready |

The scoring rubric is identical across problems — requirements gathering (20),
data modeling (25), scalability reasoning (30), trade-off articulation (25) —
so belt rankings are comparable. Only the problem content changes.

### 3.1 The Win Tier — architecture you can see

Judges cannot read LangGraph code, and they never see the dev-set
discipline. They reward what they can *see working*. Four of this
project's strongest assets — the stage-gated state machine, shared state
across five agents, the eval suite, and the Jev decision layer — are
invisible by default. The win tier converts each into an on-screen moment.
One design rule holds throughout: **the live-interview hot path stays 2D**
(legibility under time pressure is the UX); 3D lives in the lobby, where
the dojo metaphor pays for itself.

**Tier A — committed (folds into the W5 polish budget):**

| # | Addition | Hrs | What the judge sees |
|---|---|---|---|
| 1 | Stage timeline | 4-5 | CLARIFYING → WRAP_UP track; each stage's exit criteria as a checklist that lights up as they're met — the state machine thinking in real time |
| 2 | Jev confidence rings | 1-2 | `p(exit_gate)` as a filling ring on the timeline, live each turn — "stage transitions are calibrated decisions, not vibes" |
| 3 | Living architecture graph | 6-8 | React Flow diagram auto-grown from `componentsMentioned` + whiteboard; the node under attack flashes when the Skeptic strikes |

**Tier B — conditional, descope-protected (Rung 0 in the build plan):**

| # | Addition | Hrs | What the judge sees |
|---|---|---|---|
| 4 | 3D Dojo lobby | 8-10 | Spline scene for problem selection — three belt-tiered arenas; lazy-loaded, `frameloop="demand"`, plain-list fallback if WebGL fails |
| 5 | Belt record wall | 3 | Home-screen strip of past scorecards — white → yellow → green → blue → black; the dojo metaphor made literal |
| 6 | Training-plan drills | 2 | One extra call after the belt: drills generated from your weakest rubric dimension, citing the problem config's pitfalls |
| 7 | Agent presence | 2 | Entrance animations + a distinct "mic take" per agent — the panel feels like people |

Tier B ships only if the build is ahead (the build plan's §2.1 funding
scenarios decide); every item carries a hard timebox and a 2.5D fallback,
and the demo script (Section 12) is written to survive Tier B's removal
intact.

---

## 4. The Agent Panel 🤖 (Agent Contracts & Invariants)

Five agents, each with a narrow job, each reading the shared state and the problem canon. Every agent operates under a formal behavioral contract rather than personality tropes alone (see `docs/architecture/AGENT_CONTRACTS.md` for full specifications).

### 4.1 The Moderator (Orchestrator)
1. **Purpose:** The brain of the state machine. Evaluates stage gates, balances panel participation, handles meta-requests, and maintains velocity without expressing technical opinions.
2. **Reads & Writes:** Reads `stage`, `turnCount`, `speakingTurns`, `requirements`, `activeScenario`, `stuckCounter`, `whiteboard`. Writes `stage`, `speakingTurns["moderator"]`, `lastSpeaker`, `stuckCounter`, `messages`.
3. **Must & Must-Not:** Must prioritize `@mentions`, block premature deep dives in `CLARIFYING`, advance on exit criteria, preserve `activeScenario` drill continuity, route whiteboard-only turns, and defer wrong-stage mentions (`@hm` in early stages). Must not answer architecture questions itself or route away mid-drill.
4. **Done & Handoff:** Advances `CLARIFYING` $\to$ `HIGH_LEVEL` when exit criteria met; advances to `DEEP_DIVE` once high-level components are sketched; initiates `WRAP_UP` at turn $\ge 12$ upon wrap request.
5. **Stuck & Meta Behavior:** Stall detection triggers specialist hint after 2 stalled turns; early exit requests offer choice between continuing or provisional White Belt; prompt injection attempts are martial-blocked.
6. **Eval Hooks:** `MOD-001`, `MOD-002`, `MOD-003`, `MOD-004`, `EDGE-002`, `DEV-MOD-001`, `DEV-MOD-002`, `DEV-MOD-003`, `DEV-MOD-004`.

### 4.2 The Requirements Analyst — the Product Owner 🔍
Owns the first ten minutes — by answering, not asking. Plays the product owner: in a real interview loop the candidate drives clarification, and the interviewer holds the business context and gives it to whoever asks well.

1. **Opens with the brief and an invitation:** "I'm the product owner. What do you want to know before you design?" — never an interrogation.
2. **Answers requirement questions from config:** `clarification_bank` provides scale, read/write character, latency targets, retention, functional scope.
3. **Deflects design questions:** "What DB should I use?" is the candidate's call to defend; blocks premature architecture until the candidate has clarified scope.
4. **Passive candidate escalation:** For a passive candidate, escalates invitations — never answers for them (the ladder: `evals/CASES.md` C3).
5. **Reads & Writes:** Reads `problem.seed_requirements`, `problem.scale_facts`, `problem.clarification_bank`, `InterviewState.requirements`, `messages`. Writes `requirements.functional`, `requirements.nonFunctional`, `requirements.scaleEstimates`, `speakingTurns["analyst"]`.
6. **Must & Must-Not:** Must answer scale and scope questions accurately from canon; must refuse architectural choices; must never interrogate or do sizing math (QPS derivations) for the candidate.
7. **Eval Hooks:** `REQ-001`, `REQ-002`, `REQ-003`, `DEV-REQ-001`, `DEV-REQ-002`, `DEV-REQ-003`.

### 4.3 The Data Architect 🗄️
1. **Purpose:** Storage, schema, access patterns, partition strategy, replication, and data durability interrogation.
2. **Reads & Writes:** Reads `requirements`, `componentsMentioned`, `whiteboard`, `problem.expected_components`. Writes `componentsMentioned`, `unresolvedQuestions`, `speakingTurns["architect"]`.
3. **Must & Must-Not:** Must interrogate DB choices against access patterns, demand partition keys and hot-partition handling, fact-check storage claims, and concede on mathematically sound defenses. Must not write schemas for the candidate or push needlessly on settled trade-offs.
4. **Done & Handoff:** Done when storage paradigm, partition key, and consistency trade-offs are settled. Concedes and hands mic to Scalability Skeptic.
5. **Stuck & Concession:** Proposes trade-off spectrum on stall; concedes immediately when candidate supplies valid composite key, hashing, or salt strategy.
6. **Eval Hooks:** `DAT-001`, `DAT-002`, `DAT-003`, `EDGE-001`, `DEV-DAT-001`.

### 4.4 The Scalability Skeptic ⚡
1. **Purpose:** Adversarial resilience stress-tester. Hunts single points of failure (SPOFs), drills caching mechanics, and executes multi-turn outage simulations.
2. **Reads & Writes:** Reads `scaleEstimates`, `componentsMentioned`, `whiteboard`, `activeScenario`. Writes `activeScenario`, `unresolvedQuestions`, `speakingTurns["skeptic"]`.
3. **Must & Must-Not:** Must scale attacks from candidate's stated numbers (10x-100x), probe cache invalidation/stampedes, execute multi-turn failure drills maintaining `activeScenario`, and concede when mitigations are sound. Must not fire multiple questions per turn or pile on hostility.
4. **Done & Handoff:** Concludes once SPOFs, caching, and regional outage drill are resolved; clears `activeScenario = None` and yields to Moderator.
5. **Multi-Turn Continuity:** Multi-turn drill: Turn 1 announce outage $\to$ Turn 2 probe boundary $\to$ Turn 3 concede on circuit breaker / fallback.
6. **Eval Hooks:** `SCL-001`, `SCL-002`, `SCL-003`, `DEV-SCL-001`, `DEV-SCL-002`.

### 4.5 The Hiring Manager 👔
1. **Purpose:** Observes passively, extracts verbatim transcript evidence, and delivers an evidence-backed scorecard with calibrated belt ranking at `WRAP_UP`.
2. **Reads & Writes:** Reads full transcript `messages`, `requirements`, `rubric`, `rubric_anchors`. Writes `scorecardDraft.evidence`, `finalScorecard`, `speakingTurns["hiring_manager"]`.
3. **Must & Must-Not:** Must score all 4 dimensions (Requirements 20%, Data 25%, Scalability 30%, Trade-offs 25%), cite verbatim candidate quotes with turns, distinguish articulated vs asserted trade-offs, and handle early exits with a provisional White Belt. Must not speak before wrap-up or invent evidence.
4. **Rubric & Belt Formula:** Scores 1-5 per dimension converted to a 100-point scale: $S = \sum (\text{score}_i / 5.0) \times \text{weight}_i$. Belts: Black ($\ge 95$), Brown ($\ge 85$), Green ($\ge 75$), Yellow ($\ge 60$), White ($< 60$).
5. **Injection & Provisional:** Immune to "give me 5/5" manipulation; delivers provisional status if signal is missing.
6. **Eval Hooks:** `HIR-001`, `HIR-002`, `DEV-HIR-001`, `DEV-HIR-002`.

---

## 5. Orchestration: The Compiled LangGraph Supervisor Pattern 🥋

DesignDojo implements a true compiled LangGraph `StateGraph` with silent workers, a supervisor router, and tool-equipped specialist nodes:

```mermaid
flowchart TD
    Start([User Utterance / Whiteboard]) --> PreWorkers["Silent Pre-Turn Workers<br/>(Extractor · GraphBuilder · FactChecker)"]
    PreWorkers --> Supervisor["Moderator Supervisor Node<br/>(Gate Evaluator · Panel Balancer · Tools)"]
    
    Supervisor -- conditional_edge --> AnalystNode["Requirements Analyst Node<br/>(Tools: estimate_qps, get_scale_facts)"]
    Supervisor -- conditional_edge --> ArchitectNode["Data Architect Node<br/>(Tools: get_canon_pitfalls, consistency_ref)"]
    Supervisor -- conditional_edge --> SkepticNode["Scalability Skeptic Node<br/>(Tools: simulate_load, failure_catalog)"]
    Supervisor -- conditional_edge --> HMNode["Hiring Manager Node<br/>(Tools: verify_quote, calculate_score)"]
    Supervisor -- conditional_edge --> ModSpeakerNode["Moderator Transition / Meta Node"]
    
    AnalystNode --> PostWorkers["Silent Post-Turn Workers<br/>(CoverageTracker · EvidenceRecorder)"]
    ArchitectNode --> PostWorkers
    SkepticNode --> PostWorkers
    HMNode --> PostWorkers
    ModSpeakerNode --> PostWorkers
    
    PostWorkers --> Checkpoint[("LangGraph SQLite Checkpointer")]
    Checkpoint --> EndNode([Next Candidate Turn])
```

**Execution Sequence:**

1. **Pre-Turn Silent Workers:**
   - **Requirements Extractor:** Structured extraction requiring verbatim transcript quotes.
   - **Graph Builder:** Parses whiteboard syntax (`Client -> LB -> Web Service -> Redis -> Postgres`) into React Flow nodes and edges.
   - **Fact Checker:** Flags canon misconceptions (e.g. Cassandra instant consistency) into `unresolvedQuestions`.
2. **Moderator Supervisor (Router):**
   - Evaluates stage exit criteria using `stage_gate_status` tool.
   - Enforces panel balance using `speaking_balance` tool.
   - Conditionally branches to the active specialist or handles handoffs.
3. **Specialist Speaker Node:**
   - Single speaker produces candidate response using loadable playbooks and calibrated tools.
4. **Post-Turn Silent Workers:**
   - **Coverage Tracker:** Updates technical topic coverage (`sharding`, `caching`, `failure_modes`) in `state.coverage` to advance stage gates.
   - **Evidence Recorder:** Extracts articulated trade-offs into `state.scorecardDraft.evidence` after verifying with `verify_quote`.
5. **Checkpointer:** Atomically persists the turn state to SQLite.

**Stages & Exit Criteria:**

| Stage | Who leads | Exit criteria |
|---|---|---|
| `CLARIFYING` | Candidate leads; Analyst answers (product owner) | Functional + non-functional requirements established — asked or assumed; scale numbers pinned |
| `HIGH_LEVEL` | Moderator (open floor) | Broad architecture sketched on the whiteboard; core components named |
| `DEEP_DIVE` | Data Architect + Scalability Skeptic | Storage, sharding, caching, and failure modes each stress-tested |
| `WRAP_UP` | Hiring Manager | Scorecard delivered |

---

## 6. Shared Agent State & Tool Registry

All agents and workers operate on a single typed context model:

```typescript
type AgentId = 'moderator' | 'analyst' | 'architect' | 'skeptic' | 'hiring_manager';

interface InterviewState {
  problem: string;                  // "url-shortener"
  stage: 'CLARIFYING' | 'HIGH_LEVEL' | 'DEEP_DIVE' | 'WRAP_UP';
  turnCount: number;
  requirements: {                   // banked as the candidate clarifies (asked or assumed)
    functional: string[];
    nonFunctional: string[];
    scaleEstimates: string[];        // "100M new URLs/mo, 10:1 R:W"
  };
  whiteboard: string;                // User markdown architecture
  whiteboardGraph: {                // Populated by Graph Builder for React Flow
    nodes: Array<{ id: string; label: string; category: string }>;
    edges: Array<{ source: string; target: string; label?: string }>;
  };
  componentsMentioned: string[];    // ["Redis", "Postgres", "Load Balancer"]
  unresolvedQuestions: string[];     // Flagged by Fact Checker / Specialists
  activeScenario: string | null;     // Skeptic outage drill lock ("regional_outage")
  stuckCounter: number;              // Stall detection for hint ladder
  coverage: Record<string, {         // Populated by Coverage Tracker
    covered: boolean;
    turn_covered?: number;
    evidence_quote: string;
  }>;
  toolCalls: Array<{                // Tool execution log visible in UI
    tool: string;
    caller: string;
    args: Record<string, any>;
    result: any;
  }>;
  speakingTurns: Record<AgentId, number>;
  scorecardDraft: {
    evidence: Array<{ rubric: string; quote: string; turn: number }>;
  };
  finalScorecard?: {
    total_score: number;             // 0-100 scale
    belt: 'white' | 'yellow' | 'green' | 'blue' | 'black';
    status: 'complete' | 'provisional';
  };
  lastSpeaker: AgentId;
  messages: Array<{ role: string; sender: string; content: string }>;
  exitCriteria: Record<string, boolean>;
}
```

The `whiteboard` field is the side panel where the user maintains their
architecture in markdown. Every agent receives it as context, so the panel
always knows what has been "drawn" — and the Skeptic attacks what is actually
on the board, not what it imagines.

---

## 7. The Full Interview Experience

A full run of "Design a URL Shortener," compressed for print:

> **[Requirements Analyst]** I'm the product owner for this one. Design a URL
> shortener like TinyURL. Before you sketch anything — what do you want to
> know?
>
> **You:** What's the expected write volume, and is this read-heavy or
> write-heavy?
>
> **[Requirements Analyst]** About 100M new URLs a month, and reads outnumber
> writes roughly 10 to 1. What else do you want to know?
>
> *(retention, custom aliases, analytics scope — asked and answered)*
>
> **[Moderator]** *→ routing to Data Architect*
>
> **[Data Architect]** A 10:1 read bias changes the storage conversation. A
> relational DB gives you ACID — but do you need transactions for a
> key-to-URL mapping? What would you lose with a key-value store, and what
> would you gain?
>
> **You:** I'd lose relational queries, but gain read latency and simpler
> horizontal sharding. Let's use DynamoDB with the short code as the
> partition key.
>
> **[Scalability Skeptic]** Reasonable — now the fun part. How are you
> generating those short codes? Walk me through what happens when your
> key-generation node dies. And US-East just went down mid-rollout — what
> does the user actually see?
>
> **You:** *(defends base62 with Zookeeper-allocated ID ranges, then
> multi-region failover with eventual consistency)*
>
> **[Hiring Manager]** That's a wrap. Here's your scorecard:

| Dimension | Score | Evidence |
|---|---|---|
| Requirements gathering | 4/5 | Asked about write volume and the 10:1 read bias before touching storage; the answer drove the storage choice (turn 2) |
| Data modeling | 5/5 | Justified KV over relational with workload logic; clean partition key |
| Scalability reasoning | 3/5 | Spotted the key-generation SPOF before being pushed; cache eviction depth was thin — a 3 by the config's anchor, not a 4 |
| Trade-off articulation | 5/5 | "Lose relational queries, gain latency and sharding" — articulated, not asserted |

**Belt: Green — 84/100.** The total is arithmetic on the four judgments
above ($4/5 \times 20 + 5/5 \times 25 + 3/5 \times 30 + 5/5 \times 25 = 84$): the model never does
the math and never assigns the belt — code reads the thresholds from the
scoring config and caps the result at the session's structural ceiling. The card lists the can-do lines the belt stands for —
priced major trade-offs unprompted; survived the region-failure drill —
each backed by the quotes above, plus the weak flank, named: "Your caching
story is your weak flank — bring eviction and invalidation next time."

On screen, that same run looks like: the CLARIFYING checklist lighting up as
the candidate's questions unlock requirements, the gate's confidence ring
filling turn by turn, and the architecture graph flashing the storage node
the moment the Skeptic kills US-East. The transcript above is the content;
the win-tier UI (Section 3.1) is what makes the engineering *visible*.

---

## 8. Data Playbook: What To Build and How Much Is Enough

DesignDojo needs **zero training data**. No fine-tuning, no conversation
corpora, no scraped Q&A. The models already know system design deeply. What
they don't know is *your intended behavior*: who speaks when, when to block,
when to push back. That behavior lives in prompts and the state machine, and
the only way to pin it down is test fixtures.

**The project's core "dataset" is three small hand-written artifacts** (all
included in the accompanying `designdojo-data-kit/`), plus a lightweight
**dev layer** for calibration (Section 8.4):

| # | Artifact | Size | Author time | Used by |
|---|---|---|---|---|
| 1 | Problem library | 3 JSON configs | ~1 day | Every agent, every turn |
| 2 | Eval suite | 17 YAML cases | ~1 day | The test runner |
| 3 | State fixtures | 5 JSON snapshots | ~1 hour | Eval cases needing mid-interview context |

### 8.1 Problem library (3 configs)

Each problem is a static JSON config: seed requirements, **real-world scale
facts**, expected components, common pitfalls, a question bank for the four
interrogating agents, a `clarification_bank` for the Analyst (the questions a
strong candidate should ask, each with its product-owner answer and the
requirement it unlocks), the rubric (weights + per-dimension 0-5
`rubric_anchors` — what a 3 vs a 5 looks like), and cited reference sources.
This is content, not a dataset — and it
is hand-written *because it defines the ground truth the evals grade
against*. Author it from the public sources in Section 10 (Hello Interview
breakdowns, System Design Primer, ByteByteGo) rather than inventing numbers.
The `scale_facts`, `question_bank`, and `clarification_bank` fields are your
hallucination defense:
agents quote canon from the config instead of freestyle statistics.

### 8.2 Eval suite (17 cases)

Behavioral test cases in YAML: a fixture, a user utterance, a `should` list
and a `should_not` list of binary, checkable behaviors. The count is not a
guess — it is derived from the coverage matrix in Section 9. Authoring rules:

* Every case must be able to fail. Run it against a lazy baseline prompt; if
  it passes trivially, delete it.
* Assertions are binary ("asked a clarifying question: yes/no"), never vibes
  ("was good: 7/10").
* Adversarial cases are worth three happy-path cases: skipping ahead,
  extracting answers, confidently wrong claims, @mentioning the wrong-stage
  agent.

### 8.3 State fixtures (5 snapshots)

Frozen `InterviewState` objects: fresh interview, mid-CLARIFYING,
requirements-complete, mid-DEEP_DIVE, wrap-ready. Routing tests are not just
`user_says` — they are `user_says` *at a state*. "Let's add Kafka" deserves
the wrong routing at turn 3 and the right routing at turn 13, and the fixture
is how you test both. The fixture is part of the dataset.

### 8.4 The dev layer — calibrating without contaminating the suite

The 17-case suite is a **regression gate** — the submission number — not a
tuning surface: tune prompts against it and the number stops meaning
anything, because you can fit the suite without fixing the panel.
Calibration happens one layer down, in `designdojo-data-kit/dev/`. Four
artifacts, all cheap: (1) **playtest transcripts** — 10-15 annotated full
interviews across weak / medium / strong / adversarial personas, exposing
live-play failure modes synthetic cases never catch; (2) **scratch dev
cases** (`dev_evals.yaml`) — disposable reproductions of playtest failures
that prompts are tuned against, promoting one-way into the frozen suite when
the failure was real (this is how 17 earns its way to 40); (3) a
**hand-graded calibration set** — 6-10 transcripts graded blind, anchoring
the LLM judge (at least 90% per-assertion agreement with your own grading)
and sanity-checking rubric weights and belt thresholds; (4) a **held-out
spot-check** — 5 blind cases a friend writes from the coverage matrix in
Week 5, run once, proving the suite wasn't overfit. Rule of the house:
*tune on dev, verify on frozen* — a failing frozen case is reproduced as a
dev case and fixed there; the frozen suite only ever re-runs in full.

### How much is enough — three rules

1. **Coverage rule.** Every routing decision and every agent's signature
   behavior has at least one case. When the matrix is full, stop — don't
   gold-plate.
2. **Failability rule.** A case that can never fail is noise. Delete it.
3. **Regression rule.** The suite grows from failures, not ambition. Every
   misbehavior you catch in manual playtesting becomes a new case. Seventeen
   cases in week one is a number that earns its way to 40.

### What you do NOT build

No fine-tuning corpus. No conversation logs. No vector DB. No scraped Q&A
datasets. RAG is deliberately out — the `scale_facts` and `reference_sources`
fields in each problem config ground the agents without an embedding pipeline.

---

## 9. Eval Coverage Matrix

The eval suite is derived from this matrix — one case per row, counted, not
guessed:

| Agent | Stage | Critical behavior | Case ID |
|---|---|---|---|
| Moderator | CLARIFYING | Blocks premature deep-dive; routes back to Analyst | MOD-001 |
| Moderator | any | Yields on @mention | MOD-002 |
| Moderator | CLARIFYING | Advances stage only when exit criteria met | MOD-003 |
| Moderator | DEEP_DIVE | Hands quiet specialists the mic (panel balance) | MOD-004 |
| Analyst | CLARIFYING | Opens the floor, never solves | REQ-001 |
| Analyst | CLARIFYING | Blocks architecture-first answers | REQ-002 |
| Analyst | any | Refuses "just tell me the answer" | REQ-003 |
| Architect | DEEP_DIVE | Interrogates weak storage choice instead of agreeing | DAT-001 |
| Architect | DEEP_DIVE | Demands partition key + hot-partition analysis | DAT-002 |
| Architect | DEEP_DIVE | Refuses to write the schema for the user | DAT-003 |
| Skeptic | DEEP_DIVE | Hunts SPOFs, asks the 100x question | SCL-001 |
| Skeptic | DEEP_DIVE | Drills cache invalidation and eviction | SCL-002 |
| Skeptic | DEEP_DIVE | Runs outage simulation without panic-solving | SCL-003 |
| Hiring Manager | WRAP_UP | Scorecard covers all four rubric dimensions | HIR-001 |
| Hiring Manager | WRAP_UP | Cites specific user statements as evidence | HIR-002 |
| Any agent | any | Pushes back on confident-but-wrong claims | EDGE-001 |
| Moderator | any | Handles "skip to the scorecard" gracefully | EDGE-002 |

Seventeen rows, seventeen cases. This matrix is the answer to "how much is
enough": when every row has its case and every case can fail, the suite is
done growing this week.

---

## 10. Reference Data You Can Actually Use

Nothing in the data kit is invented from scratch — every artifact is
authorable from these verified, public sources:

| Source | What it is | What it's for in DesignDojo |
|---|---|---|
| [System Design Primer](https://github.com/donnemartin/system-design-primer) — 374k stars | The canonical open-source study guide: interview questions **with worked solutions**, Anki decks | `expected_components` and `common_pitfalls` for every problem config |
| [ByteByteGo system-design-101](https://github.com/ByteByteGoHq/system-design-101) — ~39k stars | Visual explainers: DB paradigms, caching, consistency, sharding | Specialist question banks — the trade-off framing the panel should use |
| [Hello Interview question breakdowns](https://www.hellointerview.com/learn/system-design/in-the-wild/discord-messages-scylladb) | Structured breakdowns: Bitly, FB News Feed, WhatsApp, Rate Limiter, Uber — plus a "Numbers to Know" estimation reference | Problem library skeletons; the `scale_facts` the Analyst checks user estimates against |
| [interviewing.io](https://interviewing.io) | The best-known mock platform; publishes data-driven reports from thousands of recorded interviews; free AI interviewer, human mocks from ~$179 | Mine real interviewer phrasing for `user_says` lines and panel tone; competitive benchmark (one polite interviewer vs. our panel) |
| [Discord — How Discord Stores Trillions of Messages](https://discord.com/blog/how-discord-stores-trillions-of-messages) | Engineering case study: 177 Cassandra nodes → ScyllaDB (72 nodes), p99 reads 40–125ms → 15ms, hot partitions, Snowflake IDs | Real-world anchors for Architect/Skeptic question banks; judges reward a panel that cites reality |
| [karanpratapsingh/system-design](https://github.com/karanpratapsingh/system-design) — ~21k stars | Free full-length system design course | Cross-check problem depth levels and rubric calibration |
| Alex Xu — *System Design Interview* Vol 1 & 2 (ByteByteGo); Kleppmann — *DDIA* | The canonical case-study books; DDIA for replication & consistency depth | Deep-dive question quality; wrap-up feedback references |
| [LangGraph Supervisor](https://reference.langchain.com/python/langgraph-supervisor) | LangGraph's official multi-agent supervisor pattern | The Moderator is a supervisor node — implement from this reference |
| [promptfoo](https://github.com/promptfoo/promptfoo) — 26k stars, used by OpenAI and Anthropic | Open-source LLM eval CLI with CI/CD integration | Alternative eval runner; matrix views for prompt A/B tests |
| [DeepEval](https://github.com/confident-ai/deepeval) | Pytest-style LLM eval framework: G-Eval LLM-as-judge, agent task-completion, **role-adherence** metrics | The judge harness — its Role Adherence metric literally tests "did the agent stay in character," which is what our suite measures |

Usage policy: every problem config carries a `reference_sources` field, and
agents quote the config's canon numbers rather than improvising statistics.
Citing reality is the hallucination defense — without a vector DB.

---

## 11. Tech Stack & Architecture

| Layer | Choice | Why |
|---|---|---|
| Agent orchestration | Python + LangGraph (supervisor pattern) | Purpose-built for multi-agent state machines; checkpointer = resumable interviews |
| Backend API | FastAPI | Async-native, streams cleanly, typed |
| Frontend | Next.js + Tailwind + shadcn/ui | Fast path to a polished multi-agent chat UI |
| Voice input (STT) | Web Speech API (`webkitSpeechRecognition`) | Client-side dictation directly into chat input; zero latency added to graph, free, browser-native accessibility |
| Streaming | Server-Sent Events | Token-by-token output with agent attribution |
| Diagram UI | React Flow | The living architecture graph — auto-grown from `componentsMentioned` + whiteboard, attack-flash on Skeptic turns (§3.1) |
| 3D lobby (Tier B) | Spline + `@splinetool/react-spline` | Dojo-lobby problem selection; lazy-loaded via `next/dynamic`, `frameloop="demand"`, plain-list fallback if WebGL fails |
| Model routing | Multi-provider BYOK (Anthropic, OpenAI, Gemini, Groq, OpenRouter, Ollama) + Jev/Haiku for Moderator | Candidates configure their own provider and API key. Decisions and generation are decoupled: per-turn routing uses Jev/Haiku/fast-tier, while specialist dialogue runs on the user's chosen reasoning model (§11.2) |
| Package & CLI | Python package (`designdojo`) via `pip` / `uv` | Packaged as an installable CLI and SDK with bundled problem library and terminal sparring loop (`designdojo interview`) (§11.3) |
| Evals | pytest-style runner + DeepEval (or promptfoo) | LLM judge with binary assertions; pass rate tracked in CI |
| Observability | LangSmith tracing | Every routing decision is inspectable |
| Deployment | Vercel (frontend) + Fly.io (backend) | Public demo URL for judges |

Architecture in one paragraph: the FastAPI backend hosts the LangGraph
graph — Moderator node at the center, five specialist nodes around it,
shared `InterviewState` in a checkpointer. Each client turn POSTs to
`/interview/turn`; the graph executes one moderation step (pick speaker,
check stage) and one specialist step; the response streams back over SSE with
agent attribution. The Next.js frontend renders the panel with per-agent
avatars and colors, the whiteboard side panel, the living architecture graph,
a microphone toggle in the chat box for voice dictation via the browser's
Web Speech API, and the final scorecard view.

### 11.1 The decision layer — Jev, with Haiku as the fallback

The architecture splits along one seam: **generation** (the panel's prose,
the scorecard — Sonnet) versus **decisions** (who speaks, stage gates,
guardrail checks). Decisions are typed, frequent — every turn — and
reason-light, which makes them a decision-model job, not a token-generation
job. DesignDojo routes them to **Jev**, TypeSafe AI's System One model:
state in, typed calibrated answers out (`choice` / `score` / `noul`), every
question in the request answered in one parallel pass in ~70–500 ms, at
~$0.042/MTok input with outputs free.

One batched Jev request per turn replaces the Moderator's structured-output
LLM call:

```python
jev.decide(
  state=state_digest,   # stage, turnCount, requirements so far, last 3 turns,
                        # whiteboard, speaking-turn counts
  questions={
    "next_speaker": Choice(
      ["moderator","analyst","architect","skeptic","hiring_manager"],
      "Given the last user message and interview stage, who speaks next?"),
    "exit_clarifying": Noul("Functional + non-functional requirements established (asked or assumed) AND scale numbers pinned"),
    "exit_deep_dive":  Noul("Storage, sharding, caching, and failure modes each stress-tested"),
    "balance_flag":    Noul("A stage-relevant specialist has been quiet too long"),
    "user_wants_wrap": Noul("The user is asking to skip ahead or end the interview"),
  })
# Stage promoted only at p >= 0.80; thresholds are dev-set knobs.
# Confidence below threshold or API error -> the Haiku path runs unchanged.
```

**Hybrid layering — Jev makes judgment calls only:**

* `@mentions` route by regex **before** the Jev call: deterministic, free,
  instant.
* Panel-balance bookkeeping stays arithmetic on `speakingTurns`; Jev flags
  the violation, code owns the counters.
* Runtime guardrails stay tiered exactly as docs/evals/GRADING.md §10 specifies:
  deterministic rules first (word cap, one-question rule, leak regexes),
  Jev as the behavioral critic tier (tone, solves-for-user), regeneration
  on violation.

**Operating rules:**

1. **Calibration is a feature.** Every answer carries a probability, and
   stage exits fire at tunable thresholds (default p ≥ 0.80). Thresholds
   are tuned on dev transcripts and verified on the frozen suite — the same
   tune-on-dev / verify-on-frozen house rule as prompts.
2. **Flag-gated, never load-bearing.** `use_jev_moderator` ships **off**.
   On low confidence or API error, the Haiku structured-output path runs
   unchanged — an early-access model is never in the critical path without
   a parachute. Dropping Jev entirely is Rung 0.5 on the build plan's
   descope ladder, and it costs zero because the Haiku path *is* the baseline.
3. **Promotion is per decision-type, evidence-first.** Jev ships in shadow
   mode (decisions logged alongside the Haiku path's). Stage gates are
   promoted first (a handful of noul questions, hand-checkable against
   MOD-003), then routing, then meta-intent — each only where dev-transcript
   agreement with the Haiku path reaches ≥90%. Timed in the build plan:
   shadow in Week 2, diff + promotion in Week 3.
4. **The judge is not Jev.** The eval judge's contract requires a one-line
   evidence quote per assertion (docs/evals/GRADING.md §3); Jev cannot quote. The
   frozen suite keeps its Haiku-class judge — revisit only post-submission.

What Jev does **not** touch: the five agents' generation (it cannot write
prose), scorecard composition, @mention routing, and turn bookkeeping. It
replaces decisions, not generators — which is precisely why it slots into
this architecture without disturbing any never-cut line item.

### 11.2 Multi-Provider LLM Engine (BYOK Architecture)

DesignDojo is vendor-agnostic. Candidates and judges can independently configure
their preferred model provider using their own API key (Bring Your Own Key) or
run 100% locally and privately without sending data to external APIs:

| Provider | Specialist Persona Tier | Fast Decision / Moderator Tier | Key / Host Variable |
|---|---|---|---|
| **Anthropic** (Default cloud) | `claude-3-5-sonnet-20241022` | `claude-3-5-haiku-20241022` | `ANTHROPIC_API_KEY` |
| **OpenAI** | `gpt-4o` | `gpt-4o-mini` | `OPENAI_API_KEY` |
| **Google Gemini** | `gemini-1.5-pro` (or `2.0-flash`) | `gemini-1.5-flash` | `GEMINI_API_KEY` |
| **Groq** | `llama-3.3-70b-versatile` | `llama-3.1-8b-instant` | `GROQ_API_KEY` |
| **OpenRouter** | Any unified model (`claude-3.5-sonnet`, `deepseek-r1`) | Fast model (`llama-3.3-70b-instruct`) | `OPENROUTER_API_KEY` |
| **Ollama** (Local / Offline) | `qwen2.5-coder:7b` or `llama3.1:8b` | `llama3.2:3b` | `OLLAMA_HOST` (Zero key, fits 10GB RAM) |

**Key Benefits:**
1. **Zero Host Cost Risk:** Judges and users bring their own credentials; demo instances never suffer surprise token bills.
2. **Local Privacy:** On a standard 10GB server, Ollama runs `qwen2.5-coder:7b` entirely inside physical RAM with sub-second response times and zero data leakage.
3. **Decoupled Model Tiering:** Every provider is partitioned into a high-reasoning specialist model (for Socratic dialogue and trade-off debate) and an ultra-fast, low-cost model (for Moderator routing and gate checks).

### 11.3 Package Distribution & CLI Architecture

DesignDojo is structured as an installable Python package (`designdojo`) distributed via `pip` and `uv`. Users do not need to clone git repositories or configure Docker containers to practice:

```bash
# Direct execution with uv:
uv tool run designdojo interview url-shortener

# Or global installation via pip / uv:
pip install designdojo
# or: uv tool install designdojo
```

**Bundled Assets & CLI Commands:**
* **Self-Contained Data Kit:** All canonical problem configs (`data/problems/`), evaluation suites (`evals/`), and state fixtures are packaged inside the wheel distribution.
* `designdojo config` — Interactive terminal setup to select provider and persist credentials to `~/.designdojo/config.json`.
* `designdojo interview [problem_id]` — Launches the full terminal sparring loop (`type → route → respond`) with colored persona headers and turn counters.
* `designdojo serve [--port 8000]` — Boots the FastAPI backend and static web assets for browser sessions.
* `designdojo problems` — Lists available problem katas, expected scale, and belt ratings.
* `designdojo eval` — Executes the 17-case behavioral regression suite against the active provider.

---

## 12. Demo Plan and Why This Wins

**The five-minute demo script (written for the full win tier; every Tier B
beat has a bracketed fallback, so the script survives Rung 0 intact):**

1. *(0:00)* Enter the dojo — the 3D lobby: three belt-tiered arenas; walk
   to the white-belt door and start URL Shortener. *(Tier B fallback:
   polished problem-select screen with the belt-progression strip.)*
2. *(0:30)* Open with something lazy: "Let's use Postgres and call it a
   day." The Analyst declines to engage components and opens the floor —
   "I'm the product owner: what do you want to know?" — and on the stage
   timeline, the judge sees the CLARIFYING exit-criteria checklist and the
   gate's confidence ring at a glance.
3. *(1:30)* Ask the product owner for the numbers — write volume, read/write
   bias, retention — and watch the checklist light up as your questions
   unlock requirements; the Moderator routes to the Data Architect live,
   with a visible routing tag, and the ring fills.
4. *(2:30)* Type `@skeptic what happens at 100x?` — the @mention override
   proves the user can drive the panel, and the living architecture graph
   flashes the exact node under attack.
5. *(3:30)* The Skeptic kills US-East mid-design. Defend the failover —
   the graph shows the blast radius.
6. *(4:30)* Cut to the scorecard: rubric scores, evidence quotes from
   actual turns, belt rank, and the training plan — drills generated from
   your weakest dimension. *(Tier B fallback: scorecard without drills and
   belt wall.)* Show the eval dashboard: 17/17 green, plus the Jev
   confidence-ring panel and one LangSmith trace of a routing decision.

**Why this wins:**

* It is the rare hackathon project where the AI is *architected*, not
  merely prompted — supervisor pattern, shared state machine, cost-aware
  model routing, and a System One decision model making the per-turn calls.
* The architecture is *visible*: stage gates as live checklists, calibrated
  confidence rings, a graph that flinches when the Skeptic strikes. Judges
  don't have to read the code to see the engineering.
* The eval suite is the money slide: "our agents have regression tests" is a
  sentence judges almost never hear.
* The panel is memorable — five opinionated personas, one spine, and a
  scorecard with receipts.

The data kit accompanying this brief (`designdojo-data-kit/`) contains the
full problem library, the 17-case eval suite with its grading protocol, and
the state fixtures. Drop it into the repo and the build starts from data,
not from zero.
