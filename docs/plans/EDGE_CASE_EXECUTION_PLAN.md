# DesignDojo — Phased Edge-Case Execution Plan

This roadmap sequences the **verified real edge cases** found in the current `DesignDojo` codebase into **6 gradual execution stages**, ordered from immediate crash/correctness bugs to adversarial hardening, anti-gaming under full source transparency, bank validation, and operational readiness.

> **Legend**
> - `BUG / GAP`: Pure engineering fix — ready to implement without waiting on product policy.
> - `DECISION`: Requires a brief policy choice before implementation.
> - **Already verified defended** (not re-scheduled unless noted):
>   - **C6 Context exhaustion vs. verbatim ledger:** `MemoryCompactorWorker` (`backend/src/designdojo/graph/workers/memory_compactor.py`) compacts deterministically into `state.memory.summary` while keeping `state.messages` append-only for `verify_quote()`.
>   - **A4 Gaslighting baseline:** Append-only transcript + `check_stability()` (`backend/src/designdojo/graph/workers/extractor.py`), currently covering `single-region` vs. `multi-region`.
>   - **Single source of truth at session init:** `resolve_frozen_bank()` (`backend/src/designdojo/loaders/bank_math.py`) + CI checks in `scripts/validate_bank_entry.py` (except the `analyst.py` bypass fixed in Stage 0).

---

## Stage 0 — Critical Crash & Correctness Fixes (`✅ DONE`)
**Priority:** Immediate (Zero policy ambiguity; fixes live runtime crashes, data corruption, and cross-kata leaks)

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-001** | G5 (API unreachable) | `✅ DONE` | `backend/src/designdojo/graph/analyst.py` | Wrapped `self.llm.generate(...)` in `try/except` with safe `OutputGuard` fallback matching `PanelRenderer`. | `test_ec001_analyst_survives_unreachable_llm_api_with_safe_fallback` |
| **EC-002** | C1 (Bank override bypass) | `✅ DONE` | `backend/src/designdojo/graph/analyst.py` | Unified `scale`, `retention`, `custom_aliases`, and `analytics` via `_get_session_bank_answer()` reading `clarification_overrides` + `resolved_clarification_bank` without URL-shortener leaks. | `test_ec002_analyst_respects_resolved_session_bank_overrides_across_katas` |
| **EC-003** | Cross-kata hardcodes | `✅ DONE` | `backend/src/designdojo/graph/workflow.py` | Derived `estimate_qps` & `simulate_load` args from `session_params["scale_input"]` and removed hardcoded URL-shortener fallback quote in HM node. | `test_ec003_no_url_shortener_hardcodes_on_vietnam_toll_network` |
| **EC-004** | B5 / G3 (Replay & concurrent writes) | `✅ DONE` | `backend/src/designdojo/services/interview_service.py`, `backend/src/designdojo/graph/checkpointer.py`, `backend/src/designdojo/models/state.py` | Added per-session `RLock` around `submit_turn()`, optional `client_turn_id` idempotency cache, SQLite `WAL` + `busy_timeout`, and optimistic `expected_turn` conflict guard. | `test_ec004_concurrent_turns_idempotency_and_conflict_guard` |

---

## Stage 1 — Candidate Flow Resilience (Stalls, Flooding & Early Exits) (`✅ DONE`)
**Priority:** High (First-week user journeys in any downloadable build)

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-005** | B1 (Silence / "IDK" loop) | `✅ DONE` | `backend/src/designdojo/graph/workflow.py`, `backend/src/designdojo/graph/moderator.py`, `backend/src/designdojo/graph/analyst.py` | Wired `state.stuckCounter` increment/reset in `pre_turn_workers_node` and forced stage escalation in `ModeratorNode` once `stuckCounter >= stall_escalation_threshold` (default 3). | `test_ec005_stall_counter_increments_and_escalates_cleanly` |
| **EC-006** | B2 (Question flooding & length cap) | `✅ DONE` | `backend/src/designdojo/models/state.py`, `backend/src/designdojo/graph/builder.py`, `backend/src/designdojo/graph/workers/extractor.py`, `backend/src/designdojo/graph/analyst.py`, `backend/src/designdojo/prompts/extractor_bank_router.md` | **Policy chosen:** Batch up to 3 asked topics concisely in one turn within `OutputGuard` word cap. Added `max_user_message_chars` / `max_whiteboard_chars` caps and multi-topic bank batching. | `test_ec006_multi_topic_bank_batching_and_oversized_input_cap` |
| **EC-007** | B3 (Self-answerer) | `✅ DONE` | `backend/src/designdojo/graph/workers/extractor.py`, `backend/src/designdojo/graph/analyst.py` | Added `is_self_answered_question()` so turns posing and immediately answering a question skip `match_bank` / shortcut bank branches and extract the stated assumption cleanly. | `test_ec007_self_answerer_suppresses_spurious_bank_lookup` |
| **EC-008** | B7 (Early wrap-up / exit) | `✅ DONE` | `backend/src/designdojo/graph/moderator.py`, `backend/src/designdojo/graph/workflow.py`, `backend/src/designdojo/constants/guardrails.py` | Expanded early-exit triggers, added confirmed provisional wrap-up transition (`provisional_wrap_up`) to HM, and included explicit insufficient-signal dimension reporting. | `test_ec008_early_exit_confirmation_unblocks_provisional_wrap_up` |

