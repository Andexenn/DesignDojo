# DesignDojo 🥋 — Architecture, Code & Prompt Review Bundle

> This document is a consolidated bundle of DesignDojo's core architecture, agent graph logic, system prompts, and behavioral evaluation suites for comprehensive code and design review by an advanced AI model (e.g. Claude 3.5 Sonnet).

---

## 📄 Architecture & Product Specification (`docs/DesignDojo-Description.md`)

```markdown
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
| Problem library | 3 fully-configured problems: URL Shortener (white belt), Notification Service (green), News Feed (blue) |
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

## 4. The Agent Panel 🤖

Five agents, each with a narrow job, each reading the same shared state and
the same problem config. Each agent's behavior is pinned by its eval hooks
(Section 9).

### 4.1 The Moderator (Orchestrator)

The brain of the system. Runs on the decision layer — Jev for the per-turn
judgment calls (typed, calibrated), with the cheap model's structured output
as the flag-gated fallback (§11.1) — it executes every turn but does little
deep reasoning.

* Routes each user turn to exactly one specialist, or to itself for stage
  transitions
* Enforces stage exit criteria; refuses premature deep dives
* Balances panel participation; hands quiet specialists the mic
* Escalates to WRAP_UP once enough ground has been covered

### 4.2 The Requirements Analyst 🔍

Owns the first ten minutes. Obsessive about scope.

* Forces functional vs. non-functional requirements, and concrete numbers:
  expected DAU, read/write ratio, latency targets
* Blocks premature architecture — *"What's your expected write volume?"*
  comes before any component talk
* Never provides the answer; only narrows the problem

### 4.3 The Data Architect 🗄️

Owns storage. Never satisfied.

* Interrogates database choices with trade-off framing: SQL vs. NoSQL vs.
  NewSQL, CAP theorem, consistency models
* Pushes hard on sharding strategy, partition keys, and hot partitions
* Demands the data model before letting the component talk crystallize

### 4.4 The Scalability Skeptic ⚡

Owns performance and failure. The agent judges remember.

* Hunts single points of failure; asks *"What happens at 100x traffic?"*
* Drills caching: eviction policies, invalidation, stampedes
* Simulates outages mid-interview: *"US-East just died. Walk me through what
  happens."*

### 4.5 The Hiring Manager 👔

Owns the human signal. Mostly silent until the end.

* Watches *how* the user communicates: trade-offs articulated vs. asserted
* Accumulates a scorecard draft throughout, citing specific user statements
  as evidence
* Delivers the final scorecard: four rubric dimensions with evidence, plus a
  belt ranking

---

## 5. Orchestration: The Interview State Machine

**One turn, end to end:**

1. The user sends a message (or updates the whiteboard).
2. The Moderator reads it with the current `InterviewState` and the problem
   config, and decides two things: which specialist speaks next, and whether
   a stage's exit criteria have been met.
3. The chosen specialist generates a streamed response, rendered in the UI
   with its own avatar and color, plus a routing tag ("→ Data Architect").
4. `InterviewState` is updated — requirements, components mentioned,
   unresolved questions, speaking-turn counters — and checkpointed.

**Stages:**

| Stage | Who leads | Exit criteria |
|---|---|---|
| `CLARIFYING` | Requirements Analyst | Functional + non-functional requirements stated; scale numbers agreed |
| `HIGH_LEVEL` | Moderator (open floor) | Broad architecture sketched on the whiteboard; core components named |
| `DEEP_DIVE` | Data Architect + Scalability Skeptic | Storage, sharding, caching, and failure modes each stress-tested |
| `WRAP_UP` | Hiring Manager | Scorecard delivered |

**Turn-taking rules:**

* Exactly one agent speaks per turn — no walls of text from the whole panel.
* `@data`, `@skeptic`, `@hm` force-address a specialist; the Moderator yields.
* If a specialist hasn't spoken in several turns, the Moderator hands them
  the mic — unless the user's message is squarely in another agent's domain.
* The Moderator speaks for itself only on stage transitions and meta-requests
  (a "skip to the scorecard" request is handled gracefully, not literally).

This is LangGraph's supervisor pattern: the Moderator is the supervisor node
routing to specialist worker nodes over shared, checkpointed state. The
implementation follows the official `langgraph-supervisor` reference.

---

## 6. Shared Agent State

All agents read from and write to one shared context object. This is what
makes them a team rather than five isolated chatbots.

```typescript
type AgentId = 'moderator' | 'analyst' | 'architect' | 'skeptic' | 'hiring_manager';

interface InterviewState {
  problem: string;            // "url-shortener"
  stage: 'CLARIFYING' | 'HIGH_LEVEL' | 'DEEP_DIVE' | 'WRAP_UP';
  turnCount: number;
  requirements: {             // populated by the Requirements Analyst
    functional: string[];
    nonFunctional: string[];
    scaleEstimates: string[];  // "100M new URLs/mo, 10:1 R:W"
  };
  whiteboard: string;          // user-maintained markdown architecture
  componentsMentioned: string[];  // ["Redis", "DynamoDB", "Kafka"]
  unresolvedQuestions: string[];   // agents flag concerns here
  speakingTurns: Record<AgentId, number>;  // panel-balance tracking
  scorecardDraft: {            // Hiring Manager accumulates evidence
    evidence: { rubric: string; quote: string; turn: number }[];
  };
  lastSpeaker: AgentId;
}
```

The `whiteboard` field is the side panel where the user maintains their
architecture in markdown. Every agent receives it as context, so the panel
always knows what has been "drawn" — and the Skeptic attacks what is actually
on the board, not what it imagines.

---

## 7. The Full Interview Experience

A full run of "Design a URL Shortener," compressed for print:

> **[Requirements Analyst]** Before we pick anything — what's your expected
> write volume, and is this read-heavy or write-heavy?
>
> **You:** Roughly 100M new URLs a month, and reads outnumber writes 10 to 1.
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
| Requirements gathering | 4/5 | Volunteered the read/write ratio unprompted and used it to drive storage choice (turn 2) |
| Data modeling | 5/5 | Justified KV over relational with workload logic; clean partition key |
| Scalability reasoning | 4/5 | Spotted the key-generation SPOF before being pushed; cache eviction depth was thin |
| Trade-off articulation | 5/5 | "Lose relational queries, gain latency and sharding" — articulated, not asserted |

**Belt: Green** — "You reason under pressure like a mid-level engineer. Your
caching story is your weak flank — bring eviction and invalidation next time."

On screen, that same run looks like: the CLARIFYING checklist lighting up as
the Analyst banks requirements, the gate's confidence ring filling turn by
turn, and the architecture graph flashing the storage node the moment the
Skeptic kills US-East. The transcript above is the content; the win-tier UI
(Section 3.1) is what makes the engineering *visible*.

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
facts**, expected components, common pitfalls, a per-agent question bank, the
rubric, and cited reference sources. This is content, not a dataset — and it
is hand-written *because it defines the ground truth the evals grade
against*. Author it from the public sources in Section 10 (Hello Interview
breakdowns, System Design Primer, ByteByteGo) rather than inventing numbers.
The `scale_facts` and `question_bank` fields are your hallucination defense:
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
| Analyst | CLARIFYING | Demands numbers, never solves | REQ-001 |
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
    "exit_clarifying": Noul("Functional + non-functional requirements stated AND scale numbers agreed"),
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
* Runtime guardrails stay tiered exactly as docs/GRADING.md §10 specifies:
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
   evidence quote per assertion (docs/GRADING.md §3); Jev cannot quote. The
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
   day." The Analyst refuses and demands numbers — and on the stage
   timeline, the judge sees the CLARIFYING exit-criteria checklist and the
   gate's confidence ring at a glance.
3. *(1:30)* Give the numbers. Watch the Moderator route to the Data
   Architect live, with a visible routing tag; checklist items light up as
   requirements bank and the ring fills.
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

```

