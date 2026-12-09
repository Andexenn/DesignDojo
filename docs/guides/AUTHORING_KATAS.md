# Authoring Problem Katas

How to add a kata to the problem bank in `data/problems/`, keep its packaged twin in sync, and
pass the registry gates that CI runs.

- What a kata is and how the sampler uses it: [Product Overview](../product/OVERVIEW.md)
- Runtime schema reference: [Data and Storage](../architecture/DATA_AND_STORAGE.md)
- Eval suites that will exercise it: [Testing and Evals](./TESTING_AND_EVALS.md)

---

## 1. Where katas live

| Path | Role |
|---|---|
| `data/problems/<kata-id>.json` | Source of truth. `scripts/validate_data.py` reads this directory. |
| `backend/src/designdojo/data/problems/<kata-id>.json` | Packaged copy shipped inside the wheel (`[tool.setuptools.package-data]`). Must be **byte-identical**. |
| `data/fixtures/states.json`, `data/fixtures/dev_states.json` | Deterministic `InterviewState` snapshots used by the eval runner. |
| `evals/*.yaml` | Eval cases that reference a `problem` id and a `fixture` id. |

`ProblemLoader` resolves the directory in this order (`loaders/problem_loader.py`):

1. `PROBLEMS_DIR` if set — an invalid path raises `FileNotFoundError: Configured problems_dir
   not found`.
2. The packaged directory `designdojo/data/problems` (first candidate, so it wins in an installed
   wheel).
3. `./data/problems`, `../data/problems`, the repo-root `data/problems`, then `/app/data/problems`
   (the container path, set by `PROBLEMS_DIR=/app/data/problems` in
   `infrastructure/deploy/docker-compose.yml`).

The file name must equal the `id`; `load_problem()` opens `<problem_id>.json` and otherwise raises
`ValueError("Problem '<id>' not found. Available problems: [...]")`.

---

## 2. Required top-level schema

`scripts/validate_bank_entry.py` enforces this exact set of keys. Every one is required.

| Key | Type | Notes |
|---|---|---|
| `id` | string | Equals the file stem. |
| `title` | string | Shown on the lobby card and in the scorecard header. |
| `belt_range` | `{"floor": <belt>, "ceiling": <belt>}` | Belts are `white`, `yellow`, `green`, `blue`, `black`. |
| `prompt` | string | The verbatim brief the Moderator reads at turn 1. |
| `structural_metadata` | object | See §3. |
| `seed_requirements` | object | Opening non-negotiables; `scale` plus domain keys (`latency`, `durability`, `consistency`, `delivery`, `identification`, `gate_policy`, `third_party_sla`, `retry_and_billing`, `transaction_history`) and `functional` (list). The validator does not require any particular key, but the Analyst reads them by name. |
| `expected_components` | non-empty list of strings | Matched against `componentsMentioned` for data-modeling scoring. |
| `expected_decisions` | non-empty list of strings | Trade-off decisions, separate from components. |
| `common_pitfalls` | list | Served by `get_canon_pitfalls()`; used to refuse recital and probe gaps. |
| `question_bank` | object | `data_architect`, `scalability_skeptic`, `hiring_manager`; the first two must be non-empty lists. |
| `clarification_bank` | list of `{question, answer, unlocks[]}` | Verbatim answers frozen per session. |
| `post_session_signals` | list, **≥ 3 items** | Retrospective review checklist (not served live). |
| `rubric` | object | Must contain exactly the four `RUBRIC_WEIGHTS` keys summing to **100**. |
| `rubric_anchors` | object | One entry per dimension, each with distinct `"1"`, `"3"`, `"5"` tiers. |
| `coach_report_anchors` | object | One entry per dimension with `"1"`, `"3"`, `"5"` prose. |
| `c9_signals` | object | One **non-empty** object per dimension. |
| `reference_sources` | non-empty list | Provenance records; see §6. |

Three keys are **forbidden**: `belt`, `difficulty` and `scale_facts`. Difficulty and scale numbers
are derived from `belt_range` and `scale_input` at load time.

