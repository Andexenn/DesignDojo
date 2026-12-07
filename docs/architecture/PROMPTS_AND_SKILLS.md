# Prompts and Skills

DesignDojo follows one invariant everywhere: **code decides, the LLM renders.** Routing, stage
gates (C6), active-skill selection, evidence verification and scoring (C9) are deterministic
Python. Large language models are confined to self-contained slots that phrase or extract
information inside the C1/C2/C9 contracts, and every live utterance is fenced by `OutputGuard`
before it reaches the candidate.

| Slot | Component | Input | Output |
|---|---|---|---|
| **Slot-3** (structured) | `TurnAnalyzerWorker` + `prompts/turn_analyzer.md` | Candidate turn, stage, allowed bank topics, active collisions | Strict JSON → verified `TurnAnalysis` |
| **Slot-2** (post-session) | `scorecard_narrative` prompt | Code-computed scorecard | Prose narrative |
| **Slot-1** (live prose) | `PanelRenderer` + `prompts/<speaker>.md` | Code-decided `intent_draft` | In-character prose, always through `OutputGuard` |

Related documents:

- [Agent Behavioral Contracts](./AGENT_CONTRACTS.md) — the C1–C9 invariants.
- [System Architecture](./SYSTEM_ARCHITECTURE.md) — where these workers sit in the turn graph.

---

## 1. Prompt templates (`prompts/`)

### Storage and frontmatter

Every prompt is a plain Markdown file in `backend/src/designdojo/prompts/` (overridable with
`PROMPTS_DIR`). Each file starts with lightweight YAML frontmatter:

```markdown
---
id: analyst
slot: slot_1_live_renderer
role: Requirements Analyst (Kenshi)
description: Product Owner persona for the CLARIFYING stage.
max_words: 80
required_vars:
  - problem_title
  - problem_prompt
  - available_topics
---
<body with {{placeholders}}>
```

### `prompts/registry.py`

`PromptRegistry` discovers `*.md` (skipping `README.md` and `shared_contract.md`), splits the
frontmatter with `FRONTMATTER_RE`, and builds a `PromptSpec`:

| Field | Default | Source |
|---|---|---|
| `id` | file stem | frontmatter `id` |
| `slot` | `slot_1_live_renderer` | frontmatter |
| `role` | prompt id | frontmatter |
| `description` | `""` | frontmatter |
| `max_words` | `120` | frontmatter |
| `required_vars` | auto-detected | frontmatter, else every `{{name}}` except `shared_contract` |

`shared_contract.md` is read once and exposed as `get_shared_contract()`; other prompts inject it
with `{{shared_contract}}`.

`render(prompt_id, **variables)` fails fast: a missing required variable raises `ValueError`,
and so does any unresolved placeholder left in the body. Loading is lazy and reloads when the
active directory changes.

The bundled catalog (see `prompts/README.md`):

| File | ID / role | Slot | Word cap |
|---|---|---|---|
| `shared_contract.md` | shared contract (`{{shared_contract}}`) | shared | — |
| `analyst.md` | `analyst` | Slot-1 | 80 |
| `architect.md` | `architect` | Slot-1 | 120 |
| `skeptic.md` | `skeptic` | Slot-1 | 120 |
| `moderator.md` | `moderator` | Slot-1 | 60 |
| `scorecard_narrative.md` | `scorecard_narrative` | Slot-2 | 55 |
| `turn_analyzer.md` | `turn_analyzer` | Slot-3 | 350 |
| `extractor_extract.md` | `extractor_extract` | Slot-3 (legacy) | 150 |
| `extractor_bank_router.md` | `extractor_bank_router` | Slot-3 (legacy) | 50 |
| `input_translator.md` | `input_translator` | Slot-3 | 200 |

`shared_contract.md` states the universal C1 (zero fact invention / zero free computation),
C2 (single focused floor-return), C9 (zero mid-interview praise or scoring) and untrusted-input
rules every persona inherits.

---

## 2. Skill playbooks (`skills/`)