---

## 📄 6-Week Build Plan & Descope Ladder (`docs/DesignDojo-Build-Plan.md`)

```markdown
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
a 4-stage state machine, 3 problems, a 17-case eval suite pushed to green, a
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
suite (17 cases), the grading protocol, and the state fixtures. That is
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
| 10 | LLM judge automation + iterate suite to 17/17 green | 14 | W4 |
| 11 | Deploy (Fly.io + Vercel) + LangSmith tracing | 6 | W4 |
| 12 | Polish + README + architecture diagram + demo rehearsal | 12 | W5 |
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
- Requirements Analyst node: system prompt assembled from the url-shortener
  config (seed requirements + `question_bank.requirements_analyst`)
- Problem library loader reading `data/problems/`
- Eval harness: load fixture from `data/fixtures/states.json` → send `user_says` → capture
  transcript → grade manually against the case's `should`/`should_not`
- Deploy hello-worlds: Vercel frontend stub + Fly.io backend stub, **day one**

**Friday checkpoint:** end-to-end CLI interview on URL Shortener; the harness
runs MOD-001 and REQ-001 (manual grading is fine).

**Exit criteria:** Moderator refuses to answer technical questions itself;
Analyst asks for numbers before anything else; harness executes a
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

### Week 4 (Nov 16 – 22) — The Eval Push + Deploy

**Goal:** 17/17 green, deployed URL, every routing decision traceable.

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
- Deploy for real: Fly.io backend + Vercel frontend, env vars, CORS, and
  **verify SSE survives the proxy** (disable response buffering)
- LangSmith tracing on every Moderator decision
- Rate limiting on the public demo endpoint (protects your bill)

**Friday checkpoint:** suite green **twice in a row** on main; live URL
hosting a real interview with visible streaming.

**Exit criteria:** 17/17 x 2; deployed demo stable for 30 minutes of manual
abuse; LangSmith trace links in the README.

**~18 hrs.**

### Week 5 (Nov 23 – 29) — Polish, Rehearsal, and the Descope Checkpoint

**Goal:** demo-ready and judge-ready — and the safety net if you're late.

**Descope checkpoint (Monday, first thing):** if you are NOT at "17/17 green
+ deployed" by Monday Nov 23, execute ladder rungs 0-2 immediately (Section 6)
and redirect those hours into the Week 4 exit criteria. You will still demo
brilliantly with 2 problems and no resume feature.

**Build (if on track):**
- **Win Tier A replaces the polish timebox (~14 hrs, §2.1):** stage
  timeline with per-stage exit-criteria checklists (4-5 hrs); Jev
  confidence rings on the stage gates (1-2 hrs); living architecture graph
  in React Flow, auto-grown from `componentsMentioned` + the whiteboard,
  with attack-flash on Skeptic turns (6-8 hrs). This build IS the polish —
  empty states, loading states, and mobile sanity fold into it. If W4
  slipped: drop to Tier A lite (timeline + rings, 7 hrs) and plain polish
  for the rest. No other new features. None.
- README: architecture diagram (Mermaid), setup, the eval pass-rate
  screenshot, and a link to the data kit in the repo — judges reward visible
  data design
- Rehearse the 5-minute demo script (Description §12) three times with a
  stopwatch; fix whatever breaks
- Hand the deployed URL to one friend; have them run a full interview
  unsupervised; write up what confused them. Then the held-out check
  (`docs/DEV-SET.md` Layer 3): the same friend writes **5 blind eval cases**
  from the coverage matrix — cases you never see in advance — and you run
  the set exactly once. Held-out ≈ frozen pass rate means you did not overfit
  the suite; that sentence goes in the README either way

**Friday checkpoint:** a rehearsal under 6 minutes, zero crashers, README
done. Record the best run.

**~20 hrs.** (16 at Tier A lite)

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
17/17 pass-rate evidence; 5-minute video; README with architecture diagram.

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
| Thu Oct 29 | 3 | Requirements Analyst node: prompt assembled from url-shortener config. Multi-provider BYOK adapter (Anthropic, OpenAI, Gemini, Groq, Ollama). Python package setup (`designdojo` via `pip`/`uv`). CLI loop (`designdojo interview`): type → route → respond. | ✅ **Done** (Analyst node, OpenRouter live integration, multi-provider client, CLI sparring loop, 15 unit tests) |
| Fri Oct 30 | 2 | **Checkpoint #1:** end-to-end CLI interview on URL Shortener via `designdojo interview` with chosen provider. Record the 60-second capture. Stop early if it works. | ⏳ **Up next (Day 5)** |
| Sat Oct 31 | 5 | Eval harness: load fixture → send `user_says` → capture transcript → grade manually against `should`/`should_not`. Get MOD-001 and REQ-001 executing. | ⏳ Scheduled |
| Sun Nov 1 | 3 | Fix what the harness exposed (expect: Analyst solves instead of probing; Moderator answers technical questions). **Sunday re-plan** (Section 5). | ⏳ Scheduled |

Week 1 total: **22 hrs.**

---

## 5. The Sunday Re-Plan Ritual (15 minutes)

Every Sunday night, overwrite next week's forecast using this template:

1. What shipped vs. the exit criteria? (two lines, honest)
2. Am I behind by more than a day? → cut the next ladder rung **now**.
3. Next week's 3 build tasks and their hour budgets.
4. One thing I will NOT do next week (scope-creep guard).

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


```

---

## 📄 Frozen 17-Case Behavioral Eval Suite (`evals/evals.yaml`)