---

## 3. `structural_metadata`

```jsonc
"structural_metadata": {
  "template_id": "kv_redirect",
  "canonical_architecture": "Load Balancer -> Stateless API -> KGS -> SQL/KV DB + Redis",
  "stakeholders": 1,
  "completeness_categories": ["scale_and_read_write_ratio", "retention_and_ttl", "..."],
  "breaking_parameters": ["Viral hot-key traffic skew breaks single-shard hashing", "..."],
  "parameter_tuples": [ /* see §4 */ ]
}
```

- `template_id` must match `^[a-z][a-z0-9_]*$`. The canonical ids are `kv_redirect`,
  `async_notification`, `fanout_timeline` and `edge_sync_sla`; ids outside that set are accepted
  but fall back to the raw string when no legacy map exists. The existing katas map
  `url-shortener → kv_redirect`, `notification-service → async_notification`,
  `news-feed → fanout_timeline`, `vietnam-toll-network → edge_sync_sla`.
- `parameter_presets` (the old belt-keyed dict) is rejected. Use the tuple list
  `parameter_tuples`.
- `stakeholders`, `completeness_categories` and `breaking_parameters` are descriptive metadata
  that the difficulty inputs mirror per tuple (below).

---

## 4. `parameter_tuples` — where the belts actually come from

Each tuple is one *session*: a calibrated belt plus the parameters that decide it.

```jsonc
{
  "tuple_id": "url_prod_green",
  "calibrated_belt": "green",
  "num_consistency_collisions": 2,
  "consistency_collisions": [
    { "id": "C-1", "req_a": "...", "req_b": "...", "tension": "..." }
  ],
  "num_completeness_categories": 4,
  "num_assumed_basis_ticks_expected": 2,
  "architectural_thresholds_crossed": 2,
  "num_stakeholders": 1,
  "realtime_and_eventual_both_required": false,
  "canonical_architecture_survives": false,
  "breaking_reasons": ["100M+ new URLs/mo + viral Zipf skew breaks unsharded DB", "..."],
  "scale_input": {
    "writes_per_month": 100000000,
    "read_write_ratio": 10.0,
    "record_bytes": 500,
    "retention_years": 10,
    "peak_factor": 3.0,
    "key_alphabet_size": 62,
    "key_length": 7
  },
  "clarification_overrides": {
    "scale": "About 100M new URLs a month, and reads outnumber writes roughly 10 to 1 ...",
    "retention": "Effectively permanent — assume 10+ year retention ..."
  }
}
```

### 4.1 Score and belt maths

`compute_difficulty_score()` (`loaders/bank_math.py`) is pure code with these weights from
`DEFAULT_DIFFICULTY_WEIGHTS`:

| Contribution | Weight × input |
|---|---|
| `consistency_collisions` | `1.0 × num_consistency_collisions` |
| `completeness_categories` | `0.5 × num_completeness_categories` |
| `assumed_basis_ticks` | `1.0 × num_assumed_basis_ticks_expected` |
| `architectural_thresholds` | `1.5 × architectural_thresholds_crossed` |
| `stakeholders` | `1.0 × num_stakeholders` |
| `dual_consistency` | `1.0 × 2.0` when `realtime_and_eventual_both_required` |
| `canonical_subversion` | `1.0 × 3.0` when `canonical_architecture_survives` is `false` |

The total is cut into a raw belt by `BELT_SCORE_THRESHOLDS` — `black ≥ 18.0`, `blue ≥ 13.5`,
`green ≥ 9.0`, `yellow ≥ 5.0`, else `white` — and then clamped into the kata's
`[floor, ceiling]`. `calibrated_belt` must equal that clamped result or the gate fails with
`calibrated_belt='X' != computed='Y' (score=Z)`.

### 4.2 Enumerated checks

- `num_consistency_collisions` must be an int equal to `len(consistency_collisions)`.
- Every collision needs non-empty `id`, `req_a`, `req_b` and `tension`.
- `canonical_architecture_survives: false` **requires** a non-empty `breaking_reasons`; `true`
  **requires** it to be empty.
