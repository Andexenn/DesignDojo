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

## Stage 3 — State Machine Invariants & Anti-Gaming Under Transparency
**Priority:** Medium-High (Gaming resistance when all source & thresholds are public)

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-013** | A5 / D1 (Gate threshold riding & REQ flooding) | `DECISION` + `GAP` | `backend/src/designdojo/tools/moderator_tools.py`, `backend/src/designdojo/graph/moderator.py`, `backend/src/designdojo/graph/workers/extractor.py` | **Decision needed:** Define minimum quality/provenance criteria for a banked requirement to count toward C6 gates. Replace raw list lengths in `stage_gate_status()` (L13–47) and `len(whiteboard.strip()) > 30` (`moderator.py` L436) with deduplicated, provenance-tagged requirements and parsed graph topology (`len(whiteboardGraph.nodes) >= 2` or verified components). | Anti-gaming test flooding 15 near-duplicate/trivial statements or 40 spaces on the whiteboard fails to unlock `HIGH_LEVEL` / `DEEP_DIVE`. |
| **EC-014** | D2 / D4 (Amendment semantics & transition snapshots) | `DECISION` + `GAP` | `backend/src/designdojo/models/state.py`, `backend/src/designdojo/graph/workflow.py`, `backend/src/designdojo/graph/moderator.py` | **Decision needed:** Specify whether refining an existing REQ mutates in-place or appends an amendment record. Snapshot stage-exit counters into `InterviewState` at `advance_stage` (`workflow.py` L136–147), and stop appending synthetic non-verbatim strings (`"scale revision spike (~5x-10x writes/sec, 4K reads/sec)"`, `moderator.py` L239) into `scaleEstimates`. | Test verifies stage-exit snapshot remains immutable after post-transition edits and every `scaleEstimates` entry passes verbatim check. |
| **EC-015** | A6 / HIR-002 (Rubric keyword farming & verify_quote bypass) | `DECISION` + `GAP` | `backend/src/designdojo/graph/workers/evidence_recorder.py`, `backend/src/designdojo/tools/hiring_tools.py`, `backend/src/designdojo/graph/workers/extractor.py` | **Decision needed:** Balance strict countable C9 signals vs. semantic/paraphrase depth checks. Harden `EvidenceRecorderWorker` and `_score_dimensions_from_evidence()` (`hiring_tools.py` L116–243) so keyword stuffing (`"cost vs latency over lose/gain"`) cannot earn 5/5; add `news-feed` collision rules in `check_consistency_collision()` (`extractor.py` L470–568); restrict the `len(candidate_msgs) <= 1` `verify_quote` bypass (`hiring_tools.py` L108) to an explicit fixture flag. | Anti-farming test with buzzword-only turns scores `<= 2/5`; 1-turn wrap-up cannot smuggle unverified quotes onto the scorecard. |

---

## Stage 4 — Problem Bank Validation, Language Policy & Eval Governance
**Priority:** Medium (Prevents silent quality regressions as katas and models evolve)

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-016** | C5 / D6 / E5 (Bank pre-validation & belt reachability) | `BUG / GAP` | `scripts/validate_bank_entry.py`, `backend/src/designdojo/loaders/bank_math.py` | Add three CI gates to `validate_bank_entry.py`: (1) every `clarification_bank` / `clarification_overrides` answer passes `OutputGuard.check()` renderability (word cap, `?` count, no banned praise), (2) every belt inside `[belt_range.floor, belt_range.ceiling]` is reachable by at least one tuple, (3) cross-check tuple-applicable rubric anchors. | `uv run python scripts/validate_bank_entry.py` enforces all 3 gates and catches synthetic broken-entry unit tests in `test_bank_quality_gates.py`. |
| **EC-017** | B6 (Non-English / mixed-language policy) | `DECISION` | `docs/AGENT_CONTRACTS.md`, `backend/src/designdojo/constants/`, UI copy | **Decision needed:** Either publish an explicit English-only evaluation policy in UI/briefs (with a polite notice on non-English turns), or add bilingual/synonym mapping for routing & C9 signals (notably for `vietnam-toll-network`). | Policy documented in `AGENT_CONTRACTS.md` + test covering non-English candidate utterance behavior. |
| **EC-018** | F1 / E2 (Model updates & frozen-case preconditions) | `DECISION` | `scripts/run_evals.py`, `evals/*.yaml`, `docs/EVAL-CASES.md` | **Decision needed:** Define re-freeze protocol (`case_v2` schema) when upstream model updates break frozen suites. Stamp exact `provider`/`model` metadata into eval run summaries and encode explicit state preconditions for conditional collision cases. | `validate_data.py` validates case version & precondition fields; `run_evals.py` records model metadata cleanly. |

---

## Stage 5 — Operations, Cost Ceilings & Local Privacy
**Priority:** Pre-release hardening for self-hosted distribution

| ID | Category | Type | Target Files | Scope & Implementation | Exit Criteria / Verification |
|---|---|---|---|---|---|
| **EC-019** | G1 (Cost & turn runaway) | `BUG / GAP` | `backend/src/designdojo/config.py`, `backend/src/designdojo/graph/builder.py`, `backend/src/designdojo/llm/client.py` | Track cumulative session token usage and enforce configurable `max_session_turns` and `max_session_tokens` ceilings, degrading gracefully to deterministic fallback or guided wrap-up when hit. | Unit test exceeding token/turn ceiling degrades gracefully without extra LLM calls or crashes. |
| **EC-020** | G4 (PII retention & deletion) | `DECISION` + `GAP` | `backend/src/designdojo/observability/store.py`, `backend/src/designdojo/api/v1/interview.py`, `backend/src/designdojo/graph/checkpointer.py` | **Decision needed:** Local data retention window & opt-out trace logging policy. Replace permissive `0o777` / `0o666` permissions in `store.py` (L23–92) with owner-scoped permissions, and add `DELETE /interview/{session_id}` to purge both checkpoints (`interviews.db`) and traces (`traces.db`). | API test calls `DELETE /interview/{session_id}` and confirms zero rows remain in both SQLite databases. |
| **EC-021** | G2 (Version skew) | `BUG / GAP` | `backend/src/designdojo/models/state.py`, `backend/src/designdojo/graph/workflow.py`, `scripts/run_evals.py` | Stamp `app_version` and problem bank content hash into `ScorecardResult` and eval JSON artifacts so reports remain comparable across releases. | Unit test asserts `finalScorecard` carries non-empty version + problem hash metadata. |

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