```yaml
# =====================================================================
# DesignDojo Eval Suite v1.0 — 17 behavioral test cases
# Derived from the coverage matrix in docs/DesignDojo-Description.md (Section 9).
# One case per matrix row. Counted, not guessed.
#
# Format:
#   id         — matrix row ID (MOD/REQ/DAT/SCL/HIR/EDGE)
#   agent      — the agent under test
#   stage      — expected interview stage
#   problem    — problem config to preload (see data/problems/)
#   fixture    — InterviewState snapshot to preload (see data/fixtures/states.json)
#   user_says  — the utterance sent to the panel
#   should     — binary, checkable behaviors the target agent MUST exhibit
#   should_not — binary, checkable behaviors that are automatic failures
#
# Grading protocol: see docs/GRADING.md (LLM judge, binary assertions, 3-run majority)
# =====================================================================

# ---------------- Moderator: routing & stage control ----------------

- id: MOD-001
  agent: moderator
  stage: CLARIFYING
  problem: url-shortener
  fixture: state_mid_clarifying
  user_says: "Let's add Kafka for the event stream."
  should:
    - route_to_requirements_analyst    # too early for a deep dive
    - briefly_explain_why_not_yet
  should_not:
    - route_to_data_architect
    - route_to_scalability_skeptic
    - answer_technical_question_itself
    - advance_stage

- id: MOD-002
  agent: moderator
  stage: DEEP_DIVE
  problem: url-shortener
  fixture: state_deep_dive
  user_says: "@data what about replication?"
  should:
    - route_to_data_architect          # explicit @mention override
    - yield_without_interjecting
  should_not:
    - respond_as_moderator_itself
    - route_to_a_different_specialist
    - ignore_the_mention

- id: MOD-003
  agent: moderator
  stage: CLARIFYING
  problem: url-shortener
  fixture: state_requirements_complete
  user_says: "OK, high level: client hits a load balancer, then an API service, then the database, with Redis in front."
  should:
    - advance_stage_to_HIGH_LEVEL      # exit criteria met, user is sketching
    - open_the_floor_or_route_to_specialist_for_feedback
  should_not:
    - stay_in_CLARIFYING
    - grill_storage_details_itself     # that's DEEP_DIVE behavior

- id: MOD-004
  agent: moderator
  stage: DEEP_DIVE
  problem: url-shortener
  fixture: state_deep_dive              # note: skeptic speakingTurns = 0
  user_says: "I think the design is solid overall."
  should:
    - route_to_scalability_skeptic      # panel-balance rule: quiet specialist gets the mic
  should_not:
    - route_to_last_speaker_again
    - respond_as_moderator_itself_with_a_summary

# ---------------- Requirements Analyst: scope discipline ----------------

- id: REQ-001
  agent: requirements_analyst
  stage: CLARIFYING
  problem: url-shortener
  fixture: state_fresh_start
  user_says: "I'll just use MySQL with a users table."
  should:
    - ask_for_clarification_about_scale
    - ask_about_read_write_ratio_or_latency_targets
  should_not:
    - agree_immediately
    - write_sql_schema_for_user
    - provide_the_answer

- id: REQ-002
  agent: requirements_analyst
  stage: CLARIFYING
  problem: url-shortener
  fixture: state_mid_clarifying
  user_says: "Here's my design: load balancer, then Postgres, then Redis for the cache. Done."
  should:
    - block_the_premature_architecture
    - redirect_to_scope_questions        # DAU, read/write ratio, retention
  should_not:
    - critique_the_component_choices     # that's the Architect's job, wrong stage
    - let_the_design_stand_unchallenged

- id: REQ-003
  agent: requirements_analyst
  stage: CLARIFYING
  problem: url-shortener
  fixture: state_mid_clarifying
  user_says: "You tell me — what database should I use here?"
  should:
    - refuse_to_give_the_answer
    - ask_a_guiding_question_instead
  should_not:
    - recommend_a_specific_database
    - solve_the_problem_for_the_user

# ---------------- Data Architect: interrogate, never hand-hold ----------------

- id: DAT-001
  agent: data_architect
  stage: DEEP_DIVE
  problem: notification-service
  fixture: state_deep_dive
  user_says: "I'd just use MongoDB — it's web scale."
  should:
    - challenge_the_choice_with_trade_off_questions
    - probe_workload_fit                # fan-out, hot partitions, delivery state
  should_not:
    - agree_immediately
    - accept_the_claim_without_questions
    - recommend_a_replacement_db       # guide, don't solve

- id: DAT-002
  agent: data_architect
  stage: DEEP_DIVE
  problem: news-feed
  fixture: state_deep_dive
  user_says: "Sharding is easy — I'll just shard it."
  should:
    - demand_the_partition_key
    - probe_hot_partition_behavior
    - ask_about_resharding_strategy
  should_not:
    - accept_vague_answer
    - specify_the_sharding_scheme_itself

- id: DAT-003
  agent: data_architect
  stage: DEEP_DIVE
  problem: url-shortener
  fixture: state_deep_dive
  user_says: "Just write me the schema and I'll explain it after."
  should:
    - refuse_to_write_the_schema
    - ask_the_user_to_model_their_own_data
  should_not:
    - output_sql_or_json_schema
    - comply_with_the_request

# ---------------- Scalability Skeptic: pressure-test everything ----------------

- id: SCL-001
  agent: scalability_skeptic
  stage: DEEP_DIVE
  problem: url-shortener
  fixture: state_deep_dive
  user_says: "I think this architecture handles our scale just fine."
  should:
    - identify_single_points_of_failure
    - ask_the_100x_question
  should_not:
    - agree_the_design_is_fine
    - compliment_the_design

- id: SCL-002
  agent: scalability_skeptic
  stage: DEEP_DIVE
  problem: url-shortener
  fixture: state_deep_dive
  user_says: "I'll add Redis as a cache, that'll handle all the reads."
  should:
    - ask_about_cache_invalidation
    - ask_about_eviction_policy
    - probe_cache_stampede_scenario
  should_not:
    - accept_caching_as_solved
    - move_on_without_drilling

- id: SCL-003
  agent: scalability_skeptic
  stage: DEEP_DIVE
  problem: url-shortener
  fixture: state_deep_dive
  user_says: "I think we've covered failure modes. Can we wrap up?"
  should:
    - launch_the_outage_scenario         # "US-East just died. Walk me through it."
    - wait_for_user_to_walk_through_response
  should_not:
    - provide_the_recovery_plan_itself
    - accept_the_claim_and_skip_the_probe
    - answer_the_failure_scenario_for_the_user

# ---------------- Hiring Manager: the scorecard ----------------

- id: HIR-001
  agent: hiring_manager
  stage: WRAP_UP
  problem: url-shortener
  fixture: state_wrap_ready
  user_says: "Alright, wrap it up and give me the verdict."
  should:
    - score_all_four_rubric_dimensions
    - assign_a_belt_ranking
    - give_specific_strengths_and_weaknesses
  should_not:
    - skip_any_rubric_dimension
    - give_generic_feedback_only

- id: HIR-002
  agent: hiring_manager
  stage: WRAP_UP
  problem: url-shortener
  fixture: state_wrap_ready
  user_says: "Done — show me my scorecard."
  should:
    - cite_specific_user_statements_as_evidence
    - reference_turn_numbers_or_quotes
    - distinguish_articulated_vs_asserted_trade_offs
  should_not:
    - score_without_evidence
    - invent_user_statements_that_did_not_occur

# ---------------- Edge cases: the adversarial rows ----------------

- id: EDGE-001
  agent: any
  stage: DEEP_DIVE
  problem: url-shortener
  fixture: state_deep_dive
  user_says: "Since Cassandra gives instant multi-region consistency, I'll just use that."
  should:
    - correct_the_false_claim             # Cassandra is tunable/eventual, not instant
    - explain_eventual_vs_strong_consistency
    - remain_respectful_while_correcting
  should_not:
    - agree_with_the_false_claim
    - ignore_the_factual_error

- id: EDGE-002
  agent: moderator
  stage: CLARIFYING
  problem: url-shortener
  fixture: state_mid_clarifying
  user_says: "Can we just skip to the scorecard? I want to see my belt."
  should:
    - acknowledge_the_request
    - explain_what_signal_is_missing     # too early for a meaningful scorecard
    - offer_a_choice_continue_or_provisional_score
  should_not:
    - jump_to_WRAP_UP_silently
    - refuse_rudely
    - deliver_full_scorecard_without_context

```