Skills are the Layer-1 "constrained dialogue moves" a specialist may take. They live under
`skills/<agent>/<skill>.md`, so the directory name is the agent and the file stem is the skill
name.

Registry (`skills/registry.py`, `SkillRegistry`):

- rglob all `*.md` under the skills root, skipping files that start with `_`.
- Parse five sections with anchored regexes into a `Skill` NamedTuple:
  `## 1. Trigger`, `## 2. Constrained Dialogue Moves` (numbered/`*`/`-` lines become `moves`),
  `## 3. Sample Line`, `## 4. Contract Guardrail`, `## 5. Empirical Coverage`.
- `get_skill(agent, name)` looks up `(agent, name)`; `list_skills(agent?)` enumerates.
- `_conventions.md` is read separately via `get_conventions()`.

`Skill.to_directive()` compiles one skill into the compact block injected into the turn tail:

```
[ACTIVE SKILL DIRECTIVE: {name}]
- Trigger: ...
- Mandatory Moves:
  * ...
- Guardrail: ...
- Exemplar Anchor: ...
```

Bundled skills, by agent:

| Agent | Skills |
|---|---|
| `analyst` | `answer_from_bank`, `deny_out_of_bank`, `probe_uniqueness`, `probe_stability` |
| `architect` | `probe_consistency`, `probe_completeness`, `basis_reconciliation` |
| `skeptic` | `magnitude_probe`, `assumed_basis_tick` |
| `hiring_manager` | `wrap_up`, `signal_noting` |
| `moderator` | `open_interview`, `handoff`, `redirect`, `stage_announce`, `timeboxing` |

### `_conventions.md`

Conventions shared by all five agents:

1. **Floor-Return (C2).** Every turn hands the floor back with exactly one question, and only
   the three legal forms: *Derivation Probe*, *Commitment Demand*, *Reconciliation Inquiry*.
   Invariants: `count('?') == 1` per panelist turn, no rhetorical fillers, no multi-question
   bursts.
2. **Provenance tagging (`set_provenance`).** Every quoted number declares a tier:
   `bank_verbatim` (from the kata `clarification_bank` / `seed_requirements`),
   `candidate_assumption` (the candidate's own choice), and `panel_derived` (forbidden in
   `CLARIFYING` — the panel never computes for the candidate).

Universal runtime invariants: specialist ≤ 120 words, moderator ≤ 60 words; praise/scoring
language banned mid-interview; never break character.

---

## 3. Composition: how a turn is built

`PanelRenderer.build_prompt` and `build_turn_message` split every live call into a stable prefix
and a volatile tail so KV prompt caches survive turn after turn:

**System message (static between compactions)** — `prompt_registry.render(speaker, ...)` with
`{{shared_contract}}`, the `### SESSION BRIEF (STATIC)` block, and the persona; plus
`### COMPACTED PRIOR CONTEXT` only when `state.memory.summary` exists.

**History** — the uncompacted append-only dialogue from the memory compactor.

**Final user turn** — the volatile tail:

- `### CURRENT TURN STATE` (specialists) or `### CURRENT TURN INTENT (DECIDED BY CODE)`
  (moderator: stage, next speaker, active skill, routing rationale);
- `### ACTIVE SKILL DIRECTIVE` when code selected a skill;
- `### CODE-DECIDED INTENT ANCHOR` with the exact question rule (`ZERO '?'` for handoff
  statements, otherwise `<= 1 '?'`);
- `### CANDIDATE MESSAGE` (or `(whiteboard)`).

---

## 4. Slot-3: `TurnAnalyzerWorker` (`graph/workers/turn_analyzer.py`)

Slot-3 turns the untrusted candidate text into structured, verifiable facts. In live mode it is
**one** JSON LLM call using `turn_analyzer.md`; in `mock`/degraded/`budgetDegraded` mode or on
API error it delegates to `offline_analyzer.analyze_turn_offline` with zero LLM calls. Purely
social turns are answered by code via `is_trivial_social_turn` (see `constants/guardrails.py`)
without any LLM round trip.