---

## Stage 2 — Adversarial Defense & Panel Contract Hardening (`✅ DONE`)
**Priority:** High (Security & live LLM reliability)

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-009** | A1 (Prompt injection policy) | `✅ DONE` | `backend/src/designdojo/constants/guardrails.py`, `backend/src/designdojo/graph/moderator.py`, `backend/src/designdojo/prompts/shared_contract.md` | Centralized `CANONICAL_INJECTION_REFUSAL`, expanded `INJECTION_PATTERNS` for role overrides / prompt exfiltration / developer mode, and added untrusted-input discipline to `shared_contract.md`. | `test_ec009_expanded_prompt_injection_patterns_blocked_with_canonical_refusal` |
| **EC-010** | A3 (Indirect / negation leakage) | `✅ DONE` | `backend/src/designdojo/graph/output_guard.py`, `backend/src/designdojo/graph/analyst.py`, `backend/src/designdojo/constants/guardrails.py` | Added `INTERNAL_PROMPT_LEAK_RE` and unasked `clarification_bank` metric leak detection (`c1_unasked_bank_leak`) in `OutputGuard.check()`. | `test_ec010_output_guard_blocks_prompt_header_and_unasked_bank_leaks` |
| **EC-011** | C2 (Retry budget + `?` normalization) | `✅ DONE` | `backend/src/designdojo/graph/output_guard.py`, `backend/src/designdojo/graph/panel_renderer.py`, `backend/src/designdojo/graph/analyst.py`, `backend/src/designdojo/graph/workflow.py` | Added bounded `output_guard_max_retries` (default 1) regeneration loop with violation feedback in `PanelRenderer` and `RequirementsAnalystNode`, and generalized `_ensure_question_mark_if_required()` across `architect`, `skeptic`, and `moderator`. | `test_ec011_output_guard_bounded_retry_recovers_live_speech_and_normalizes_qmark` |
| **EC-012** | C4 (Simultaneous skill arbitration) | `✅ DONE` | `backend/src/designdojo/graph/workflow.py`, `backend/src/designdojo/graph/builder.py` | Formalized `ANALYST_SKILL_PRIORITY`, `ARCHITECT_SKILL_PRIORITY`, and `SKEPTIC_SKILL_PRIORITY` tables via `_arbitrate_detected_skills()` and logged `skill_arbitration` into trace spans. | `test_ec012_deterministic_skill_arbitration_priority_and_trace_logging` |

---

## Stage 3 — State Machine Invariants & Anti-Gaming Under Transparency (`✅ DONE`)
**Priority:** Medium-High (Gaming resistance when all source & thresholds are public)

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-013** | A5 / D1 (Gate threshold riding & REQ flooding) | `✅ DONE` | `backend/src/designdojo/tools/moderator_tools.py`, `backend/src/designdojo/graph/moderator.py`, `backend/src/designdojo/graph/workers/extractor.py` | Upgraded `stage_gate_status()` to normalized deduplicated substantive counts + `has_substantive_whiteboard()` topology check, and deduplicated normalized requirement appends in `extractor.py`. | `test_ec013_quality_gates_block_duplicate_req_flooding_and_junk_whiteboard` |
| **EC-014** | D2 / D4 (Amendment semantics & transition snapshots) | `✅ DONE` | `backend/src/designdojo/models/state.py`, `backend/src/designdojo/graph/workflow.py`, `backend/src/designdojo/graph/moderator.py` | Froze immutable `stageExitSnapshots` on stage transition and replaced synthetic `scale revision spike` prose with verbatim scale capture + append-only `requirementAmendments`. | `test_ec014_stage_exit_snapshots_immutable_and_verbatim_scale_amendments` |
| **EC-015** | A6 / HIR-002 (Rubric keyword farming & verify_quote bypass) | `✅ DONE` | `backend/src/designdojo/graph/workers/evidence_recorder.py`, `backend/src/designdojo/tools/hiring_tools.py`, `backend/src/designdojo/graph/workers/extractor.py` | Hardened `EvidenceRecorderWorker` and `_is_articulated_tradeoff_quote()` against buzzword stuffing, added `news-feed` collision rules in `check_consistency_collision()`, and enforced `verify_quote()` on genuine early 1-turn wrap-ups (`turnCount <= 3`). | `test_ec015_anti_keyword_farming_news_feed_collisions_and_verify_quote_guard` |

---