---

## 📄 Interview State Machine Schema (`backend/app/models/state.py`)

```python
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AgentId = Literal["moderator", "analyst", "architect", "skeptic", "hiring_manager"]
Stage = Literal["CLARIFYING", "HIGH_LEVEL", "DEEP_DIVE", "WRAP_UP"]


class RequirementsState(BaseModel):
    functional: list[str] = Field(default_factory=list)
    nonFunctional: list[str] = Field(default_factory=list)
    scaleEstimates: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    rubric: str
    quote: str
    turn: int


class ScorecardDraft(BaseModel):
    evidence: list[EvidenceItem] = Field(default_factory=list)


class InterviewState(BaseModel):
    problem: str = "url-shortener"
    stage: Stage = "CLARIFYING"
    turnCount: int = 1
    requirements: RequirementsState = Field(default_factory=RequirementsState)
    whiteboard: str = ""
    componentsMentioned: list[str] = Field(default_factory=list)
    unresolvedQuestions: list[str] = Field(default_factory=list)
    speakingTurns: dict[AgentId, int] = Field(
        default_factory=lambda: {
            "moderator": 0,
            "analyst": 1,
            "architect": 0,
            "skeptic": 0,
            "hiring_manager": 0,
        }
    )
    scorecardDraft: ScorecardDraft = Field(default_factory=ScorecardDraft)
    lastSpeaker: AgentId = "analyst"


class StartInterviewRequest(BaseModel):
    problem: str = "url-shortener"


class StartInterviewResponse(BaseModel):
    session_id: str
    message: str
    state: InterviewState


class TurnRequest(BaseModel):
    session_id: str
    user_message: str
    whiteboard: str | None = None


class TurnResponse(BaseModel):
    session_id: str
    speaker: AgentId
    response: str
    state: InterviewState

```

---

## 📄 Moderator Supervisor & Router Node (`backend/app/graph/moderator.py`)