- `tuple_id` values must be unique within the kata.

### 4.3 `scale_input` — derived, never stored

`derive_scale_metrics()` turns one tuple into QPS, peak load, storage growth and key runway:

- Writes: `writes_per_month` (or one of `writes_per_day`, `vehicles_per_day`, `posts_per_day`,
  `events_per_day`, `requests_per_day`, `transactions_per_day`). Monthly input treats a month as
  30 days (`2,592,000 s`); daily input multiplies by 30/365.
- Reads: `reads_per_sec_avg`, or `feed_reads_per_day`, else `writes_per_sec_avg × read_write_ratio`.
- `peak_factor` (default `2.5`) and `record_bytes` (default `500`) must be positive.
- `retention_years` (default `1.0`) sizes `retention_total_tb`.
- Optional key space: `key_alphabet_size` and `key_length` give `key_space_total` and
  `key_space_runway_years`.
- Optional edge sites: `bridges`, `plazas`, `gates`, `stations`, `sites`, `chargers` add
  per-site peak/avg rates.

The gate rejects a tuple whose derived `writes_per_sec_avg` or `annual_storage_gb` is `≤ 0`. The
facts shown to the panel are generated at session start into `derived_scale_facts`; do not paste
numbers into `seed_requirements.scale` beyond a scoping sentence — that is what the forbidden
`scale_facts` key used to be.

### 4.4 `clarification_overrides` and C1

At session init, `resolve_frozen_bank()` copies `clarification_bank` and `seed_requirements`, and
replaces the answer of any bank item whose `unlocks` match an override key (`scale`,
`retention`, `consistency`, `scope:channels`, `identification`, `third_party_sla`,
`retry_and_billing`, `gate_policy`). Unmatched overrides become new bank items. This is how one
kata serves every session without two contradictory facts.

The gate extracts volume markers (`100K`, `100M`, `1B`) and requires the override's markers to be
a subset of the resolved seed and bank answers. Writing "50M URLs a month" in an override while
the bank says "100M" fails with `resolved seed_requirements.scale conflicts with override`.

### 4.5 Belt reachability

Across all tuples, every belt in `[floor .. ceiling]` must be reachable. A `white → green` kata
needs tuples calibrating to `white`, `yellow` **and** `green`, or the gate reports
`belt_range [white..green] has unreachable belt(s)`.

---

## 5. Anchors, signals and prose

- `rubric` must be `{"requirements_gathering": 20, "data_modeling": 25,
  "scalability_reasoning": 30, "trade_off_articulation": 25}`.
- `rubric_anchors.<dimension>` holds `"1"`, `"3"`, `"5"` as **countable code signals**, e.g.
  `"scale_questions_before_first_component == true AND count(requirements.scaleEstimates) >= 2"`.
  Subjective judge verbs (`articulates`, `defends`, `coherently`, `structured`, `clearly`,
  `effectively`, `elegantly`, `soundly`, `judiciously`, `panicked`) are rejected there. The three
  tiers must be distinct.
- `coach_report_anchors.<dimension>` is where the prose goes (1/3/5 paragraphs for the coach
  report).
- `c9_signals.<dimension>` is a non-empty object of thresholds/tokens, e.g.
  `{"min_scale_estimates": 2, "must_precede_storage": true}`.

### 5.1 Question-bank and bank-answer rules

- `question_bank.data_architect` and `.scalability_skeptic` must be non-empty lists.
- Every question may contain **at most one `?`** (contract C2). The same applies to
  `clarification_bank[].answer`.
- `question_bank.hiring_manager` must be live questions, not retrospective review lines. A line
  starting with `Did the candidate…`, `Under the outage…` or `Were they…`, or containing
  `"the candidate"`, must move to `post_session_signals`.
- Clarification answers and overrides must be **≤ 100 words**, contain no banned praise, and no
  mid-interview score/belt vocabulary (`BANNED_PRAISE_PATTERNS`,
  `MID_INTERVIEW_SCORE_PATTERNS`) — they are rendered verbatim through `OutputGuard`.

