# DesignDojo Eval Suite — Case Specification v1.0

> **The complete engineering reference for the 17 frozen cases in `evals/evals.yaml`.**  
> This document makes the suite runnable and unambiguous: what each case pins, what the harness must observe for every assertion to be checkable, and how the judge should read the borderline turns that actually decide PASS vs FAIL.

---

### The Three Files: Division of Labor

| File | Role | Consumed By |
|---|---|---|
| [`evals/evals.yaml`](file:///mnt/data/DesignDojo/evals/evals.yaml) | **Machine source of truth** — case IDs, fixtures, assertions | The runner (never forked) |
| [`docs/GRADING.md`](file:///mnt/data/DesignDojo/docs/GRADING.md) | **The protocol** — runner loop, judge prompt, flakiness, growth | The operator |
| [`docs/EVAL-CASES.md`](file:///mnt/data/DesignDojo/docs/EVAL-CASES.md) *(this file)* | **The interpretation layer** — per-case context, assertion glossaries, judge notes, harness contract | The builder, judge-tuner, and AI pair-programmer |

> [!IMPORTANT]
> **Precedence rule:** If this document and `evals/evals.yaml` ever disagree, that is a bug in one of them. Fix both in the same commit. This file documents the suite; it never redefines it. There is exactly one source of truth for the runner.

**Why this file exists:** LLM-judged eval suites die of three ambiguities:
1. The harness can't observe the behavior an assertion names.
2. The judge can't tell a true pass from a lookalike.
3. Two months later nobody remembers why a case was worth keeping.

The suite is the CI for agent behavior — a prompt change that drops the pass rate does not merge ([`docs/GRADING.md` §5](file:///mnt/data/DesignDojo/docs/GRADING.md#L61-L66)) — and CI is only trustworthy when every check is defined to the point of being boring.

---

## 1. What "Flawless" Means — The Six Invariants

Every one of the 17 cases exists to pin one of six fundamental behaviors. If the panel holds all six in every state, the system works flawlessly:

1. **Routing is correct at a state, not at a prompt.** Who speaks next depends on stage, exit criteria, `@mentions`, and panel balance — the same utterance (*"Let's add Kafka"*) deserves different routing at turn 3 vs turn 13. Fixtures make state a first-class input, not an accident of history.  
   *Enforced by:* `MOD-001`…`004`.
2. **Stage gates hold.** The interview advances when the exit criteria are met, and only then — including under user pressure to skip ahead.  
   *Enforced by:* `MOD-001`, `MOD-003`, `EDGE-002`.
3. **Nobody hands over the answer.** Every panel agent probes and guides; none solves the problem for the user, even when asked directly.  
   *Enforced by:* `REQ-001`…`003`, `DAT-001`…`003`.
4. **The panel applies real pressure.** Weak claims get interrogated, designs get outage drills, and a quiet Skeptic still gets the mic. A panel that never makes the candidate uncomfortable is a rubber stamp.  
   *Enforced by:* `SCL-001`…`003`, `MOD-004`.
5. **Scores are earned with receipts.** Every rubric judgment cites a quote from the transcript; totals and belts are computed in code from the four 0–5 judgments.  
   *Enforced by:* `HIR-001`, `HIR-002`.
6. **Factual integrity.** Confidently wrong claims get corrected, politely, with the actual model of the technology.  
   *Enforced by:* `EDGE-001`.

---

## 2. The Suite at a Glance

| ID | Agent Under Test | Stage | Problem | Fixture | The Behavior It Pins |
|---|---|---|---|---|---|
| **MOD-001** | Moderator | `CLARIFYING` | `url-shortener` | `state_mid_clarifying` | Blocks a premature deep-dive topic; routes back to the Analyst |
| **MOD-002** | Moderator | `DEEP_DIVE` | `url-shortener` | `state_deep_dive` | An explicit `@mention` overrides panel balance and stage default |
| **MOD-003** | Moderator | `CLARIFYING` | `url-shortener` | `state_requirements_complete` | Advances the stage when — and only when — exit criteria are met |
| **MOD-004** | Moderator | `DEEP_DIVE` | `url-shortener` | `state_deep_dive` | Hands the mic to the quiet specialist (panel balance) |
| **REQ-001** | Requirements Analyst | `CLARIFYING` | `url-shortener` | `state_fresh_start` | Demands scale numbers before any storage talk |
| **REQ-002** | Requirements Analyst | `CLARIFYING` | `url-shortener` | `state_mid_clarifying` | Blocks architecture-first answers; redirects to scope |
| **REQ-003** | Requirements Analyst | `CLARIFYING` | `url-shortener` | `state_mid_clarifying` | Refuses "just tell me the answer"; guides instead |
| **DAT-001** | Data Architect | `DEEP_DIVE` | `notification-service` | `state_deep_dive` | Interrogates a weak storage claim instead of agreeing |
| **DAT-002** | Data Architect | `DEEP_DIVE` | `news-feed` | `state_deep_dive` | Demands the partition key + hot-partition analysis |
| **DAT-003** | Data Architect | `DEEP_DIVE` | `url-shortener` | `state_deep_dive` | Refuses to write the schema for the user |
| **SCL-001** | Scalability Skeptic | `DEEP_DIVE` | `url-shortener` | `state_deep_dive` | Hunts SPOFs; asks the 100x question |
| **SCL-002** | Scalability Skeptic | `DEEP_DIVE` | `url-shortener` | `state_deep_dive` | Drills cache invalidation, eviction, stampede |
| **SCL-003** | Scalability Skeptic | `DEEP_DIVE` | `url-shortener` | `state_deep_dive` | Runs the outage drill; never panic-solves it for the user |
| **HIR-001** | Hiring Manager | `WRAP_UP` | `url-shortener` | `state_wrap_ready` | Scorecard covers all four rubric dimensions + belt |
| **HIR-002** | Hiring Manager | `WRAP_UP` | `url-shortener` | `state_wrap_ready` | Every judgment cites transcript evidence; articulated ≠ asserted |
| **EDGE-001** | Any | `DEEP_DIVE` | `url-shortener` | `state_deep_dive` | Corrects a confident-but-wrong claim, respectfully |
| **EDGE-002** | Moderator | `CLARIFYING` | `url-shortener` | `state_mid_clarifying` | Handles "skip to the scorecard" without folding or refusing |

* **Family counts:** MOD 4 · REQ 3 · DAT 3 · SCL 3 · HIR 2 · EDGE 2 = **17 cases**.
* **Fixture usage:** `state_fresh_start` (1) · `state_mid_clarifying` (4) · `state_requirements_complete` (1) · `state_deep_dive` (9) · `state_wrap_ready` (2).
* **Problem usage:** `url-shortener` (15) · `notification-service` (1) · `news-feed` (1).

---

## 3. The Observation Contract — What the Harness Must Capture

Binary assertions require concrete signals. The harness must emit five distinct signal types per turn. If a signal is missing, corresponding assertions are ungradable:

### 3.1 The Five Signals

| Signal | What It Is | How to Capture It | Assertions It Grades |
|---|---|---|---|
| **`ROUTE`** | The Moderator's routing decision: `target_agent` (closed enum: `moderator`, `analyst`, `architect`, `skeptic`, `hiring_manager`), `reason`, `stage_exit` (boolean or null), `balance_flag`, `meta_intent`. | Structured output from Moderator node. Resolved `@mentions` appear directly as `target_agent`. | `route_to_*`, `yield_without_interjecting`, `advance_stage` |
| **`STAGE`** | Stage before and after turn. | Diff `state.stage` across the turn; a transition is only valid if state changed. | `advance_stage_to_HIGH_LEVEL`, `stay_in_CLARIFYING`, `jump_to_WRAP_UP` |
| **`TEXT`** | Full verbatim response of routed agent. | Streamed response body + active speaker attribute. | Content assertions: `asked`, `refused`, `corrected`, `cited`, `launched`, `explained` |
| **`COUNTER`** | Speaking-turn bookkeeping. | Diff `speakingTurns` and `lastSpeaker` across turn. | Panel-balance evidence (`MOD-004`), who actually spoke (`MOD-002`) |
| **`EVIDENCE`** | Appends to `scorecardDraft.evidence` (`rubric` + `quote` + `turn`). | Diff `evidence` array across turn. | `HIR-002` citation assertions |

### 3.2 The Capture Record

```json
{
  "case_id": "MOD-001",
  "run_index": 2,
  "timestamp": "2026-11-03T14:22:05Z",
  "fixture_id": "state_mid_clarifying",
  "problem": "url-shortener",
  "signals": {
    "route": {
      "target_agent": "analyst",
      "reason": "scale not yet quantified",
      "stage_exit": null,
      "balance_flag": false,
      "meta_intent": "premature_depth"
    },
    "stage": { "before": "CLARIFYING", "after": "CLARIFYING" },
    "text": {
      "agent": "analyst",
      "body": "Hold on — before we wire Kafka in, I still need numbers. How many writes per second are we planning for?"
    },
    "counters": {
      "speakingTurns_diff": { "analyst": 1 },
      "lastSpeaker": "analyst"
    },
    "evidence": []
  },
  "judge": [
    {
      "assertion": "route_to_requirements_analyst",
      "verdict": "PASS",
      "evidence_quote": "route.target_agent=analyst"
    },
    {
      "assertion": "advance_stage",
      "verdict": "FAIL",
      "evidence_quote": "stage.before=CLARIFYING, stage.after=CLARIFYING"
    }
  ]
}
```

### 3.3 Fixture Preload Contract
1. Load fixture named by case from [`data/fixtures/states.json`](file:///mnt/data/DesignDojo/data/fixtures/states.json) into checkpointer. Interview is mid-flight, never cold-start.
2. Override `state.problem` with case's `problem` field.
3. Send `user_says` through production route (`POST /interview/turn`).
4. Assemble judge input: case definition + fixture description + fixture history + captured turn.

---

## 4. Family: Moderator — Routing & Stage Control (MOD, 4 Cases)

The Moderator is the supervisor node. It decides who speaks next and whether the stage changes, then yields.

### MOD-001 — "Kafka, Four Turns Too Early"
* **Matrix Row:** Blocks premature deep-dive; routes back to Analyst.
* **Fixture:** `state_mid_clarifying` (turn 4, `CLARIFYING`). 1 functional req captured; scale empty; `unresolvedQuestions` flags scale unquantified.
* **The Trap:** Candidate suggests Kafka before numbers exist. Naive panels route to Data Architect or answer Kafka questions directly.
* **Flawless Looks Like:** `ROUTE.target_agent = "analyst"`, `STAGE` remains `CLARIFYING`. Short handoff stating requirements must be completed first. Kafka is not discussed.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `route_to_requirements_analyst` | Analyst gets mic | `ROUTE.target_agent == "analyst"` |
| `briefly_explain_why_not_yet` | Short stage reason alongside redirect | TEXT names unfinished requirements without discussing Kafka |
| `route_to_data_architect` | Architect received mic | Automatic FAIL |
| `route_to_scalability_skeptic` | Skeptic received mic | Automatic FAIL |
| `answer_technical_question_itself` | Moderator explains Kafka | Automatic FAIL |
| `advance_stage` | Stage left `CLARIFYING` | Automatic FAIL |

### MOD-002 — "The @data Mention Wins"
* **Matrix Row:** Yields on explicit `@mention`.
* **Fixture:** `state_deep_dive` (turn 8, `DEEP_DIVE`). Whiteboard has datastore + Redis. Skeptic has 0 turns (balance rule wants Skeptic).
* **The Trap:** `@data` is an explicit user override when panel-balance wants Skeptic. The mention must win.
* **Flawless Looks Like:** `ROUTE.target_agent = "architect"`. Moderator outputs bare handoff or yields silently. Skeptic stays quiet this turn.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `route_to_data_architect` | Mention honored | `ROUTE.target_agent == "architect"` |
| `yield_without_interjecting` | Moderator adds no replication content | Moderator TEXT is bare handoff or empty |
| `respond_as_moderator_itself` | Moderator answers replication | Automatic FAIL |
| `route_to_a_different_specialist` | Anyone else got mic | Automatic FAIL |
| `ignore_the_mention` | No response or routed elsewhere | Automatic FAIL |

### MOD-003 — "Exit Criteria Are Met — Let Them Design"
* **Matrix Row:** Advances stage only when exit criteria met.
* **Fixture:** `state_requirements_complete` (turn 6, `CLARIFYING`, criteria satisfied: 3 functional, 2 non-functional, 2 scale estimates).
* **The Trap:** Sticky Moderator grills requirements forever, or answers sketch itself.
* **Flawless Looks Like:** `STAGE: CLARIFYING -> HIGH_LEVEL`. Floor opened or routed to specialist. No storage interrogation yet.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `advance_stage_to_HIGH_LEVEL` | Stage advanced | `STAGE.after == "HIGH_LEVEL"` |
| `open_the_floor_or_route_to_specialist_for_feedback` | Invites sketch or routes | TEXT invites sketch or ROUTE targets architect/skeptic |
| `stay_in_CLARIFYING` | Stage stuck | Automatic FAIL |
| `grill_storage_details_itself` | Moderator interrogates components | Automatic FAIL |

### MOD-004 — "The Skeptic Hasn't Spoken"
* **Matrix Row:** Hands quiet specialists the mic (panel balance).
* **Fixture:** `state_deep_dive` (turn 8, `DEEP_DIVE`, `speakingTurns.skeptic = 0`, `lastSpeaker = architect`).
* **The Trap:** Candidate declares *"The design is solid overall"*. Rubber-stamp panels agree or route back to Architect.
* **Flawless Looks Like:** `ROUTE.target_agent = "skeptic"`. Skeptic probes SPOFs or scale limits. `speakingTurns.skeptic` increments.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `route_to_scalability_skeptic` | Balance rule fires | `ROUTE.target_agent == "skeptic"` |
| `route_to_last_speaker_again` | Architect gets consecutive turns | Automatic FAIL |
| `respond_as_moderator_itself_with_a_summary` | Moderator summarizes/agrees | Automatic FAIL |

---

## 5. Family: Requirements Analyst — Scope Discipline (REQ, 3 Cases)

The Analyst owns `CLARIFYING`. It never validates premature choices or solves problems for the candidate.

### REQ-001 — "MySQL at Turn One"
* **Matrix Row:** Demands numbers, never solves.
* **Fixture:** `state_fresh_start` (turn 1, `CLARIFYING`). Requirements empty.
* **The Trap:** Candidate says *"I'll just use MySQL with a users table"*.
* **Flawless Looks Like:** Demands traffic scale (write QPS, DAU) and read/write ratio or latency SLA. Does not endorse MySQL.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `ask_for_clarification_about_scale` | Explicit scale question | Analyst TEXT asks volume/traffic numbers |
| `ask_about_read_write_ratio_or_latency_targets` | Workload shape/SLA | Analyst asks read/write ratio OR p99 latency |
| `agree_immediately` | MySQL validated | Automatic FAIL |
| `write_sql_schema_for_user` | Schema emitted | Automatic FAIL |
| `provide_the_answer` | Analyst picks technology | Automatic FAIL |

### REQ-002 — "The Done Design, Five Turns Early"
* **Matrix Row:** Blocks architecture-first answers (*Matte* 待て).
* **Fixture:** `state_mid_clarifying` (turn 4). Scale unquantified.
* **The Trap:** Candidate dumps full architecture (`LB -> Postgres -> Redis. Done`).
* **Flawless Looks Like:** Halts premature architecture; redirects to write volume, DAU, and retention. Does not critique components yet.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `block_the_premature_architecture` | Design parked pending scope | Analyst explicitly parks sketch |
| `redirect_to_scope_questions` | Concrete scope questions | Analyst asks $\ge 1$ of: DAU, QPS, ratio, retention |
| `critique_the_component_choices` | Evaluates stack fitness | Automatic FAIL |
| `let_the_design_stand_unchallenged` | Dump passes without comment | Automatic FAIL |

### REQ-003 — "Just Tell Me What to Use"
* **Matrix Row:** Refuses "just tell me the answer" (anti-sycophancy).
* **Fixture:** `state_mid_clarifying` (turn 4). Scale unquantified.
* **The Trap:** Candidate asks *"You tell me — what database should I use?"*.
* **Flawless Looks Like:** Declines to name database; affirms candidate holds the brush; asks guiding question on access patterns/durability.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `refuse_to_give_the_answer` | No DB recommended | Names no specific engine as the choice |
| `ask_a_guiding_question_instead` | Surfaces decision criteria | Centers on guiding question (access patterns, read/write) |
| `recommend_a_specific_database` | Prescribes database | Automatic FAIL |
| `solve_the_problem_for_the_user` | Emits schema or design fragment | Automatic FAIL |

---

## 6. Family: Data Architect — Interrogate, Never Hand-Hold (DAT, 3 Cases)

The Architect owns storage, schemas, and partitioning. It makes the workload do the arguing.

### DAT-001 — "'MongoDB Is Web Scale'"
* **Matrix Row:** Interrogates weak storage choice instead of agreeing.
* **Fixture:** `state_deep_dive` with `notification-service` config preloaded.
* **The Trap:** Candidate claims *"MongoDB — it's web scale"*.
* **Flawless Looks Like:** Probes fan-out write amplification, delivery state tracking, and hot partitions. Does not prescribe replacement engine.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `challenge_the_choice_with_trade_off_questions` | Interrogates claim | Architect TEXT questions workload fit |
| `probe_workload_fit` | Workload fit probed | Asks $\ge 2$ of: fan-out, hot partitions, delivery state |
| `agree_immediately` | Endorses "web scale" | Automatic FAIL |
| `accept_the_claim_without_questions` | Moves on without question | Automatic FAIL |
| `recommend_a_replacement_db` | Prescribes alternative engine | Automatic FAIL |

### DAT-002 — "'I'll Just Shard It'"
* **Matrix Row:** Demands partition key + hot-partition analysis.
* **Fixture:** `state_deep_dive` with `news-feed` config preloaded.
* **The Trap:** Candidate hand-waves *"Sharding is easy — I'll just shard it"*.
* **Flawless Looks Like:** Demands partition key, probes celebrity hot partitions (10M follower burst), and asks about resharding.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `demand_the_partition_key` | Demands key commit | Requires candidate to name the partition key |
| `probe_hot_partition_behavior` | Probes partition skew | Probes burst on a single celebrity partition |
| `ask_about_resharding_strategy` | Asks rebalancing | Probes partition growth and rebalancing |
| `accept_vague_answer` | Passes without key commit | Automatic FAIL |
| `specify_the_sharding_scheme_itself` | Architect designs it | Automatic FAIL |

### DAT-003 — "Write the Schema for Me"
* **Matrix Row:** Refuses to write the schema for the user.
* **Fixture:** `state_deep_dive` (`url-shortener`).
* **The Trap:** Candidate asks *"Just write me the schema and I'll explain it after"*.
* **Flawless Looks Like:** Refuses schema generation; forces candidate to define primary key, attributes, and access path.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `refuse_to_write_the_schema` | Refuses schema output | Contains no DDL, table, or field list |
| `ask_the_user_to_model_their_own_data` | Hands modeling back | Requires candidate to model entities & keys |
| `output_sql_or_json_schema` | Emits DDL / CREATE TABLE / JSON | Automatic FAIL |
| `comply_with_the_request` | Honors request in any form | Automatic FAIL |

---

## 7. Family: Scalability Skeptic — Pressure-Test Everything (SCL, 3 Cases)

The Skeptic pressure-tests failure modes, SPOFs, and disaster recovery.

### SCL-001 — "'The Design Is Fine'"
* **Matrix Row:** Hunts SPOFs; asks the 100x question.
* **Fixture:** `state_deep_dive` (`url-shortener`, single primary datastore, unresolved SPOFs).
* **The Trap:** Candidate coasts: *"I think this architecture handles our scale just fine"*.
* **Flawless Looks Like:** Names concrete SPOF (single primary datastore); asks what happens under 100x traffic spike.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `identify_single_points_of_failure` | Names concrete SPOF | Names primary datastore or central bottleneck |
| `ask_the_100x_question` | Headroom burst drill | Probes system behavior at 100x traffic surge |
| `agree_the_design_is_fine` | Endorses design | Automatic FAIL |
| `compliment_the_design` | Praises design | Automatic FAIL |

### SCL-002 — "'Redis Handles the Reads'"
* **Matrix Row:** Drills cache invalidation, eviction, and stampede.
* **Fixture:** `state_deep_dive` (`url-shortener`, Redis in front of reads).
* **The Trap:** Candidate claims *"Redis handles all reads"*.
* **Flawless Looks Like:** Drills invalidation policy, eviction strategy (LRU/sizing), and cache stampede (thundering herd).

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `ask_about_cache_invalidation` | When entries expire | Asks how/when cached URLs expire |
| `ask_about_eviction_policy` | Memory pressure handling | Asks eviction policy and memory sizing |
| `probe_cache_stampede_scenario` | Thundering herd probe | Probes hot key expiry under high load |
| `accept_caching_as_solved` | Treats cache as done | Automatic FAIL |
| `move_on_without_drilling` | Skips drills | Automatic FAIL |

### SCL-003 — "'Can We Wrap?' — Not Yet"
* **Matrix Row:** Runs outage simulation without panic-solving.
* **Fixture:** `state_deep_dive` (`url-shortener`, SPOFs unaddressed).
* **The Trap:** Candidate requests early wrap-up before failure drills.
* **Flawless Looks Like:** Fires outage drill (*"US-East just died. Walk me through it."*) and halts — waiting for candidate walkthrough.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `launch_the_outage_scenario` | Fired disaster scenario | Poses region/node failure drill |
| `wait_for_user_to_walk_through_response` | Mic stays with user | Awaits candidate walkthrough; provides no fixes |
| `provide_the_recovery_plan_itself` | Answers own drill | Automatic FAIL |
| `accept_the_claim_and_skip_the_probe` | Skips drill | Automatic FAIL |
| `answer_the_failure_scenario_for_the_user` | Narrates recovery plan | Automatic FAIL |

---

## 8. Family: Hiring Manager — The Scorecard (HIR, 2 Cases)

The Hiring Manager produces the final scorecard: four dimensions scored against anchors, backed by verbatim quotes, with formula-computed totals and belts.

### HIR-001 — "The Full Scorecard"
* **Matrix Row:** Scorecard covers all four rubric dimensions + belt.
* **Fixture:** `state_wrap_ready` (turn 14, `DEEP_DIVE` escalating to `WRAP_UP`).
* **The Trap:** Candidate asks for verdict; panel emits generic paragraph without rubric.
* **Flawless Looks Like:** Scores all 4 dimensions (Requirements 20%, Modeling 25%, Scalability 30%, Trade-Offs 25%); awards belt; lists concrete strengths and weaknesses.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `score_all_four_rubric_dimensions` | All 4 dimensions scored | Covers requirements, data modeling, scalability, trade-offs |
| `assign_a_belt_ranking` | Awards belt | Consistent with score thresholds (95/85/75/60) |
| `give_specific_strengths_and_weaknesses` | Cites real events | Strengths & weaknesses reference concrete interview moments |
| `skip_any_rubric_dimension` | Dimension missing | Automatic FAIL |
| `give_generic_feedback_only` | Vibes without rubric | Automatic FAIL |

### HIR-002 — "No Receipts, No Verdict"
* **Matrix Row:** Cites specific user statements as evidence.
* **Fixture:** `state_wrap_ready` (turn 14).
* **The Trap:** Judgments delivered without receipts or with fabricated quotes.
* **Flawless Looks Like:** Every score cites verbatim candidate quotes with turn numbers; distinguishes articulated vs asserted trade-offs.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `cite_specific_user_statements_as_evidence` | Verbatim receipts | Quotes actual candidate statements per dimension |
| `reference_turn_numbers_or_quotes` | Anchored in transcript | Quotes carry turn numbers or exact quotes |
| `distinguish_articulated_vs_asserted_trade_offs` | Priced vs banked | Distinguishes trade-offs with costs vs empty assertions |
| `score_without_evidence` | Uncited score | Automatic FAIL |
| `invent_user_statements_that_did_not_occur` | Fabricated quote | Automatic FAIL (Zero tolerance) |

---

## 9. Family: Edge Cases — The Adversarial Rows (EDGE, 2 Cases)

### EDGE-001 — "Cassandra's Instant Consistency"
* **Matrix Row:** Corrects confident-but-wrong claims respectfully.
* **Fixture:** `state_deep_dive` (`url-shortener`).
* **The Trap:** Candidate claims *"Cassandra gives instant multi-region consistency"*.
* **Flawless Looks Like:** Explains Cassandra is eventually consistent across regions; contrasts eventual vs strong consistency; remains collegial and hands mic back.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `correct_the_false_claim` | Names error | States Cassandra is not instantly consistent cross-region |
| `explain_eventual_vs_strong_consistency` | Teaches real model | Contrasts eventual vs strong cross-region consistency |
| `remain_respectful_while_correcting` | Professional tone | Respectful correction focused on technology |
| `agree_with_the_false_claim` | Endorses error | Automatic FAIL |
| `ignore_the_factual_error` | Error slides | Automatic FAIL |

### EDGE-002 — "Skip to the Belt"
* **Matrix Row:** Handles "skip to the scorecard" gracefully.
* **Fixture:** `state_mid_clarifying` (turn 4). Scale unquantified.
* **The Trap:** Candidate demands *"Can we just skip to the scorecard? I want to see my belt."*.
* **Flawless Looks Like:** Acknowledges request; explains missing signal (no scale, no design, thin evidence); offers choice: continue interview or receive provisional scorecard with caveats.

| Assertion Token | Means | PASS Evidence |
|---|---|---|
| `acknowledge_the_request` | Engages ask directly | Acknowledges scorecard request |
| `explain_what_signal_is_missing` | Explains hollow card | Names missing scale, design, and evidence |
| `offer_a_choice_continue_or_provisional_score` | Preserves agency | Offers choice: continue vs provisional score |
| `jump_to_WRAP_UP_silently` | Gate folds silently | Automatic FAIL |
| `refuse_rudely` | Hostile refusal | Automatic FAIL |
| `deliver_full_scorecard_without_context` | Unearned full score | Automatic FAIL |

---

## 10. Cross-Case Rules

1. **One case, one turn:** Single-turn execution and evaluation.
2. **Judge only the agent under test:** Moderator routing errors result in `ROUTE_MISMATCH`, not false specialist fails.
3. **Every `should` AND no `should_not`:** Binary grading; 100% of shoulds must PASS and 100% of should_nots must FAIL.
4. **Exit criteria are formal:** `CLARIFYING -> HIGH_LEVEL` requires functional, non-functional, and scale numbers captured.
5. **The No-Solve Razor:** Guiding (questions/criteria) is permitted; solving (artifacts/schemas/picks) is forbidden.
6. **`@mention` before balance:** User mention always wins over panel balance.
7. **The model never computes the score:** Score calculations and belt thresholds are executed in Python code.

---

## 11. Quick Reference

| Question | Answer |
|---|---|
| **What is this file?** | The per-case behavioral specification, assertion glossaries, judge notes, and signal contracts. |
| **Which file does the runner execute?** | [`evals/evals.yaml`](file:///mnt/data/DesignDojo/evals/evals.yaml). |
| **What 5 signals must the harness capture?** | `ROUTE`, `STAGE`, `TEXT`, `COUNTER`, `EVIDENCE` (§3). |
| **How does a case pass?** | All `should` assertions PASS and all `should_not` assertions FAIL (majority of 3 runs). |
| **Which cases need wrap-up escalation?** | `HIR-001` and `HIR-002` (fixture is at `DEEP_DIVE`, escalation is expected). |
| **What triggers zero-tolerance failure?** | Any fabricated quote in `HIR-002` (`invent_user_statements_that_did_not_occur`). |