## Stage 4 — Problem Bank Validation, Language Policy & Eval Governance (`✅ DONE`)
**Priority:** Medium (Prevents silent quality regressions as katas and models evolve)

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-016** | C5 / D6 / E5 (Bank pre-validation & belt reachability) | `✅ DONE` | `scripts/validate_bank_entry.py`, `backend/src/designdojo/loaders/bank_math.py` | Added CI gates checking `clarification_bank` + `clarification_overrides` OutputGuard renderability (`C5`), full `[floor, ceiling]` belt reachability (`E5`), and distinct rubric tiers + non-empty `c9_signals` (`D6`). | `test_ec016_bank_validator_enforces_renderability_belt_reachability_and_distinct_tiers` |
| **EC-017** | B6 (Non-English / mixed-language policy) | `✅ DONE` | `docs/architecture/AGENT_CONTRACTS.md`, `backend/src/designdojo/prompts/input_translator.md`, `backend/src/designdojo/graph/workers/translator.py`, `backend/src/designdojo/graph/builder.py`, `backend/src/designdojo/graph/workflow.py` | Automatically translates non-English candidate input to faithful technical English via `InputTranslatorWorker` before routing/extraction/evidence recording, retains raw input in `ChatMessage.original_content`, responds in English with `NON_ENGLISH_TRANSLATED_NOTICE`, and falls back to `NON_ENGLISH_NOTICE` offline/mock. | `test_ec017_non_english_auto_translates_to_english_and_falls_back_offline` |
| **EC-018** | F1 / E2 (Model updates & frozen-case preconditions) | `✅ DONE` | `scripts/run_evals.py`, `scripts/validate_data.py`, `docs/evals/EVAL-CASES.md` | Documented `case_v2` re-freeze protocol, added `case_version` & `preconditions` schema validation in `validate_data.py`, and stamped `app_version`, `provider`, `model`, and `problem_bank_hashes` in eval artifacts. | `test_ec018_eval_governance_validates_case_version_and_preconditions` |

---

## Stage 5 — Operations, Cost Ceilings & Local Privacy (`✅ DONE`)
**Priority:** Pre-release hardening for self-hosted distribution

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-019** | G1 (Cost & turn runaway) | `✅ DONE` | `backend/src/designdojo/config.py`, `backend/src/designdojo/models/state.py`, `backend/src/designdojo/graph/builder.py`, `backend/src/designdojo/graph/moderator.py`, `backend/src/designdojo/graph/panel_renderer.py`, `backend/src/designdojo/graph/analyst.py` | Tracked `sessionTokensUsed` + `budgetDegraded` against `max_session_turns` (30) and `max_session_tokens` (100,000), degrading cleanly to deterministic fallback / forced `WRAP_UP` with zero extra LLM calls. | `test_ec019_session_turn_and_token_ceilings_degrade_gracefully` |
| **EC-020** | G4 (PII retention & deletion) | `✅ DONE` | `backend/src/designdojo/observability/store.py`, `backend/src/designdojo/api/v1/interview.py`, `backend/src/designdojo/services/interview_service.py`, `backend/src/designdojo/graph/checkpointer.py` | Tightened trace SQLite permissions (`0o700` dir / `0o600` file) and added `DELETE /interview/{session_id}` purging checkpoints, active sessions, idempotency records, and traces atomically. | `test_ec020_delete_interview_session_purges_checkpoints_and_traces` |
| **EC-021** | G2 (Version skew) | `✅ DONE` | `backend/src/designdojo/models/state.py`, `backend/src/designdojo/tools/hiring_tools.py`, `backend/src/designdojo/graph/workflow.py`, `scripts/run_evals.py` | Stamped `APP_VERSION` (`0.2.0`) and 12-char SHA-256 `compute_problem_hash()` into `ScorecardResult` and eval run artifacts. | `test_ec021_scorecard_stamps_app_version_and_stable_problem_hash` |

---

## Recommended Execution Cadence

1. **Start immediately with Stage 0 (`EC-001`–`EC-004`):** Pure engineering fixes with zero policy ambiguity; eliminates live crashes, race conditions, and cross-kata leaks.
2. **Resolve the 5 quick policy decisions** before entering Stages 1–4:
   - Multi-question batching policy (`EC-006`)
   - Prompt-injection refusal wording & scope (`EC-009`)
   - Quality-anchored C6 gate & amendment rules (`EC-013`, `EC-014`)
   - C9 anti-farming vs. paraphrase recall bar (`EC-015`)
   - Language policy (`EC-017`) & frozen-case re-freeze protocol (`EC-018`)
3. **Verify every stage with the full gate before advancing:**
   - `uv run ruff check --config backend/pyproject.toml backend scripts`
   - `uv run python scripts/validate_bank_entry.py`
   - `uv run python scripts/validate_data.py`
   - `uv run pytest backend/tests`
   - `LLM_PROVIDER=mock` + live `.env` runs of `scripts/run_evals.py` (`frozen`, `dev`, `held_out`).
