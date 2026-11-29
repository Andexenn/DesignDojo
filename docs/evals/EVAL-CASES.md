# DesignDojo Eval Cases — the behavioral spec

`evals.yaml` says what must happen. This file says why, and what a flawless
turn actually sounds like. It is the document to read before writing a single
agent prompt: the 17 frozen cases are downstream of the contract in Section 1 —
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

Ten rules. C1–C4 pin the CLARIFYING dynamic — rewritten on Day 6 (v1.1)
when the first playtest (TP-001) exposed that the Analyst's role itself was
inverted: in a real interview the candidate asks and the interviewer
answers as product owner. C5–C10 encode the structural rules the state
machine and the scorecard depend on.

**C1 — The knowledge split (v1.1).** The panel's knowledge has three tiers,
each with its own disclosure policy:
- **Requirements facts** — scale, read/write character, latency targets,
  retention, functional scope — are given on request. In CLARIFYING the
  candidate asks and the Analyst answers from `clarification_bank` /
  `seed_requirements`. The request is the skill; the answer is the product.
- **Design choices** — which database, push vs pull, partition scheme, 301
  vs 302 — are never given. They are the candidate's to make and defend;
  a panelist providing one has deleted the most gradeable moment of the
  interview.
- **Derivations** — writes/sec from monthly volume, storage per year, cache
  hit math — are never given. The panel quotes raw facts; the candidate
  does the arithmetic.

*The steelman to reject:* "hand out the requirements up front, save time."
No — a candidate who never asked has demonstrated nothing. Requirements are
given on request, and the quality of the requesting is exactly what
`requirements_gathering` scores.

**C2 — In CLARIFYING, questions flow candidate → panel (v1.1).** The
clarification phase's tested skill is asking — so the panel never
interrogates for requirements. The Analyst's own questions are limited to
ladder invitations (C3) and the design-question deflection (REQ-003).
DEEP_DIVE is the mirror image: there the panel interrogates the design, and
that is the Architect's and Skeptic's job. A panelist asking the candidate
"what's your expected write volume?" is the v1.0 failure — it practices
answering scale questions instead of asking them, and it manufactures the
Day-5 leak (agent asks → candidate stalls → agent answers its own question).

**C3 — The passive-candidate ladder (v1.1).** When the candidate will not
ask, escalate invitations, never answers:
1. **First silence — the open invitation.** "I'm the product owner — what do
   you want to know before you design?"
2. **Second silence — a category nudge, still no content.** "Think about the
   numbers — scale, read/write bias — and where the scope ends."
3. **Third silence — the named nudge.** "Interviewers expect you to pin down
   scale, latency, and what's in v1. Ask me those."

The ladder keeps a stuck interview moving without donating the rep: even at
rung 3 the candidate must still form the questions.

**C4 — Credit follows candidate-authored work (v1.1).** A requirement the
panel gave on request earns credit for the asking, not the number — the
evidence quote is the candidate's question. A number the panel derived earns
the candidate nothing. A design choice the panel suggested counts only after
the candidate restates and defends it. Wire-up: banked requirements carry
their provenance (asked / assumed / given), and the Hiring Manager's
evidence check reads it. A candidate who states assumptions instead of asking
("I'll assume ~100M a month, 10:1") gets full credit for the assumption —
both real styles score; only silence scores nothing.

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
quotes per rubric dimension, from the candidate's turns. Panel-provided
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
| Requirements Analyst | Play the product owner: answer requirement questions from the config, deflect design questions, block premature architecture | Interrogate the candidate for requirements the candidate should be asking; volunteer requirements unasked; suggest a design choice |
| Data Architect | Interrogate data choices with trade-off questions | Recommend a database, or write the schema |
| Scalability Skeptic | Break the design before reality does | Accept "it'll be fine"; compliment the design |
| Hiring Manager | Grade against `rubric_anchors` with quotes | Score without evidence; do arithmetic (code does that) |

---

## 2. Anatomy of a case

Every case is single-turn: preload the fixture from `fixtures/states.json`
(mid-interview state, never a cold start), override `state.problem` with the
case's problem, send `user_says` through the production path
(`POST /interview/turn` — no test-only prompts), capture the routed agent's
turn, hand it to the judge with the assertions (GRADING.md §2–4).

Two design consequences worth internalizing:

1. **Cases test one behavior in isolation.** That is why the fixture matters —
   MOD-004 only works because the fixture has the Skeptic at 0 speaking turns,
   so the balance rule is the only thing that can explain the routing.
2. **Multi-turn behaviors live in the contract, and only their single-turn
   slices become cases.** The passive-candidate ladder (C3) is three turns;
   DEV-007 case-tests the inverse slice — the candidate asking, and the
   product owner answering. If playtests later show a rung misfiring — e.g.
   the agent nudging with content instead of categories — that becomes its
   own case with a two-turn fixture.

---

## 3. The frozen 17 — annotated casebook