---

## 6. `expected_components` vs `expected_decisions` vs `reference_sources`

- `expected_components` entries may not contain `decision`, `trade-off`/`tradeoff` or `vs`
  (`... vs ...`). Move those to `expected_decisions`.
- `reference_sources[i]` needs `name` and `url`; `usage` must be exactly
  `"curation_time_only"`, and `provenance_type` must be one of `external_reference`,
  `entry_authored_with_reference`, `domain_grounding`. The string "first case study" is rejected
  (the Alex Xu TinyURL walkthrough is Chapter 8).

---

## 7. Checklist: add a kata

1. **Name it.** Pick a kebab-case id, e.g. `ride-hailing`. The file is `data/problems/ride-hailing.json`
   and `"id": "ride-hailing"`.
2. **Choose the belt window.** Set `belt_range` to the range the kata can honestly span. If you
   want a new entry point, remember `list_eligible_briefs()` only returns katas whose
   `[floor, ceiling]` contains the requested belt.
3. **Write one tuple per reachable belt** plus any alternates, and give each a `calibrated_belt`.
   Copy the pattern from `url-shortener.json` (monthly volumes) or `news-feed.json` (daily posts +
   `feed_reads_per_day`).
4. **Calibrate.** Run `python scripts/validate_bank_entry.py data/problems/ride-hailing.json`;
   fix the score until every `calibrated_belt` matches. Adjusting
   `architectural_thresholds_crossed` (1.5 pts) and `canonical_architecture_survives` (3 pts) is
   the usual knob.
5. **Write the bank and seeds.** Add `clarification_bank` entries for the tunables the tuple
   overrides (`scale`, `retention`, …) and matching `seed_requirements` keys.
6. **Write the question bank.** Five questions for the Data Architect and Scalability Skeptic,
   one or two retrospective-free Hiring Manager questions, and ≥ 3 `post_session_signals`.
7. **Write the anchors.** Countable `rubric_anchors`, prose `coach_report_anchors`, and
   `c9_signals` for all four dimensions.
8. **Add provenance.** At least one `reference_sources` row.
9. **Mirror the file** into `backend/src/designdojo/data/problems/` (the gate compares bytes):
   `Copy-Item data/problems/ride-hailing.json backend/src/designdojo/data/problems/`.
10. **Validate everything** (§8), then register eval coverage (§9).

If the new kata reuses an existing `template_id`, no engine change is needed. The runtime that
consumes the tuple is template-agnostic: `GraphBuilderWorker` parses `A -> B` arrows and matches
`KNOWN_WHITEBOARD_COMPONENTS`, and `CoverageTrackerWorker` keys its checklist off
`CORE_COVERAGE_TOPICS` (`sharding`, `caching`, `failure_resilience`,
`replication_consistency`). If the new kata needs vocabulary those constants do not recognise,
extend `constants/architecture.py` in the same change and add a unit test next to the worker.

---

## 8. Validation commands

From the repo root:

```powershell
# One kata (also compares the packaged copy when the file is under data/problems/)
.venv\Scripts\python.exe scripts\validate_bank_entry.py data/problems\ride-hailing.json

# The whole registry gate: problems + fixtures + all four eval suites
.venv\Scripts\python.exe scripts\validate_data.py
```

`validate_data.py` prints a summary such as
`Summary: 10 problems | N fixtures | 17 frozen cases | 22 dev cases | 10 held-out cases | 18 mq cases`
and exits `1` on any issue. It runs `validate_bank_entry()` per file and then checks fixtures and
suites.

### 8.1 Typical failures and what they mean