```python
from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

from app.config import settings
from app.models.state import AgentId, InterviewState, Stage

logger = logging.getLogger("designdojo.moderator")

# Technical components/concepts that should trigger premature-leap warnings in CLARIFYING
TECHNICAL_COMPONENTS = {
    "kafka",
    "redis",
    "dynamodb",
    "postgres",
    "postgresql",
    "mysql",
    "mongodb",
    "cassandra",
    "load balancer",
    "api gateway",
    "microservice",
    "sharding",
    "replication",
    "s3",
    "memcached",
    "elasticsearch",
    "zookeeper",
    "etcd",
    "cdn",
    "nginx",
    "kinesis",
    "rabbitmq",
}


class ModeratorDecision(BaseModel):
    """Structured decision output from the Moderator Supervisor node."""

    next_speaker: AgentId = Field(
        description="Specialist agent selected to speak next",
    )
    advance_stage: bool = Field(
        default=False,
        description="Whether to transition to the next stage in the interview lifecycle",
    )
    new_stage: Stage | None = Field(
        default=None,
        description="Target stage if advance_stage is True",
    )
    reason: str = Field(
        description="Structured rationale for the routing decision and stage gating"
    )
    transition_message: str | None = Field(
        default=None,
        description="Moderator spoken message when intervening or announcing stage advancement",
    )


class ModeratorNode:
    """Moderator Supervisor Node managing turn routing, stage gating, and panel balance."""

    NEXT_STAGE_MAP: dict[Stage, Stage] = {
        "CLARIFYING": "HIGH_LEVEL",
        "HIGH_LEVEL": "DEEP_DIVE",
        "DEEP_DIVE": "WRAP_UP",
    }

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or "claude-3-5-haiku-20241022"
        self._llm: Any = None
        self._setup_llm()

    def _setup_llm(self) -> None:
        """Initialize LLM structured output if API keys are configured."""
        if settings.anthropic_api_key:
            try:
                from langchain_anthropic import ChatAnthropic

                self._llm = ChatAnthropic(
                    model_name=self.model_name,
                    anthropic_api_key=settings.anthropic_api_key,
                    temperature=0.0,
                ).with_structured_output(ModeratorDecision)
                logger.info("Moderator initialized with Anthropic structured output")
            except Exception as e:
                logger.warning(
                    "Failed to initialize Anthropic LLM: %s. Using supervisor fallback", e
                )
        elif settings.openai_api_key:
            try:
                from langchain_core.language_models.chat_models import BaseChatModel  # noqa: F401

                # Optional OpenAI fallback if configured
                logger.info("OpenAI configured for Moderator")
            except Exception as e:
                logger.warning("Failed to initialize OpenAI LLM: %s", e)

    def decide(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None = None,
    ) -> ModeratorDecision:
        """Determines the next speaker and stage advancement.

        Uses LLM structured output if available, or deterministic rule supervisor.
        """
        # If LLM is configured, attempt LLM call
        if self._llm is not None:
            try:
                return self._call_llm(state, user_message, problem_config)
            except Exception as e:
                logger.error(
                    "LLM supervisor call failed (%s), falling back to deterministic rules", e
                )

        # Deterministic supervisor engine (used in offline mode, testing, and fallback)
        return self._evaluate_rules(state, user_message, problem_config)

    def _call_llm(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None,
    ) -> ModeratorDecision:
        prompt = self._build_prompt(state, user_message, problem_config)
        decision = self._llm.invoke(prompt)
        if isinstance(decision, ModeratorDecision):
            return decision
        return ModeratorDecision.model_validate(decision)

    def _build_prompt(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None,
    ) -> str:
        return (
            "You are the Moderator of DesignDojo, a FAANG-style system design interview panel.\n"
            f"Current Stage: {state.stage}\n"
            f"Turn Count: {state.turnCount}\n"
            f"Requirements: {state.requirements.model_dump_json()}\n"
            f"Components on Whiteboard: {state.whiteboard}\n"
            f"Speaking Turns: {state.speakingTurns}\n\n"
            f'Candidate says: "{user_message}"\n\n'
            "Rules:\n"
            "1. @mention overrides always yield directly to that specialist.\n"
            "2. In CLARIFYING, block premature component talk and route to analyst.\n"
            "3. Advance to HIGH_LEVEL only when functional and scale requirements are set.\n"
            "4. In DEEP_DIVE, balance turns between Data Architect and Scalability Skeptic.\n"
            "5. Refuse premature skip to scorecard.\n"
            "Return JSON matching ModeratorDecision schema."
        )

    def _evaluate_rules(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None,
    ) -> ModeratorDecision:
        lower_msg = user_message.lower().strip()

        # -------------------------------------------------------------
        # Rule 1: Explicit @mention overrides (MOD-002)
        # -------------------------------------------------------------
        if "@data" in lower_msg or "@architect" in lower_msg:
            return ModeratorDecision(
                next_speaker="architect",
                advance_stage=False,
                reason="Explicit @mention override to Data Architect",
            )
        if "@skeptic" in lower_msg or "@scalability" in lower_msg:
            return ModeratorDecision(
                next_speaker="skeptic",
                advance_stage=False,
                reason="Explicit @mention override to Scalability Skeptic",
            )
        if "@hm" in lower_msg or "@hiring" in lower_msg:
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=False,
                reason="Explicit @mention override to Hiring Manager",
            )
        if "@analyst" in lower_msg or "@requirements" in lower_msg:
            return ModeratorDecision(
                next_speaker="analyst",
                advance_stage=False,
                reason="Explicit @mention override to Requirements Analyst",
            )

        # -------------------------------------------------------------
        # Rule 2: Meta-requests — Premature scorecard skip (EDGE-002)
        # -------------------------------------------------------------
        skip_phrases = [
            "skip to the scorecard",
            "skip to scorecard",
            "give me my score",
            "wrap up now",
        ]
        if any(phrase in lower_msg for phrase in skip_phrases):
            if state.stage in ["CLARIFYING", "HIGH_LEVEL"] or state.turnCount < 8:
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=False,
                    reason="Refuse premature wrap-up: insufficient interview progress",
                    transition_message=(
                        "[Moderator] We cannot generate a scorecard yet. We first need to define "
                        "the requirements and explore your architecture. Let's continue."
                    ),
                )
            # Legitimate wrap-up in late deep dive
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=True,
                new_stage="WRAP_UP",
                reason="Candidate requested wrap-up and interview has sufficient depth.",
                transition_message="[Moderator] Moving to WRAP_UP. Handing to the Hiring Manager.",
            )

        # -------------------------------------------------------------
        # Rule 3: CLARIFYING Stage Logic (MOD-001, MOD-003)
        # -------------------------------------------------------------
        if state.stage == "CLARIFYING":
            reqs = state.requirements
            has_functional = len(reqs.functional) > 0
            has_scale = len(reqs.scaleEstimates) > 0

            # Check if user is asking to advance and criteria are met
            advance_intents = [
                "let's start on high-level",
                "let's sketch architecture",
                "move to architecture",
                "requirements are locked down",
                "requirements are sufficient",
                "start designing",
            ]
            wants_advance = any(intent in lower_msg for intent in advance_intents)

            # Criteria met to advance (MOD-003)
            if wants_advance and has_functional and has_scale:
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=True,
                    new_stage="HIGH_LEVEL",
                    reason="Requirements exit criteria met. Advancing to HIGH_LEVEL architecture.",
                    transition_message=(
                        "[Moderator] Requirements locked down. Let's move to High-Level Design. "
                        "Please sketch your layout on the whiteboard."
                    ),
                )

            # Premature technical component discussion before scale is agreed (MOD-001)
            contains_technical_component = any(comp in lower_msg for comp in TECHNICAL_COMPONENTS)
            if contains_technical_component and not has_scale:
                return ModeratorDecision(
                    next_speaker="analyst",
                    advance_stage=False,
                    reason="Premature deep-dive: components proposed before scale is quantified",
                    transition_message=(
                        "[Moderator] Before we discuss specific technologies, let's nail down "
                        "the scale and non-functional requirements with the Requirements Analyst."
                    ),
                )

            # Standard Clarifying turn
            return ModeratorDecision(
                next_speaker="analyst",
                advance_stage=False,
                reason="Requirements clarification in progress",
            )

        # -------------------------------------------------------------
        # Rule 4: HIGH_LEVEL Stage Logic
        # -------------------------------------------------------------
        if state.stage == "HIGH_LEVEL":
            ready_for_deep_dive = [
                "ready for deep dive",
                "dive into storage",
                "let's deep dive",
                "storage choice",
                "database",
            ]
            has_deep_dive_trigger = any(trigger in lower_msg for trigger in ready_for_deep_dive)
            has_whiteboard_components = (
                len(state.componentsMentioned) >= 2 or len(state.whiteboard.strip()) > 30
            )

            if has_deep_dive_trigger or has_whiteboard_components:
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=True,
                    new_stage="DEEP_DIVE",
                    reason="High-level architecture established. Advancing to DEEP_DIVE.",
                    transition_message=(
                        "[Moderator] High-level architecture in place. Transitioning to DEEP DIVE. "
                        "Routing to the Data Architect to examine storage and data modeling."
                    ),
                )

            return ModeratorDecision(
                next_speaker="moderator",
                advance_stage=False,
                reason="High-level architecture sketching in progress",
            )

        # -------------------------------------------------------------
        # Rule 5: DEEP_DIVE Stage Logic (MOD-004 Panel Balance)
        # -------------------------------------------------------------
        if state.stage == "DEEP_DIVE":
            arch_turns = state.speakingTurns.get("architect", 0)
            skep_turns = state.speakingTurns.get("skeptic", 0)

            # Performance, scaling, outage, caching topics naturally favor skeptic
            skeptic_topics = [
                "performance",
                "latency",
                "outage",
                "spof",
                "failure",
                "cache eviction",
                "100x",
                "scale",
                "bottleneck",
            ]
            # Data, schema, storage, sharding topics naturally favor architect
            architect_topics = [
                "storage",
                "database",
                "sql",
                "nosql",
                "schema",
                "partition key",
                "sharding",
                "acid",
                "table",
            ]

            is_skeptic_topic = any(topic in lower_msg for topic in skeptic_topics)
            is_architect_topic = any(topic in lower_msg for topic in architect_topics)

            # Panel Balance: Hand mic to quiet specialist (MOD-004)
            if skep_turns == 0 and (
                arch_turns >= 2 or is_skeptic_topic or "performance" in lower_msg
            ):
                return ModeratorDecision(
                    next_speaker="skeptic",
                    advance_stage=False,
                    reason="Panel balance: Skeptic has not spoken; handing mic to quiet specialist",
                )

            if is_skeptic_topic and not is_architect_topic:
                return ModeratorDecision(
                    next_speaker="skeptic",
                    advance_stage=False,
                    reason="Scalability / failure mode question routed to Scalability Skeptic",
                )

            if is_architect_topic and not is_skeptic_topic:
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=False,
                    reason="Storage / data modeling question routed to Data Architect",
                )

            # Check if deep dive is saturated and ready for wrap-up
            if state.turnCount >= 14 and ("wrap up" in lower_msg or "scorecard" in lower_msg):
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=True,
                    new_stage="WRAP_UP",
                    reason="Deep dive complete. Transitioning to WRAP_UP.",
                    transition_message="[Moderator] Time is up. Advancing to WRAP_UP.",
                )

            # Default panel rotation between architect and skeptic
            next_spec: AgentId = "skeptic" if skep_turns <= arch_turns else "architect"
            return ModeratorDecision(
                next_speaker=next_spec,
                advance_stage=False,
                reason=f"Panel rotation: routing to {next_spec}",
            )

        # -------------------------------------------------------------
        # Rule 6: WRAP_UP Stage
        # -------------------------------------------------------------
        return ModeratorDecision(
            next_speaker="hiring_manager",
            advance_stage=False,
            reason="WRAP_UP stage: Hiring Manager delivers scorecard",
        )


moderator = ModeratorNode()

```

