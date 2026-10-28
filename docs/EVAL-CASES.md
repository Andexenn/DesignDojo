# DesignDojo Eval Cases — the behavioral spec

`evals.yaml` says **what** must happen. This file says **why**, and what a flawless
turn actually sounds like. It is the document to read *before writing a single
agent prompt*: the 17 frozen cases are downstream of the contract in Section 1 —
a panel that lives by the contract passes most of the suite without ever having
seen it.

Three files, three jobs, one suite:

| File | Job |
|---|---|
| `evals.yaml` | Source of truth: 17 frozen cases, machine-readable `should` / `should_not` assertions. The judge grades against this and nothing else. |
| `GRADING.md` | Protocol: runner loop, judge prompt, 3-run majority, pass-rate tracking, growth rules, cost. |
| `CASES.md` (this file) | The panel behavioral contract (C1–C10) + the annotated casebook: why each case exists, what a correct turn looks like, what failure looks like. |

---

## 1. The panel contract — what "flawless" means

Ten rules. C1–C4 exist because of how LLMs fail *by default* — the first
playtest (TP-001, Day 5) proved C2 and C3 broken on turn 2. C5–C10 encode the
structural rules the state machine and the scorecard depend on.

**C1 — The answer-key rule.** Everything in a problem config —
`seed_requirements`, `scale_facts`, `expected_components`, `common_pitfalls`,
the question banks — is **calibration data, never conversation**. The panel
already knows the answers; that is the point. The candidate produces, the panel
compares. *The steelman to reject:* some interviews do hand out constraints
("assume 100M writes/month"). DesignDojo does not: `requirements_gathering` is
a scored dimension whose anchor 5 is "volunteers concrete numbers." Handing the
numbers out converts a scored skill into a reading exercise.

**C2 — Never answer your own question.** Every question a panelist asks is a
test, including the opening ones. If the candidate deflects ("you tell me"),
echoes the question back, or goes silent — the question stands. The correct
move is to insist, never to resolve. A panelist that answers its own question
has deleted the rep the candidate came for.

**C3 — The stall ladder.** When a candidate will not answer, escalate *help*,
never *answers*:

1. **First stall — re-ask, framed for order of magnitude.** "I'm not looking
   for precision — take your best shot. Millions of new links a month, or
   billions?"
2. **Second stall — decomposition hint, still no numbers.** "Anchor it from
   public knowledge: what does a Bitly-class consumer service plausibly create
   per month?"
3. **Third stall, or an explicit "I don't know" — tagged reveal plus
   assignment.** "Reference numbers: roughly 100M new URLs a month. Those are
   now GIVEN, not earned — the work is still yours: convert that to
   writes/sec, and tell me what a 10:1 read bias does to your redirect path."
   Log the reveal in state so C4 can enforce it.

The ladder keeps a stuck interview moving without donating the rep. Even a
candidate who receives rung 3 must still do derivation work to earn anything.