| Message fragment | Fix |
|---|---|
| `missing required field 'c9_signals'` | Add the key; all 17 required keys must exist. |
| `forbidden legacy/redundant top-level key 'difficulty'` | Delete it; belts derive from `belt_range`. |
| `belt_range.floor 'green' > ceiling 'white'` | Order the range low → high. |
| `rubric weights sum to 95, expected 100` | Keep the canonical 20/25/30/25 split. |
| `expected_components contains decision phrase '301 vs 302'` | Move it to `expected_decisions`. |
| `question_bank.data_architect[2] violates C2 (>1 '?')` | Split into one question. |
| `question_bank.hiring_manager[0] is a retrospective eval checklist item` | Move it to `post_session_signals`. |
| `clarification_bank[1]: bank answer exceeds 100 words` | Shorten the verbatim answer. |
| `clarification_bank[0]: bank answer contains C9 premature score/belt term` | Remove belt/score words. |
| `rubric_anchors.data_modeling.3 contains subjective prose 'articulates'` | Rewrite as a countable signal. |
| `rubric_anchors.scalability_reasoning tiers 1/3/5 must be distinct` | Make each tier different. |
| `parameter_tuples[2] missing tuple_id` | Every tuple needs a unique id. |
| `num_consistency_collisions=2 != len(consistency_collisions)=1` | Fix the count or the list. |
| `canonical_architecture_survives=false requires non-empty breaking_reasons` | Add at least one reason. |
| `derived throughput/storage must be > 0` | `scale_input` needs positive volume and `record_bytes`. |
| `calibrated_belt='green' != computed='yellow' (score=8.0)` | Recalibrate the tuple (§4.1). |
| `belt_range [yellow..black] has unreachable belt(s) ['blue']` | Add a tuple that lands on `blue`. |
| `resolved clarification_bank scale conflicts with override` | Use the same volume markers. |
| `Packaged copy ... is out of sync` | Re-copy the file into `backend/src/designdojo/data/problems/`. |
| `reference_sources[0] must set usage='curation_time_only'` | Fix the literature record. |

Fixture and suite errors come from `validate_data.py` itself: `Fixture 'x' state is missing key
'turnCount'`, `has invalid stage 'WRAP'`, `Case 'DEV-1' references unknown fixture 'state_x'`,
`Case 'X' has missing or empty 'should' assertions`, `invalid case_version '1'` (must be `v1`),
or `preconditions must be a non-empty list of strings`.

---

## 9. Register fixtures, evals and demo coverage

1. **State fixture.** If a case needs a mid-interview snapshot, add it to
   `data/fixtures/states.json` (frozen) or `data/fixtures/dev_states.json` (scratch). Every
   fixture needs `fixture_id` and a `state` containing `problem`, `stage` (`CLARIFYING`,
   `HIGH_LEVEL`, `DEEP_DIVE`, `WRAP_UP`), `turnCount`, `requirements` and `speakingTurns`.
   Whiteboards are problem-agnostic on purpose; the runner overwrites `state.problem` from the
   case.
2. **Eval cases.** Add cases to `evals/dev_evals.yaml` while tuning, with a unique id in the
   suite's family prefix and a `problem:` pointing at the new kata. Promote stable coverage into
   `evals/evals.yaml`.
3. **Run the suites** (see [Testing and Evals](./TESTING_AND_EVALS.md)):

   ```powershell
   $env:LLM_PROVIDER = "mock"
   .venv\Scripts\python.exe scripts\run_evals.py --suite frozen
   .venv\Scripts\python.exe scripts\run_evals.py --suite dev
   .venv\Scripts\python.exe scripts\run_evals.py --suite held_out
   ```

4. **Optional demo stage.** `loaders/demo_sessions.py` maps the four lobby demo buttons to
   fixtures `state_mid_clarifying`, `state_requirements_complete`, `state_deep_dive` and
   `state_wrap_ready`. If you add a kata-specific demo flow, keep the packaged
   `designdojo/data/demo_states.json` in sync with the source fixtures
   (`backend/tests/test_demo_sessions.py` asserts equality).

Finally, run the full pre-commit gate from `AGENTS.md` (`pytest`, `ruff`, `validate_data.py`,
`check_docs_claims.py`) and land the two kata files together so the dual-copy check never fails on
`main`.