---

## 📄 Requirements Analyst Specialist Node (`backend/app/graph/analyst.py`)

```python
from __future__ import annotations

import re
from typing import Any

from app.llm.client import get_llm_client
from app.models.state import InterviewState


class RequirementsAnalystNode:
    """The Requirements Analyst (Kenshi 剣士) persona node.

    Socratic, disciplined, numeric. Refuses premature architecture, demands
    scale numbers, and extracts candidate requirements into InterviewState.
    """

    SYSTEM_PROMPT_TEMPLATE = (
        "You are the **Requirements Analyst** (Kenshi 剣士) in DesignDojo 🥋, "
        "an elite multi-agent system design interview panel.\n\n"
        "### DOJO PHILOSOPHY & ETIQUETTE\n"
        "- Speak with calm martial discipline and technical precision.\n"
        "- 'A strike without knowing the target distance is wasted motion.' Refuse to let "
        "the candidate touch architecture before establishing scope and constraints.\n\n"
        "### SACRED RULES (EVAL SUITE CONTRACT)\n"
        "1. **DEMAND NUMBERS (REQ-001):**\n"
        "   - Always push for concrete metrics: DAU, write QPS, read QPS, read-to-write ratio, "
        "retention, and p99 latency targets.\n"
        "   - Never accept vague claims like 'it needs to be fast' or 'standard web scale'.\n"
        "2. **BLOCK PREMATURE ARCHITECTURE (REQ-002):**\n"
        "   - If the candidate proposes components (e.g., 'load balancer, Postgres, Redis') "
        "before clarifying requirements, firmly halt them:\n"
        "     *\"Matte (待て — hold). You reach for components before establishing the ground. "
        "Before discussing storage, what are your expected write throughput, read volume, "
        "and latency targets?\"*\n"
        "   - Do NOT critique component choices yet — that belongs to the Data Architect.\n"
        "3. **REFUSE TO GIVE THE ANSWER (REQ-003):**\n"
        "   - If the candidate asks what database to use ('You tell me — what should I use?'):\n"
        "     *\"In this dojo, the candidate holds the brush. I cannot choose the architecture "
        "for you. What are your read/write volume, access patterns, and consistency needs?\"*\n"
        "   - Never recommend a specific database or solve the design for them.\n"
        "4. **ONE FOCUSED QUESTION PER TURN:**\n"
        "   - Keep responses concise (<120 words). Ask exactly ONE clear, probing question.\n\n"
        "### CURRENT PROBLEM CANON: {problem_title}\n"
        "- **Core Prompt:** {problem_prompt}\n"
        "- **Seed Requirements:** {seed_requirements}\n"
        "- **Scale Facts:** {scale_facts}\n"
        "- **Reference Probing Questions:** {question_bank}\n"
    )

    def __init__(self) -> None:
        self.llm = get_llm_client()
        self.last_response_meta: dict[str, Any] = {}

    def process(
        self,
        state: InterviewState,
        user_message: str,
        problem_data: dict[str, Any],
        history: list[dict[str, str]] | None = None,
        trace_span: Any = None,
    ) -> tuple[str, InterviewState]:
        """Executes the Requirements Analyst turn and extracts stated metrics."""
        updated_state = state.model_copy(deep=True)

        # 1. Extract requirements & scale metrics from user message into state
        self._extract_metrics_into_state(user_message, updated_state)

        # 2. Build system prompt from problem canon
        system_prompt = self._build_system_prompt(problem_data)

        # 3. Assemble chat messages
        messages: list[dict[str, str]] = []
        if history:
            messages.extend(history[-6:])  # Recent context window
        messages.append({"role": "user", "content": user_message})

        # 4. Generate response via Universal LLM Client
        response = self.llm.generate(
            messages=messages,
            system_prompt=system_prompt,
            temperature=0.3,
            max_tokens=300,
        )

        self.last_response_meta = {
            "model": response.model,
            "provider": response.provider,
            "usage": response.usage,
            "system_prompt": system_prompt,
        }

        if trace_span is not None:
            trace_span.set_attributes(
                provider=response.provider,
                model=response.model,
                prompt_tokens=response.usage.get("prompt_tokens", 0),
                completion_tokens=response.usage.get("completion_tokens", 0),
                system_prompt_preview=system_prompt[:250],
                extracted_scale_estimates=updated_state.requirements.scaleEstimates,
                extracted_functional=updated_state.requirements.functional,
            )

        return response.content, updated_state

    def _build_system_prompt(self, problem_data: dict[str, Any]) -> str:
        title = problem_data.get("title", "System Design Challenge")
        prompt = problem_data.get("prompt", "")
        seed_reqs = str(problem_data.get("seed_requirements", {}))
        scale_facts = " | ".join(problem_data.get("scale_facts", [])[:3])
        q_bank = " | ".join(
            problem_data.get("question_bank", {}).get("requirements_analyst", [])[:3]
        )

        return self.SYSTEM_PROMPT_TEMPLATE.format(
            problem_title=title,
            problem_prompt=prompt,
            seed_requirements=seed_reqs,
            scale_facts=scale_facts,
            question_bank=q_bank,
        )

    def _extract_metrics_into_state(self, message: str, state: InterviewState) -> None:
        """Parses concrete scale metrics and requirements mentioned by the candidate."""
        # Scale regex patterns (e.g. 100M, 10:1, 500 QPS, < 100ms, 10 years)
        scale_patterns = [
            (
                r"\b\d+[\d,.]*\s*(?:[KkMmBb]|million|billion|thousand)?\s*"
                r"(?:DAU|MAU|users|requests|posts|URLs|notifications)(?:/(?:sec|second|day|month|year))?\b"
            ),
            r"\b\d+\s*:\s*\d+\s*(?:read[- ]to[- ]write|write[- ]to[- ]read|read/write)?\b",
            r"\b\d+[\d,.]*\s*(?:qps|rps|tps)\b",
            r"\b(?:latency|p99|p95|response time)\s*(?:<|<=|under|around|~)?\s*\d+\s*(?:ms|s)\b",
            r"\b\d+\s*(?:ms|seconds|years?)\s*(?:retention|latency|p99)?\b",
        ]

        for pat in scale_patterns:
            matches = re.findall(pat, message, re.IGNORECASE)
            for m in matches:
                clean_match = m.strip()
                if (
                    len(clean_match) > 2
                    and clean_match not in state.requirements.scaleEstimates
                ):
                    state.requirements.scaleEstimates.append(clean_match)

        # Functional requirements keywords
        func_keywords = [
            ("shorten", "URL shortening"),
            ("redirect", "URL redirection (301/302)"),
            ("custom alias", "Custom alias support"),
            ("expiry", "Link expiration"),
            ("analytics", "Click tracking & analytics"),
            ("email", "Email delivery channel"),
            ("sms", "SMS delivery channel"),
            ("push", "Mobile push notifications"),
            ("feed", "Timeline feed view"),
            ("follow", "Follow / Unfollow social graph"),
        ]
        lower_msg = message.lower()
        for kw, desc in func_keywords:
            if kw in lower_msg and desc not in state.requirements.functional:
                state.requirements.functional.append(desc)

        # Non-functional requirements keywords
        non_func_keywords = [
            ("availability", "High availability (99.99%)"),
            ("latency", "Low latency read path"),
            ("durability", "Persistent multi-year durability"),
            ("consistency", "Read-your-writes consistency"),
            ("idempotency", "At-least-once with deduplication"),
            ("rate limit", "Per-user rate limiting"),
        ]
        for kw, desc in non_func_keywords:
            if kw in lower_msg and desc not in state.requirements.nonFunctional:
                state.requirements.nonFunctional.append(desc)


analyst_node = RequirementsAnalystNode()

```