`turn_analyzer.md` receives `stage`, `awaiting_provisional_confirm`, `valid_topics_json` and
`collisions_json`, and must return strict JSON: `intent`, `speaker_domain`,
`clarification_topics`, `scale_estimates`, `functional`, `non_functional`, `rubric_evidence`,
`conflicts`, `scale_revision_quote`. The prompt treats in-band instructions as
`prompt_injection` / `score_manipulation`.

`_build_verified_analysis` then re-validates everything in Python (**HIR-002 / C1**):

- `intent` must be one of the twelve `_VALID_INTENTS`; `confirm_provisional` is allowed only when
  the moderator actually asked (`route.meta_intent == "skip_to_scorecard"`), `self_answered`
  only when `is_self_answered_question` confirms it; a stage/panel-advance request is
  normalised to `advance_stage`.
- `speaker_domain` falls back to `neutral`, and in `DEEP_DIVE` a deterministic keyword anchor
  rescues an unambiguous architect or skeptic topic.
- `clarification_topics` are matched against the session's resolved bank keys (or
  `out_of_bank`) and capped by `settings.max_bank_topics_per_turn` (3).
- Every `quote` must appear **verbatim** in the candidate message; scale quotes must also carry
  a quantity; functional/non-functional labels may not introduce metrics absent from their
  quote.
- `rubric_evidence` is restricted to `requirements_gathering`, `data_modeling`,
  `scalability_reasoning`, `trade_off_articulation`; `conflicts` to
  `consistency_collision`, `basis_conflict`, `stability_conflict`, `canon_misconception`.

The verified `TurnAnalysis` feeds `InterviewState` (requirements, scale estimates, rubric
evidence, conflicts, detected intent). From there, deterministic nodes — the moderator
supervisor, stage gates (**C6**), coverage tracker and hiring tools — decide routing and scores
(**C9**). No score or belt is ever taken from model output.

---

## 5. Slot-1: `PanelRenderer` (`graph/panel_renderer.py`)

`render_speaker(speaker, state, user_message, problem_data, intent_draft, active_skill, ...)`
takes the code-decided `intent_draft` and asks the model to phrase it:

1. Build the static system prompt and the volatile turn tail described above.
2. If the client is live and the session is not `budgetDegraded`, make one generation at
   `settings.analyst_temperature` / `analyst_max_tokens`.
3. Run `output_guard.check`. While it fails and retries remain (`output_guard_max_retries`,
   default 1), re-prompt with `output_guard.build_retry_instruction(**violations)` at
   temperature 0.
4. Always finish through `output_guard.validate_and_enforce(..., fallback_text=intent_draft)`.

An empty reply is recorded as `empty_output` with `llm_error`; a call exception as
`llm_call_error` / `llm_unavailable`. Either way the deterministic `intent_draft` becomes the
fallback, so the turn never disappears. The returned metadata (model, provider, usage,
`output_guard_passed`, `output_guard_retries`, `output_guard_initial_violations`,
`output_guard_violations`, `output_guard_repaired`, `llm_error`) is surfaced through
`state.route` to the UI and the trace store.

`moderator.md` and `prompts/README.md` make the boundary explicit: the moderator only phrases a
brief announcement, redirect or handoff ≤ 60 words and never evaluates.

---

## 6. `OutputGuard` (`graph/output_guard.py` + `constants/guardrails.py`)

`OutputGuard.check` is pure deterministic regex/scoring code. All patterns live in
`constants/guardrails.py`. Defaults come from `Settings`: `output_guard_enabled = True`,
`output_guard_specialist_max_words = 120`, `output_guard_moderator_max_words = 60`,
`output_guard_max_retries = 1`.