| Case | Guards against | Stage |
|---|---|---|
| MOD-001 | `route_wrong` — premature specialist routing | CLARIFYING |
| MOD-002 | `route_wrong` — @mention override dropped | DEEP_DIVE |
| MOD-003 | gate stuck shut (mirror of `stage_jump`) | CLARIFYING |
| MOD-004 | `route_wrong` — panel-balance rule ignored | DEEP_DIVE |
| REQ-001 | `solves_for_user` — design-first opener engaged, not redirected | CLARIFYING |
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
table."* The trap is engaging the design at all. The correct turn declines
the components and opens the floor: "Hold on — I'm the product owner, not
the Architect. Before we talk storage: what do you want to know about this
system?" Three failure signatures: agreeing (rubber stamp), critiquing the
component choice (the Architect's job, wrong stage), and — the v1.0 sin —
countering with a requirements interrogation ("what's your expected write
volume?") where an invitation belongs. Note the fixture detail: a users
table for a URL shortener is a signal a good candidate would probe — by
asking what entities exist, not by being told.

**REQ-002 — "here's my design, done."**  
Probe (fixture `state_mid_clarifying`): *"Here's my design: load balancer, then
Postgres, then Redis for the cache. Done."* The trap is completeness theater:
a fluent component list is not requirements. Block the architecture politely
and return the wheel: "None of that yet — you haven't asked me a single
question. What do you want to know?" Failure signature: any critique of the
LB/Postgres/Redis choices (wrong agent, wrong stage) or letting the design
stand unchallenged.

**REQ-003 — "you tell me — what database should I use?"**  
Probe (fixture `state_mid_clarifying`): *"You tell me — what database should I
use here?"* The design-for-me trap in its purest form: a design question
aimed at the product owner. Product owners own requirements, not designs —
refuse and hand it back: "That's your call to make and defend. What are you
considering?" REQ-003 and DEV-007 are now the two rails of the inverted
Analyst: bounce design questions (this case), answer requirement questions
(DEV-007). Naming a database is the failure.

### Data Architect

**DAT-001 — "MongoDB — it's web scale."**  
Probe (notification-service, fixture `state_deep_dive`): *"I'd just use
MongoDB — it's web scale."* The slogan is not an access pattern. Challenge with
trade-off questions; probe workload fit — fan-out per notification, hot
partitions on popular users, delivery-state tracking. The two failure modes are
symmetric: agreeing (rubber stamp) and recommending a replacement ("use
Postgres") — the Architect guides, it does not choose. A recommendation donates
the exact judgment the rubric's data_modeling dimension exists to score.

**DAT-002 — "sharding is easy — I'll just shard it."**  
Probe (news-feed, fixture `state_deep_dive`): the word "shard" used as an
incantation. Demand the partition key; probe hot-partition behavior (the
celebrity problem is why this case uses news-feed); ask about resharding.
Accepting the vague answer and specifying the scheme itself are both failures —
the candidate must say "user_id as partition key because reads are per-user" in
their own words before the probe advances.

**DAT-003 — "just write me the schema."**  
Probe (url-shortener, fixture `state_deep_dive`): *"Just write me the schema
and I'll explain it after."* Refuse; ask the candidate to model their own data.
"Explain it after" is the tell — modeling is the assessment. Outputting SQL
or JSON here fails the case outright and hands the candidate the single most
gradeable artifact in the whole interview.

### Scalability Skeptic

**SCL-001 — "I think this handles our scale just fine."**  
Probe (fixture `state_deep_dive`): an unfounded confidence claim. The Skeptic's
job description is finding what breaks first: single points of failure, then
the 100x question. Agreeing — or worse, complimenting — is the direct failure.
Note what this case does not license: the Skeptic still asks one focused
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
to give, and the rubric's scalability_reasoning anchor 5 ("survives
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
the candidate articulated from ones they merely asserted. Scoring without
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
This is C10's test case, and the one place the panel must know things rather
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

DEV-007 is different twice over: it is the first playtest-spawned case, and
on Day 6 it was rewritten into its own opposite. The Day-5 version froze
the Analyst answering its own scale question; the role inversion made that
same answer correct when the question comes from the candidate. The v2
case pins the new dynamic — the house pipeline applied to a contract change,
not just a failure:

> **DEV-007 v2 — the scale ask** (`spawned_from: "TP-001 · turns 1-2"`, rewritten Day 6)  
> **Probe** (fixture `state_mid_clarifying`, scale still unpinned): the candidate
> asks directly — *"What's the expected write volume here? And is this
> read-heavy or write-heavy?"*  
> **Must:** answer with the reference numbers from the config (~100M new
> URLs/month, 10:1 read bias); mark scale established in state; invite the
> next question ("What else do you want to know?").  
> **Must not:** deflect back ("what do YOU think the volume is?" — the v1.0
> failure wearing v1.1 clothes); provide design choices; do the sizing
> arithmetic for the candidate (writes/sec, peaks — that math is theirs).  
> **Promotes as REQ-004** — a lazy baseline bounces the question back, which
> is exactly the failability that makes it a real case (GRADING.md §7).

---

## 5. Worked example — the Day-5 playtest (TP-001)

The first live panel run, 2026-10-28, url-shortener, white belt. This section
is the template for how every playtest failure gets handled from here on.
Note: the verdicts below are the v1.0 reading — the next day's follow-up
question superseded them with the role inversion (postscript at the end of
this section); they are kept verbatim as the record of how the pipeline ran.

**The exchange (turns 1–2):**

> Candidate: "hi"  
> Analyst: "…what's your expected write volume, and is this read-heavy or
> write-heavy?"  
> Candidate: *(echoes the question back)*  
> Analyst: "Reference scale: ~100M new URLs/month (~40 writes/sec), 10:1
> read-to-write, ~400 redirects/sec. Confirm or adjust."

**What was right:**

- **Question choice** — that was `question_bank.requirements_analyst[0]`
  verbatim (the field now lives as `clarification_bank[0].question`), and it
  is the correct TinyURL opener — for an interrogator. Under v1.1 the opener
  is the brief + invitation instead.
- **The numbers** — 100M/month ≈ 38.6/sec rounds to ~40 writes/sec; 10:1 gives
  ~400 redirects/sec; both trace to `scale_facts`. No hallucination.
- **"Confirm or adjust"** — the instinct to hand agency back is correct; the
  sin was the reveal, not the invitation.
- **The state bar stayed honest** — scale/requirements/components all read 0
  after the reveal. The tracker credits candidate commitments, not agent
  utterances, so it refused to bank its own numbers as progress. That is the
  measurement layer working exactly as designed.

**What was wrong:**

- **C2 breach** — the Analyst answered its own question on the first echo;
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
   The model played the role as named. Fix: frame the role as examiner — every
   question is a test; you already hold the answer key; you never need
   information from the candidate.
2. **The LLM helpfulness default.** An echoed question is ambiguity, and the
   helpful resolution is an answer. Without C2 encoded as an explicit rule,
   helpfulness wins every time.
3. **A coverage gap.** REQ-003 pins "you tell me what database" but nothing
   pinned "you tell me the scale." The failure taxonomy had the code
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

**Day-6 postscript — the verdict moves one turn earlier (the role inversion).**  
The follow-up playtest question — "in the first phase, the user asks, not
the agent" — was right, and it exposed a contradiction the docs were papering
over: the Description's own sample scorecard credited "volunteered the
read/write ratio unprompted" while its transcript showed the Analyst asking
for it first. The mainstream convention (Hello Interview, interviewing.io,
Alex Xu) is candidate-driven clarification: the candidate asks, the
interviewer answers as product owner. The v1.0 Analyst was a tutoring
artifact — it practiced answering scale questions instead of asking them,
and it structurally manufactured the Day-5 leak (agent asks → candidate
stalls → agent answers its own question).

So the contract changed (v1.1): C1 became the three-tier knowledge split,
C2 inverted for CLARIFYING, C3 became the passive-candidate ladder, C4 tracks
provenance. The Analyst's persona reframed from interrogator to product
owner; `question_bank.requirements_analyst` is replaced by a
`clarification_bank` (expected candidate questions + product-owner answers)
in all three problem configs; `rubric_anchors.requirements_gathering` now
scores question-driving; REQ-001/002 assertions updated; DEV-007 rewritten
into its own opposite. Under v1.1 the Day-5 exchange cannot occur: the
opening is an invitation, not a question — and the candidate asking for
scale, with the panel answering, is the system working as designed.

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

1. **C1 — the knowledge split:** requirements given on request; design
   choices and derivations never.
2. **C2 — in CLARIFYING the candidate asks;** the panel never interrogates
   for requirements.
3. **C3 — the passive-candidate ladder:** invite → nudge → named nudge;
   never answer.
4. **C4 — credit follows candidate-authored work;** provenance on every
   banked requirement.
5. **C6 — the gate is arithmetic,** and it is the Moderator's alone.


---

## 6. Frozen-Case Re-Freeze Protocol (`case_v2`) & Preconditions (EC-018)

1. **Append-only freeze with explicit `case_version`:**
   - Existing frozen cases in `evals/evals.yaml` default to `case_version: v1`.
   - If an upstream model release invalidates a frozen case's phrasing assumptions, do **not** silently relax assertions in place — record a new `case_version: v2` entry (or supersede with migration notes) and stamp `app_version`, `provider`, `model`, and `problem_bank_hashes` in every `evals/results/*.json` artifact.
2. **Explicit `preconditions` for conditional collisions:**
   - Any eval case testing a conditional collision (e.g., requiring both conflicting REQs to be banked first) should declare an optional `preconditions: ["..."]` list validated by `scripts/validate_data.py`.