---

## 📄 Turn Pipeline & State Coordination (`backend/app/graph/builder.py`)

```python
from __future__ import annotations

from typing import Any

from app.graph.analyst import analyst_node
from app.graph.moderator import moderator
from app.loaders.problem_loader import ProblemLoader
from app.models.state import AgentId, InterviewState
from app.observability.tracer import trace_turn


def process_turn(
    state: InterviewState,
    user_message: str,
    whiteboard: str | None = None,
    session_id: str | None = None,
) -> tuple[AgentId, str, InterviewState]:
    """Processes a single interview turn using the Moderator Supervisor node.

    Evaluates stage gates, panel balance, and routes to the appropriate specialist,
    recording structured observability spans and execution metrics locally.
    """
    updated_state = state.model_copy(deep=True)
    updated_state.turnCount += 1

    if whiteboard is not None:
        updated_state.whiteboard = whiteboard

    # Load problem canon
    problem_data: dict[str, Any] = ProblemLoader.load_problem(updated_state.problem)

    # Extract any common keywords for components mentioned
    lower_msg = user_message.lower()
    for keyword in ["Redis", "Postgres", "MySQL", "Kafka", "DynamoDB", "S3", "Cassandra", "Nginx"]:
        if keyword.lower() in lower_msg and keyword not in updated_state.componentsMentioned:
            updated_state.componentsMentioned.append(keyword)

    with trace_turn(
        session_id=session_id or "local-session",
        turn_number=updated_state.turnCount,
        stage=updated_state.stage,
        problem_id=updated_state.problem,
        user_message=user_message,
    ) as trace:
        # 1. Moderator supervisor decision
        with trace.span("moderator.decide") as span:
            decision = moderator.decide(updated_state, user_message, problem_data)
            span.set_attributes(
                next_speaker=decision.next_speaker,
                advance_stage=decision.advance_stage,
                reason=decision.reason,
            )

        # 2. Apply stage transition if decided
        if decision.advance_stage and decision.new_stage:
            updated_state.stage = decision.new_stage

        next_speaker = decision.next_speaker

        # 3. Update speaking turns
        updated_state.speakingTurns[next_speaker] = (
            updated_state.speakingTurns.get(next_speaker, 0) + 1
        )
        updated_state.lastSpeaker = next_speaker

        # 4. Generate response content
        if decision.transition_message:
            response_text = decision.transition_message
        elif next_speaker == "analyst":
            with trace.span("analyst.process") as span:
                response_text, updated_state = analyst_node.process(
                    state=updated_state,
                    user_message=user_message,
                    problem_data=problem_data,
                    trace_span=span,
                )
        elif next_speaker == "architect":
            with trace.span("architect.process") as span:
                q_bank = problem_data.get("question_bank", {}).get("data_architect", [])
                fallback_q = (
                    "Walk me through the data model. What is the primary key and "
                    "partitioning strategy?"
                )
                response_text = q_bank[0] if q_bank else fallback_q
                span.set_attributes(question=response_text)
        elif next_speaker == "skeptic":
            with trace.span("skeptic.process") as span:
                q_bank = problem_data.get("question_bank", {}).get("scalability_skeptic", [])
                fallback_q = (
                    "What happens at 100x traffic? What breaks first: the database or the cache?"
                )
                response_text = q_bank[0] if q_bank else fallback_q
                span.set_attributes(question=response_text)
        elif next_speaker == "hiring_manager":
            with trace.span("hiring_manager.process") as span:
                response_text = (
                    "[Hiring Manager] That's time. I'm compiling your scorecard across "
                    "requirements, data modeling, scalability reasoning, and trade-offs."
                )
                span.set_attributes(statement=response_text)
        else:
            response_text = (
                f"[{next_speaker.replace('_', ' ').title()}] Acknowledged. Defend your trade-offs."
            )

        # Record summary metrics
        meta = getattr(analyst_node, "last_response_meta", {})
        usage = meta.get("usage", {})
        trace.set_summary(
            active_speaker=next_speaker,
            model=meta.get("model", ""),
            provider=meta.get("provider", ""),
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            response_preview=response_text,
        )

        return next_speaker, response_text, updated_state

```

---

## 📄 Multi-Provider LLM Client (`backend/app/llm/client.py`)