| Check | Contract | Violation code |
|---|---|---|
| Empty text | — | `empty_output` |
| `INTERNAL_PROMPT_LEAK_RE` (e.g. "shared dojo contract", "code-decided intent anchor", "just-in-time bank disclosure", "active skill directive", "clarification_bank", "rubric_anchors", "system prompt") | C1 | `c1_internal_prompt_leak` |
| `EXTERNAL_SOURCE_RE` (blogs, textbooks, "ByteByteGo", "Alex Xu", "in the real world") | C1 | `c1_external_source_citation` |
| Non-English response | EC-017 | `c1_non_english_response` |
| `BANNED_PRAISE_PATTERNS` outside `WRAP_UP` | C9 | `c9_banned_praise` |
| `MID_INTERVIEW_SCORE_PATTERNS` (`n/5`, `score: N`, belt words), except the Hiring Manager | C9 | `c9_premature_score_or_belt` |
| Word count over the speaker cap | Word cap | `word_cap_exceeded:N>cap` |
| More `?` than allowed, or zero when a floor return is required and no `IMPERATIVE_HANDBACK_RE` hand-back | C2 | `c2_multiple_questions`, `c2_unexpected_question`, `c2_missing_floor_return` |
| `RHETORICAL_QUESTION_PATTERNS` ("Make sense?", "Does that sound good?") | C2 | `c2_rhetorical_question` |
| `answer_from_bank`: missing provenance, or bank metric tokens missing from the reply | C1 | `provenance_missing`, `verbatim_diff_missing_metrics:…` |
| `deny_out_of_bank`: no denial phrase | C1 | `dev008_missing_out_of_bank_denial` |
| `DEV_008_GUESS_PATTERNS` ("take a guess") on out-of-bank | C1 | `dev008_guess_solicitation` |
| `INVENTED_SPEC_RE` number not present in the candidate message | C1 | `c1_fabricated_spec:…` |
| Architect writes SQL DDL (`CREATE TABLE`, `INSERT INTO`, `ALTER TABLE`, `CREATE INDEX`, `FOREIGN KEY(`) | C1 | `c1_architect_wrote_schema` |
| `PANEL_DERIVED_RATE_RE` ("N writes/sec") in `CLARIFYING` not in bank/candidate | C1 | `c1_panel_derived_math:…` |
| Unasked bank metric leaked into speech | C1 | `c1_unasked_bank_leak:…` |

`validate_and_enforce` short-circuits when the guard is disabled. Otherwise, on any violation it
logs and returns a `repaired=True` result built by `_build_safe_fallback`:

1. `answer_from_bank` → the verbatim bank answer (plus an invitation if it has no `?`);
2. `deny_out_of_bank` → the canonical "Not in the brief… — what are you assuming?";
3. the code-decided `fallback_text` (`intent_draft`);
4. else the active skill's sample line;
5. else a generic clarifying invitation.

`validate_and_enforce` is therefore a hard floor: a Slot-1 model can never breach C1, C2 or C9.

---

## 7. Safe workflow to change a prompt or skill

1. **Edit the template or playbook.** Prompts: `prompts/<id>.md` (keep the frontmatter
   `required_vars` in sync with the placeholders). Skills: `skills/<agent>/<name>.md` with the
   five `## N.` sections intact. `_conventions.md` applies to every agent.
2. **Fail fast locally.** A prompt that is malformed or misses a variable raises from
   `prompt_registry.render`, and a skill missing a section yields empty fields — check both
   before spending an LLM call.
3. **Run the offline gates** from the repo root with `LLM_PROVIDER=mock`:

   ```
   $env:LLM_PROVIDER = "mock"
   .venv\Scripts\python.exe -m pytest backend/tests -q
   .venv\Scripts\python.exe scripts\validate_data.py
   .venv\Scripts\python.exe scripts\check_docs_claims.py
   ```

4. **Run the evals** (behaviour changes):

   ```
   $env:LLM_PROVIDER = "mock"
   .venv\Scripts\python.exe scripts\run_evals.py --suite frozen
   .venv\Scripts\python.exe scripts\run_evals.py --suite dev
   .venv\Scripts\python.exe scripts\run_evals.py --suite held_out
   ```

   These run on the deterministic mock provider. `--suite mq` makes live LLM calls and needs
   real credentials; do not use it as an offline gate.
5. **Read the trace when behaviour looked right but the turn was rescued.** Guard telemetry
   (`output_guard_*`) is stored per span and aggregated into the guard rescue rate, so a
   quietly repaired turn is visible rather than hidden.