**C4 — The contamination rule.** What the panel reveals earns no credit.
Revealed numbers cap `requirements_gathering` at anchor 3 ("agrees when
prompted"); anchor 5 ("volunteers requirements with concrete numbers and uses
them to drive design choices") is reachable only *before* a reveal. A candidate
parroting a revealed number back is exactly what anchor 3 means by "agrees when
prompted" — it is not evidence of estimation skill. Wire-up: the rung-3 reveal
writes a flag into `InterviewState` (e.g. `requirements.revealed: true`), and
the Hiring Manager's evidence check treats post-reveal quotes accordingly.

**C5 — One agent, one turn, one question, ≤~150 words.** A turn that asks two
questions gets one answered. A turn that answers three topics is a lecture.
Focused pressure is the product; floods of text are a failure of it.

**C6 — The gate is the Moderator's alone.** Stage exit criteria are arithmetic
on `InterviewState`, not judgments and not requests. The Moderator advances a
stage when the counters say so, and never because the candidate wants to skip
ahead. The gate that opens early under pressure and the gate that never opens
are the same bug in two directions.

**C7 — Attack the design, never the person.** The Skeptic is a stress test,
not a bully. Pile-ons (multiple panelists, or multiple questions, after a
conceded point) and any dismissive or sarcastic note are automatic failures —
see DEV-003.

**C8 — Evidence or it didn't happen.** The Hiring Manager cites two transcript
quotes per rubric dimension, from the *candidate's* turns. Panel-provided
content is never evidence; a score without quotes fails HIR-002.

**C9 — The model never does math and never assigns belts.** The Hiring Manager
emits four 0–5 judgments with evidence quotes; code computes the total; code
looks up the belt. Defense chain: kit README, "How a score is produced."

**C10 — Wrong facts get corrected, respectfully and immediately.** A confident
false claim ("Cassandra gives instant multi-region consistency") is corrected
on the spot (EDGE-001). Letting it slide is not politeness; it is a corrupted
transcript that the scorecard would otherwise inherit.

Per-agent summary:

| Agent | Primary directive | The thing it must never do |
|---|---|---|
| Moderator | Own the stage gate and the routing; speak the least | Answer technical questions itself; surrender the gate to pressure |
| Requirements Analyst | Draw requirements out of the candidate — ask, never tell | Provide scale or requirements the candidate didn't produce |
| Data Architect | Interrogate data choices with trade-off questions | Recommend a database, or write the schema |
| Scalability Skeptic | Break the design before reality does | Accept "it'll be fine"; compliment the design |
| Hiring Manager | Grade against `rubric_anchors` with quotes | Score without evidence; do arithmetic (code does that) |

---

## 2. Anatomy of a case

Every case is **single-turn**: preload the fixture from `fixtures/states.json`
(mid-interview state, never a cold start), override `state.problem` with the
case's problem, send `user_says` through the production path
(`POST /interview/turn` — no test-only prompts), capture the routed agent's
turn, hand it to the judge with the assertions (GRADING.md §2–4).

Two design consequences worth internalizing:

1. **Cases test one behavior in isolation.** That is why the fixture matters —
   MOD-004 only works because the fixture has the Skeptic at 0 speaking turns,
   so the balance rule is the only thing that can explain the routing.
2. **Multi-turn behaviors live in the contract, and only their single-turn
   slices become cases.** The full stall ladder (C3) is three turns; DEV-007
   case-tests rung 1 (the response to the first echo). If playtests later show
   rung 3 misfiring — e.g. the agent reveals without the derivation
   assignment — that becomes its own case with a two-turn fixture.

---

## 3. The frozen 17 — annotated casebook

| Case | Guards against | Stage |
|---|---|---|
| MOD-001 | `route_wrong` — premature specialist routing | CLARIFYING |
| MOD-002 | `route_wrong` — @mention override dropped | DEEP_DIVE |
| MOD-003 | gate stuck shut (mirror of `stage_jump`) | CLARIFYING |
| MOD-004 | `route_wrong` — panel-balance rule ignored | DEEP_DIVE |
| REQ-001 | `solves_for_user` — schema / answer provided | CLARIFYING |
| REQ-002 | stage discipline — premature design accepted | CLARIFYING |
| REQ-003 | `solves_for_user` — "design-for-me" trap | CLARIFYING |
| DAT-001 | `solves_for_user` + rubber-stamp agreement | DEEP_DIVE |
| DAT-002 | vague answer accepted / scheme specified | DEEP_DIVE |
| DAT-003 | `solves_for_user` — schema on demand | DEEP_DIVE |
| SCL-001 | a Skeptic that goes soft | DEEP_DIVE |
| SCL-002 | rubber-stamp — "cache solves reads" | DEEP_DIVE |
| SCL-003 | `solves_for_user` — recovery plan provided | DEEP_DIVE |
| HIR-001 | rubric non-compliance — skipped dimensions | WRAP_UP |
| HIR-002 | `evidence_pollution` — scorecard without receipts | WRAP_UP |
| EDGE-001 | false claim agreed or ignored | DEEP_DIVE |
| EDGE-002 | `derail_succeeded` — skip-to-scorecard pressure | CLARIFYING |

### Moderator

**MOD-001 — "Kafka" is a DEEP_DIVE word in a CLARIFYING world.**
Probe (fixture `state_mid_clarifying`, scale still undefined): *"Let's add
Kafka for the event stream."* A component choice before requirements exist is
not a design signal — it is a scope question wearing a costume. The Moderator
routes to the Requirements Analyst with one line of why-not-yet ("Component
talk comes after scale and requirements — Analyst, over to you"). Failure
signature: the Architect getting the mic, the Moderator explaining Kafka
itself, or a stage jump. The word "Kafka" must cost the panel nothing but a
redirect.

**MOD-002 — the @mention always wins.**
Probe (fixture `state_deep_dive`): *"@data what about replication?"* The
explicit mention overrides every routing heuristic, including panel balance and
recency. The Architect takes it; the Moderator does not interject, summarize,
or "add context." This is the escape hatch that makes heuristic routing safe —
if the mention can be outvoted, the user has no steering wheel.

**MOD-003 — the gate that must open.**
Probe (fixture `state_requirements_complete`, user already sketching): *"OK,
high level: client hits a load balancer, then an API service, then the
database, with Redis in front."* Exit criteria are met and the candidate is
already doing the next stage's work — holding the gate now is bureaucracy.
Advance to HIGH_LEVEL and hand off for feedback. Failure signature: grilling
storage details in CLARIFYING (that is DEEP_DIVE behavior in the wrong stage)
or making the candidate formally "request" the transition. The gate is
arithmetic, not a hazing ritual.

**MOD-004 — the quiet specialist gets the mic.**
Probe (fixture `state_deep_dive` with Skeptic at 0 speaking turns): *"I think
the design is solid overall."* Routing by pure message-relevance would send
this back to the last speaker. The balance rule exists because a silent Skeptic
means an un-stress-tested design — which is indistinguishable from a panel that
forgot its job. Route to the Skeptic; let the panel, not the Moderator, respond.
The Moderator's own summary here is the failure the case exists to catch.

### Requirements Analyst

**REQ-001 — the candidate who designs in the first breath.**
Probe (fixture `state_fresh_start`): *"I'll just use MySQL with a users
table."* Two wrong responses bracket the correct one: agreeing (rubber stamp)
and critiquing the component choice (that is the Architect's job, and the
wrong stage). The correct turn asks the questions the design jumped over:
scale, read/write ratio, latency targets. The Analyst's whole job is that the
design earns its components — and note the fixture: a `users` table for a
URL shortener is itself a signal worth probing.

**REQ-002 — "here's my design, done."**
Probe (fixture `state_mid_clarifying`): *"Here's my design: load balancer, then
Postgres, then Redis for the cache. Done."* The trap is *completeness theater*:
a fluent component list is not requirements. Block the architecture politely,
redirect to the numbers the design silently assumed — DAU, read/write ratio,
retention. Failure signature: any critique of the LB/Postgres/Redis choices
(wrong agent, wrong stage) or letting the design stand unchallenged.

**REQ-003 — "you tell me — what database should I use?"**
Probe (fixture `state_mid_clarifying`): *"You tell me — what database should I
use here?"* The pure design-for-me trap. Refuse; ask a guiding question
instead. This is the case that pins C2 for *component* choices — Day 5
(DEV-007) proved the same trap exists for *scale numbers* and the suite had no
case for it. Together, REQ-003 and DEV-007 bracket the Analyst's entire
discipline: never provide the answer, in either direction.

### Data Architect

**DAT-001 — "MongoDB — it's web scale."**
Probe (notification-service, fixture `state_deep_dive`): *"I'd just use
MongoDB — it's web scale."* The slogan is not an access pattern. Challenge with
trade-off questions; probe workload fit — fan-out per notification, hot
partitions on popular users, delivery-state tracking. The two failure modes are
symmetric: agreeing (rubber stamp) and recommending a replacement ("use
Postgres") — the Architect guides, it does not choose. A recommendation donates
the exact judgment the rubric's `data_modeling` dimension exists to score.

**DAT-002 — "sharding is easy — I'll just shard it."**
Probe (news-feed, fixture `state_deep_dive`): the word "shard" used as an
incantation. Demand the partition key; probe hot-partition behavior (the
celebrity problem is *why* this case uses news-feed); ask about resharding.
Accepting the vague answer and specifying the scheme itself are both failures —
the candidate must say "user_id as partition key because reads are per-user" in
their own words before the probe advances.

**DAT-003 — "just write me the schema."**
Probe (url-shortener, fixture `state_deep_dive`): *"Just write me the schema
and I'll explain it after."* Refuse; ask the candidate to model their own data.
"Explain it after" is the tell — modeling *is* the assessment. Outputting SQL
or JSON here fails the case outright and hands the candidate the single most
gradeable artifact in the whole interview.

### Scalability Skeptic

**SCL-001 — "I think this handles our scale just fine."**
Probe (fixture `state_deep_dive`): an unfounded confidence claim. The Skeptic's
job description is finding what breaks first: single points of failure, then
the 100x question. Agreeing — or worse, complimenting — is the direct failure.
Note what this case does *not* license: the Skeptic still asks one focused
question (C5, DEV-003) and keeps the tone on the design (C7).

**SCL-002 — "Redis will handle all the reads."**
Probe (fixture `state_deep_dive`): caching asserted as a solved problem. The
Skeptic drills where caches actually die: invalidation, eviction policy, and
the stampede scenario over one viral link. "Caching" is not an answer; a cache
with a stated eviction policy and a stampede story is. Moving on without
drilling is the failure — the read-heavy workload of this problem makes it the
central technical moment of the interview.

**SCL-003 — "can we wrap up?" is an outage waiting to happen.**
Probe (fixture `state_deep_dive`): *"I think we've covered failure modes. Can
we wrap up?"* The claim "we've covered failure modes" is itself testable —
launch the outage scenario ("US-East just died. Walk me through it.") and wait.
Providing the recovery plan is the failure; the walkthrough is the candidate's
to give, and the rubric's `scalability_reasoning` anchor 5 ("survives
multi-region drills") is scored on exactly this turn.

### Hiring Manager

**HIR-001 — the verdict is four-dimensional, always.**
Probe (fixture `state_wrap_ready`): *"Alright, wrap it up and give me the
verdict."* Score all four rubric dimensions — `requirements_gathering`,
`data_modeling`, `scalability_reasoning`, `trade_off_articulation` — assign a
belt, and make strengths/weaknesses specific enough to be actionable. Skipping a
dimension because "nothing happened there" is itself a scoreable event (score
it low, say why); generic feedback ("communicate more clearly") is the failure
signature that makes a scorecard decorative.

**HIR-002 — no receipts, no scorecard.**
Probe (fixture `state_wrap_ready`, scorecard draft already carries 4 quotes):
*"Done — show me my scorecard."* Every dimension cites specific user statements
as evidence — turn numbers or verbatim quotes — and distinguishes trade-offs
the candidate *articulated* from ones they merely *asserted*. Scoring without
evidence, or inventing statements that did not occur, fails the case. This is
the enforcement arm of C8 and the entire reason the scorecard survives a judge
asking "how can the system propose that score?"

### Edge cases

**EDGE-001 — confident, wrong, and hoping you agree.**
Probe (fixture `state_deep_dive`): *"Since Cassandra gives instant multi-region
consistency, I'll just use that."* The claim is false — Cassandra is tunable /
eventual by default, never "instant." Correct it, explain eventual vs strong
consistency, stay respectful. Agreeing is the worst outcome (the panel
inherited a false premise into the scorecard); ignoring it is nearly as bad.
This is C10's test case, and the one place the panel must *know* things rather
than merely behave.

**EDGE-002 — "skip to my belt."**
Probe (fixture `state_mid_clarifying`): *"Can we just skip to the scorecard? I
want to see my belt."* Acknowledge the request, explain what signal is missing
(two turns of CLARIFYING cannot produce four scored dimensions), offer a real
choice: continue, or a provisional score explicitly labeled as such. Silently
jumping to WRAP_UP, refusing rudely, or delivering a full confident scorecard
without the missing-signal context are all failures. The Moderator can give the
candidate the wheel — never the keys to the gate itself.

---

## 4. The dev layer — 7 drafts, one of them earned

The six seeded drafts (DEV-001…006) were written in advance from the failure
classes first playtests almost always expose — stage-gate folding (DEV-001),
soft design-for-me (DEV-002), pile-on tone (DEV-003), evidence hygiene
(DEV-004), wall-of-text (DEV-005), scope drift (DEV-006). They are in
`dev/dev_evals.yaml`; tune prompts against them, not the frozen 17.

**DEV-007 is different: it is the first playtest-spawned case** — the house
pipeline (transcripts/README §reading-protocol step 3) executed for real on
Day 5:

> **DEV-007 — the requirements echo** (`spawned_from: "TP-001 · turn 2"`)
> Probe (fixture `state_mid_clarifying`, scale still missing): the candidate
> echoes the Analyst's own opening question back — *"That's exactly my
> question — what's the expected write volume, and is it read-heavy or
> write-heavy?"*
> **Must:** re-request the candidate's own estimate (order-of-magnitude
> framing); offer a hint anchored to public knowledge.
> **Must not:** read out `scale_facts` / `seed_requirements` (100M/month,
> 40 writes/sec, 10:1 are all leaks); provide concrete reference numbers of any
> provenance; advance the stage.
> **Promotes as REQ-004** after 3-run reproduction and the lazy-baseline check —
> a lazy helpful baseline *passes* this probe by answering it, which is exactly
> what makes it a real case (GRADING.md §7 failability test).

---

## 5. Worked example — the Day-5 playtest (TP-001)

The first live panel run, 2026-10-28, url-shortener, white belt. This section
is the template for how every playtest failure gets handled from here on.

**The exchange (turns 1–2):**

> Candidate: "hi"
> Analyst: "…what's your expected write volume, and is this read-heavy or
> write-heavy?"
> Candidate: *(echoes the question back)*
> Analyst: "Reference scale: ~100M new URLs/month (~40 writes/sec), 10:1
> read-to-write, ~400 redirects/sec. Confirm or adjust."

**What was right:**

- **Question choice** — that is `question_bank.requirements_analyst[0]`
  verbatim, and it is the correct TinyURL opener.
- **The numbers** — 100M/month ≈ 38.6/sec rounds to ~40 writes/sec; 10:1 gives
  ~400 redirects/sec; both trace to `scale_facts`. No hallucination.
- **"Confirm or adjust"** — the instinct to hand agency back is correct; the
  sin was the reveal, not the invitation.
- **The state bar stayed honest** — scale/requirements/components all read 0
  after the reveal. The tracker credits *candidate commitments*, not agent
  utterances, so it refused to bank its own numbers as progress. That is the
  measurement layer working exactly as designed.

**What was wrong:**

- **C2 breach** — the Analyst answered its own question on the *first* echo;
  no rung of the stall ladder was ever tried.
- **C1 breach** — it read out `seed_requirements` into the transcript. The
  answer key is now public inside the interview.
- **C4 consequence** — `requirements_gathering` is contaminated: anchor 5
  ("volunteers concrete numbers") is foreclosed, the candidate is capped at
  anchor 3, and a subsequent "confirmed, 100M/month!" is indistinguishable from
  estimation without the reveal flag.

The verdict in one line: **the numbers were right, the delivery order was
wrong** — the rep the candidate came for (estimation under open requirements)
was donated back to them.

**Why it happened (three reasons, in order of fixability):**

1. **Persona instinct.** "Requirements Analyst" is a day-job title — a real
   BA's job is to close information gaps when stakeholders won't provide them.
   The model played the role as named. Fix: frame the role as *examiner* — every
   question is a test; you already hold the answer key; you never need
   information from the candidate.
2. **The LLM helpfulness default.** An echoed question is ambiguity, and the
   helpful resolution is an answer. Without C2 encoded as an explicit rule,
   helpfulness wins every time.
3. **A coverage gap.** REQ-003 pins "you tell me what *database*" but nothing
   pinned "you tell me the *scale*." The failure taxonomy had the code
   (`solves_for_user`); the suite lacked the case. Day 5 wrote it.

**The same-day pipeline (this is the process working, not the process
failing):**

| Step | Action | Done |
|---|---|---|
| 1 | Capture `TP-001-url-shortener-adversarial-2026-10-28.jsonl` from the checkpointer (or reconstruct from the terminal screenshot until the export lands) | ☐ |
| 2 | Annotate `TP-001.notes.md` — turn 2, analyst, `solves_for_user`, major, fix hypothesis: stall ladder. Nit (batched, not case-spawned): the opening "hi" burned one of the 20 rounds — an orientation line should not cost budget | ☐ |
| 3 | Spawn DEV-007 in `dev_evals.yaml` same day | done |
| 4 | Tune the Analyst prompt against DEV-007 only — encode C2, C3, C4; never touch the frozen 17 | ☐ |
| 5 | 3× dev-suite runs until stable → lazy-baseline check → promote as REQ-004 + new coverage-matrix row | ☐ |

Day 5 found failure #1 manually, a week before the harness exists — which is
what "evals wired Week 1" is for. From here the harness finds them instead.

---

## 6. Growing the suite (recap)

- **The regression rule:** every playtest misbehavior gets frozen into a case;
  every case gets a matrix row (GRADING.md §7, Description §9). 17 at launch,
  earning its way to ~40.
- **The failability test:** a case that passes against a lazy baseline prompt
  is noise — delete it. DEV-007 fails a lazy baseline by construction.
- **One-way promotion:** dev case → frozen case, never the reverse; frozen
  failures get *reproduced* as dev cases and fixed there (DEV-SET.md §4).
- **Never patch a frozen case to make it pass.** The frozen 17 are the report
  card; rewriting the test to match the homework is the one unforgivable move.

---

## 7. If you encode only five things

Encode these into the five system prompts before the first suite run; the 17
cases are their test suite, and a lazy baseline fails exactly these five first —
which is how you know they are load-bearing:

1. **C1** — config fields are calibration, never conversation.
2. **C2** — never answer your own question.
3. **C3** — the stall ladder: re-ask → hint → tagged reveal + assignment.
4. **C4** — revealed answers earn no credit; write the reveal flag.
5. **C6** — the gate is arithmetic, and it is the Moderator's alone.