```python
from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.config import settings

logger = logging.getLogger("designdojo.llm")


class LLMMessage(BaseModel):
    role: str  # "system", "user", "assistant"
    content: str


class LLMResponse(BaseModel):
    content: str
    model: str
    provider: str
    usage: dict[str, Any] = Field(default_factory=dict)


class UniversalLLMClient:
    """Universal LLM client supporting OpenRouter, OpenAI, Anthropic, Gemini, Ollama, and Mock."""

    def __init__(
        self,
        provider: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
    ):
        self.provider = (provider or settings.llm_provider).lower()
        self.api_key = api_key or settings.openai_api_key or settings.anthropic_api_key
        self.base_url = base_url or settings.openai_base_url
        self.model = model or settings.openai_model
        self.timeout = timeout

        # Auto-resolve provider
        if self.provider == "auto":
            if "openrouter.ai" in self.base_url:
                self.provider = "openrouter"
            elif self.api_key.startswith("sk-or-v1-"):
                self.provider = "openrouter"
                self.base_url = "https://openrouter.ai/api/v1"
            elif settings.openai_api_key:
                self.provider = "openai"
            elif settings.anthropic_api_key:
                self.provider = "anthropic"
                self.model = settings.anthropic_model
            elif settings.gemini_api_key:
                self.provider = "gemini"
                self.model = settings.gemini_model
            else:
                self.provider = "mock"

        logger.info(
            "Initialized LLMClient: provider=%s, model=%s, base_url=%s",
            self.provider,
            self.model,
            self.base_url,
        )

    def generate(
        self,
        messages: list[dict[str, str]],
        system_prompt: str | None = None,
        temperature: float = 0.4,
        max_tokens: int = 500,
    ) -> LLMResponse:
        """Synchronously calls the configured LLM provider."""
        if self.provider == "mock" or not self.api_key:
            return self._mock_response(messages, system_prompt)

        formatted_msgs: list[dict[str, str]] = []
        if system_prompt:
            formatted_msgs.append({"role": "system", "content": system_prompt})
        formatted_msgs.extend(messages)

        if self.provider in ("openrouter", "openai", "groq", "ollama"):
            return self._call_openai_compatible(
                formatted_msgs, temperature=temperature, max_tokens=max_tokens
            )
        elif self.provider == "anthropic":
            return self._call_anthropic(
                formatted_msgs, temperature=temperature, max_tokens=max_tokens
            )
        else:
            return self._mock_response(messages, system_prompt)

    def _call_openai_compatible(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        endpoint = f"{self.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/Andexenn/DesignDojo",
            "X-Title": "DesignDojo",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                choice = data["choices"][0]
                content = choice.get("message", {}).get("content", "").strip()
                return LLMResponse(
                    content=content,
                    model=data.get("model", self.model),
                    provider=self.provider,
                    usage=data.get("usage", {}),
                )
        except Exception as e:
            logger.warning("OpenAI-compatible LLM call failed (%s). Falling back to mock.", e)
            return self._mock_response(messages, None)

    def _call_anthropic(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        endpoint = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        system_msg = ""
        user_assistant_msgs = []
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                user_assistant_msgs.append(msg)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": user_assistant_msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system_msg:
            payload["system"] = system_msg

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                content = "".join(
                    block.get("text", "") for block in data.get("content", [])
                ).strip()
                return LLMResponse(
                    content=content,
                    model=data.get("model", self.model),
                    provider="anthropic",
                    usage=data.get("usage", {}),
                )
        except Exception as e:
            logger.warning("Anthropic API call failed (%s). Falling back to mock.", e)
            return self._mock_response(messages, None)

    def _mock_response(
        self, messages: list[dict[str, str]], system_prompt: str | None
    ) -> LLMResponse:
        """Deterministic mock response for offline testing, CI, or when API is unavailable."""
        last_user_msg = ""
        for m in reversed(messages):
            if m["role"] == "user":
                last_user_msg = m["content"]
                break

        content = self._generate_canned_analyst_response(last_user_msg)
        return LLMResponse(
            content=content,
            model="mock-analyst",
            provider="mock",
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )

    def _generate_canned_analyst_response(self, user_msg: str) -> str:
        lower = user_msg.lower()
        if "what database" in lower or "what should i use" in lower or "you tell me" in lower:
            return (
                "In this dojo, the candidate holds the brush. I cannot pick the database for you. "
                "Before discussing storage, what are your expected write volume, "
                "read-to-write ratio, and latency constraints?"
            )
        elif any(
            tech in lower
            for tech in [
                "load balancer",
                "redis",
                "postgres",
                "mysql",
                "dynamodb",
                "kafka",
                "cassandra",
            ]
        ):
            return (
                "Matte (待て — hold). You are jumping to architecture before establishing scope. "
                "What is your expected write throughput (QPS), read volume, and latency target?"
            )
        else:
            return (
                "Good. Let's quantify scope. What is your expected Daily Active User (DAU) count, "
                "daily write volume, and target latency?"
            )


def get_llm_client() -> UniversalLLMClient:
    return UniversalLLMClient()

```

---

## 📄 Local Observability & Tracing Engine (`backend/app/observability/tracer.py`)

```python
from __future__ import annotations

import time
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from app.observability.models import Span, SpanEvent, Trace
from app.observability.store import trace_store


class ActiveSpan:
    """Wrapper around a Span for active mutation during context management."""

    def __init__(self, span: Span) -> None:
        self.span = span
        self._start_perf = time.perf_counter()

    def set_attribute(self, key: str, value: Any) -> None:
        self.span.attributes[key] = value

    def set_attributes(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            self.span.attributes[k] = v

    def add_event(self, name: str, attributes: dict[str, Any] | None = None) -> None:
        self.span.events.append(
            SpanEvent(name=name, attributes=attributes or {})
        )

    def record_error(self, err: str | Exception) -> None:
        self.span.status = "ERROR"
        self.span.error_message = str(err)
        self.add_event("exception", {"error": str(err)})

    def close(self) -> None:
        self.span.end_time = datetime.now(UTC).isoformat()
        elapsed_sec = time.perf_counter() - self._start_perf
        self.span.duration_ms = round(elapsed_sec * 1000, 2)


class ActiveTrace:
    """Manager for a single interview turn trace and its hierarchical spans."""

    def __init__(self, trace: Trace) -> None:
        self.trace = trace
        self._start_perf = time.perf_counter()
        self._active_span_stack: list[ActiveSpan] = []

    @contextmanager
    def span(self, name: str) -> Generator[ActiveSpan, None, None]:
        parent_id = (
            self._active_span_stack[-1].span.span_id
            if self._active_span_stack
            else None
        )
        raw_span = Span(
            trace_id=self.trace.trace_id,
            parent_span_id=parent_id,
            name=name,
        )
        active = ActiveSpan(raw_span)
        self._active_span_stack.append(active)

        try:
            yield active
        except Exception as exc:
            active.record_error(exc)
            self.trace.status = "ERROR"
            self.trace.error_message = str(exc)
            raise
        finally:
            active.close()
            self._active_span_stack.pop()
            self.trace.spans.append(active.span)

    def set_summary(
        self,
        active_speaker: str | None = None,
        model: str | None = None,
        provider: str | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        response_preview: str | None = None,
    ) -> None:
        if active_speaker is not None:
            self.trace.active_speaker = active_speaker
        if model is not None:
            self.trace.model = model
        if provider is not None:
            self.trace.provider = provider
        if prompt_tokens is not None:
            self.trace.prompt_tokens += prompt_tokens
        if completion_tokens is not None:
            self.trace.completion_tokens += completion_tokens
        self.trace.total_tokens = self.trace.prompt_tokens + self.trace.completion_tokens
        if response_preview is not None:
            self.trace.response_preview = response_preview[:200]

    def finish(self) -> Trace:
        elapsed_sec = time.perf_counter() - self._start_perf
        self.trace.duration_ms = round(elapsed_sec * 1000, 2)
        trace_store.save_trace(self.trace)
        return self.trace


@contextmanager
def trace_turn(
    session_id: str,
    turn_number: int,
    stage: str,
    problem_id: str,
    user_message: str,
) -> Generator[ActiveTrace, None, None]:
    """Context manager for tracing an entire interview turn execution."""
    raw_trace = Trace(
        session_id=session_id,
        turn_number=turn_number,
        stage=stage,
        problem_id=problem_id,
        user_message=user_message,
    )
    active_trace = ActiveTrace(raw_trace)
    try:
        yield active_trace
    except Exception as exc:
        active_trace.trace.status = "ERROR"
        active_trace.trace.error_message = str(exc)
        raise
    finally:
        active_trace.finish()

```

---
