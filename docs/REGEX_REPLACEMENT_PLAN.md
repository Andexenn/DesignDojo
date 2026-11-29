# DesignDojo — Regex & Hardcoded-Rule Replacement Plan

This plan replaces brittle natural-language regexes and scattered `if "..." in lower:` branches across `DesignDojo` with a **clean, production-style 3-layer agent architecture**, while preserving all core architectural invariants (**C1**, **C2**, **C6**, **C9**, **HIR-002**) and **100% offline CI parity (`LLM_PROVIDER=mock`)**.

---

## 1. Full Codebase Regex Inventory (What to Keep vs. Replace)

### A. KEEP — Deterministic Hard Boundaries & Parsers (~20%)
These check **syntax, exact numbers, schemas, or internal token leaks**. Regex/pure code is faster (`0ms`), cheaper, and more reliable than an LLM here:

| File | Symbols to Keep | Why Keep |
|---|---|---|
| `prompts/registry.py` | `FRONTMATTER_RE`, `PLACEHOLDER_RE` | Markdown template parsing |
| `skills/registry.py` | Section header regexes | Markdown skill file parsing |
| `graph/moderator.py` | `MENTION_RE` (`@data`, `@skeptic`, `@hm`, `@analyst`) | Explicit syntax command |
| `graph/workers/graph_builder.py` | `ARROW_NORMALIZE_RE`, `_slugify_node` | Whiteboard `A -> B -> C` topology parsing |
| `graph/workers/evidence_recorder.py` | `SENTENCE_SPLIT_RE` | Decimal-safe sentence slicing (`99.99%`) |
| `graph/workers/fact_checker.py` | `VOLUME_RE`, `QPS_CLAIM_RE`, `DAU_CLAIM_RE` | Pure arithmetic ratio checks (DAU vs. QPS) |
| `constants/guardrails.py` + `output_guard.py` | `METRIC_TOKEN_RE`, `INVENTED_SPEC_RE`, `PANEL_DERIVED_RATE_RE`, `MID_INTERVIEW_SCORE_PATTERNS`, `INTERNAL_PROMPT_LEAK_RE`, `CREATE TABLE` DDL fence | Post-LLM contract verification (`OutputGuard` must never depend on an LLM to verify itself) |

### B. REPLACE WITH EXPLICIT UI / API CONTROLS (~15%)
Control-flow actions should be explicit protocol fields, not guessed from chat text:

| Current Regex / Phrase Table | File | Replacement |
|---|---|---|
| `SKIP_TO_SCORECARD_PHRASES`, `EARLY_EXIT_EXACT_RE`, `PROVISIONAL_CONFIRM_RE` | `constants/guardrails.py`, `graph/moderator.py` | Explicit `TurnRequest.action` (`"chat" \| "request_wrap_up" \| "confirm_provisional" \| "advance_stage"`) triggered by Web UI / CLI buttons (with Slot-3 intent fallback for pure-chat/MCP users). |

### C. REPLACE WITH UNIFIED SLOT-3 `TurnAnalyzer` (~65%)
Natural-language intent, topic classification, requirement extraction, and rubric-evidence detection are currently fragmented across 6+ files:

| Current Scattered Rules | File(s) |
|---|---|
| `INJECTION_PATTERNS`, `MANIPULATION_PHRASES`, `OUTSOURCING_PATTERNS`, `STALL_UTTERANCE_RE`, `STALL_PHRASES` | `constants/guardrails.py`, `graph/moderator.py`, `graph/workflow.py` |
| `advance_patterns`, `architect_patterns`, `skeptic_patterns`, `scale_revision_pat` | `graph/moderator.py` |
| `_SELF_ANSWER_AFTER_Q_RE`, `_TECH_CHOICE_RE`, `INQUIRY_STARTERS`, `INQUIRY_PHRASES`, `OUT_OF_BANK_INDICATORS`, `_BANK_TOPIC_CUES`, per-problem `check_consistency_collision()` | `constants/extraction.py`, `graph/workers/extractor.py` |
| ~20 `if "..." in lower:` conversational shortcut branches | `graph/analyst.py`, `graph/workflow.py` (`architect_speaker_node`, `skeptic_speaker_node`) |
| `RUBRIC_CLUES`, `UNARTICULATED_MARKERS`, `articulated_terms` keyword list | `constants/extraction.py`, `graph/workers/evidence_recorder.py`, `tools/hiring_tools.py` |

---

## 2. Target Architecture: One Unified Slot-3 `TurnAnalysis`

Today, live turns make **up to 2 separate Slot-3 LLM calls** (`extractor_extract` + `extractor_bank_router`) *plus* dozens of regex scans. Merging them into **1 single Slot-3 JSON call (`prompts/turn_analyzer.md`)** cuts live Slot-3 calls in half while eliminating scattered NLP regexes:

```text
Candidate Turn (user_message, whiteboard, optional action)
  │
  ├─► [If action != "chat"] Handle explicit UI/API control deterministically (0 LLM calls)
  │
  ├─► [Fast Pre-Check — tiny 3-line hard safety screen only]
  │
  ├─► [Slot 3: TurnAnalyzerWorker — 1 LLM call (temp=0.0) in live mode;
  │    isolated `offline_analyzer.py` ONLY when LLM_PROVIDER=mock or API fails]
  │       Returns Pydantic `TurnAnalysis`:
  │         • intent: normal | prompt_injection | score_manipulation | outsourcing
  │                   | stall | early_exit | confirm_provisional | advance_stage
  │                   | scale_revision | self_answered
  │         • speaker_domain: analyst | architect | skeptic | hiring_manager | neutral
  │         • clarification_topics: [0..3 allowed topic keys | "out_of_bank"]
  │         • scale_estimates / functional / non_functional (each with verbatim `quote`)
  │         • rubric_evidence: [{rubric, quote, is_articulated_tradeoff}]
  │         • conflicts: [{kind, req_a, req_b, summary, quote}]
  │
  └─► [Pure Python Code — THE ONLY DECISION MAKER]
        1. Verify EVERY `quote` verbatim in `user_message` (HIR-002).
        2. Validate `clarification_topics` against frozen session whitelist & resolve verbatim (C1).
        3. `ModeratorNode` evaluates pure-code C6 gates & panel balance over `TurnAnalysis`.
        4. Specialist renders speech via `PanelRenderer` + deterministic `OutputGuard` fence.
        5. `hiring_tools.py` computes C9 belt & scores purely in code from verified evidence.
```

> **Key invariant preserved:** The LLM **classifies and extracts with verbatim quotes**, while **pure Python code verifies every quote, enforces every C6 stage gate, resolves every C1 bank answer, and computes every C9 score.**

---

## 3. Phased Execution Roadmap (Zero-Regression)

### Phase 0 — Explicit Control Actions (`TurnRequest.action`) — ✅ DONE
- **Goal:** Stop guessing control commands via regex when a UI/CLI button or API flag can state them explicitly.
- **Files:** `models/state.py`, `services/interview_service.py`, `mcp/server.py`, `graph/builder.py`, `graph/workflow.py`, `graph/moderator.py`, `scripts/cli_interview.py`.
- **Changes:**
  - Added `TurnAction = Literal["chat", "request_wrap_up", "confirm_provisional", "advance_stage"]` on `TurnRequest`, `candidate_turn` MCP tool, `process_turn()`, and `InterviewGraphState`, plus `/advance`, `/wrap`, `/provisional` CLI commands.
  - Handled explicit actions deterministically via `ModeratorNode._evaluate_explicit_action()` before text inspection while enforcing pure-code C6 stage gates.
- **Verification:** Covered in `backend/tests/test_regex_replacement_phases.py` (`request_wrap_up`, `confirm_provisional`, and C6-gated `advance_stage` with empty chat text).

### Phase 1 — Unified `TurnAnalysis` Schema & `prompts/turn_analyzer.md` — ✅ DONE
- **Goal:** Consolidate `extractor_extract.md` + `extractor_bank_router.md` + intent/domain classification into **1 Slot-3 LLM call** in live mode, and isolate all mock/fallback regexes inside a single dedicated `offline_analyzer.py`.
- **Files:**
  - New: `prompts/turn_analyzer.md`, `models/analysis.py` (`TurnAnalysis`), `graph/workers/turn_analyzer.py`, `graph/workers/offline_analyzer.py`.
  - Updated: `graph/workers/extractor.py` (`apply_turn_analysis`, `resolve_bank_from_analysis`, strict verbatim quote & bank whitelist gates), `graph/workers/__init__.py`, `graph/builder.py` (accumulates `turn_analysis_usage` into `sessionTokensUsed`), `prompts/README.md`, `tests/test_prompts.py`.
- **Verification:** Live workflow executes strictly **1** Slot-3 LLM call per turn (down from 2); `LLM_PROVIDER=mock`, `budgetDegraded`, and obvious jailbreaks burn `0` LLM calls via `offline_analyzer.py`.

### Phase 2 — Refactor `ModeratorNode` & `workflow.py` to Consume `TurnAnalysis` — ✅ DONE
- **Goal:** Remove inline NLP regex tables from `moderator.py` and `workflow.py`.
- **Files:** `graph/moderator.py`, `graph/workflow.py`, `constants/guardrails.py`.
- **Changes:**
  - Passed `turn_analysis: TurnAnalysis` from `pre_turn_workers_node` into `moderator.decide(...)` and `hiring_manager_speaker_node`.
  - Removed inline `INJECTION_PATTERNS`, `MANIPULATION_PHRASES`, `OUTSOURCING_PATTERNS`, `SKIP_TO_SCORECARD_PHRASES`, `EARLY_EXIT_EXACT_RE`, `PROVISIONAL_CONFIRM_RE`, `scale_revision_pat`, `advance_patterns`, `architect_patterns`, `skeptic_patterns`, `wrap_triggers`, `STALL_UTTERANCE_RE`, and `STALL_PHRASES` from `moderator.py` and `workflow.py`.
  - Kept `MENTION_RE` (`@data`, `@skeptic`, `@hm`, `@analyst`), C6 stage gates, `activeScenario`, and panel balance 100% pure code.
- **Verification:** Paraphrased injections, stalls, outsourcing, early exits, scale revisions, and domain routing work purely from `TurnAnalysis` with zero regex keywords; mock CI parity stays 100%.

### Phase 3 — Clean Up `analyst.py` & Specialist Hardcoded Dialogue Branches — ✅ DONE
- **Goal:** Shrink the duplicated bank disclosure and `if "..." in lower:` branches in `analyst.py` and eliminate duplicate Slot-3 extractor calls inside Analyst.
- **Files:** `graph/analyst.py`, `graph/workers/extractor.py`, `graph/workflow.py`.
- **Changes:**
  - Unified all 6 duplicated/kata-specific `answer_from_bank` branches in `analyst.py` into ONE generic `_record_bank_disclosure_into_state` + `_format_bank_disclosure_reply` path across all katas.
  - Passed `turn_analysis` into `analyst_node.process(...)` to avoid re-running Slot-3 extraction; live bank disclosures render in persona voice through Slot 1 + `OutputGuard` while `mock`/degraded mode uses verbatim deterministic fallback.
  - Deduplicated `_BANK_TOPIC_CUES`, `is_self_answered_question`, and `OUT_OF_BANK_INDICATORS` to single sources of truth.
- **Verification:** `analyst.py` shrank by ~180 net lines; all 4 katas (`url-shortener`, `notification-service`, `news-feed`, `vietnam-toll-network`) share one kata-agnostic bank handler.

### Phase 4 — Semantic Evidence & Problem-Agnostic Collisions — ✅ DONE
- **Goal:** Eliminate brittle keyword-only evidence capture (`RUBRIC_CLUES`) in live mode and hardcoded per-problem collision `if` statements (`check_consistency_collision`).
- **Files:** `graph/workers/evidence_recorder.py`, `graph/workers/extractor.py`, `graph/workflow.py`, `tools/hiring_tools.py`.
- **Changes:**
  - In live mode, `EvidenceRecorderWorker` ingests `TurnAnalysis.rubric_evidence` **only after** `verify_quote(item.quote, state.messages)` and `_is_substantive_snippet(...)` pass in pure Python, requiring `is_articulated_tradeoff=True` for trade-off credit (`EC-015`).
  - `TurnAnalyzerWorker` dynamically injects the active session's `consistency_collisions` into `prompts/turn_analyzer.md` (`collisions_json`), and `extractor_worker.check_consistency_collision` / `check_basis_reconciliation` / `check_stability` consume verified `TurnAnalysis.conflicts` for ANY problem JSON without Python hardcodes.
- **Verification:** Fabricated quotes and buzzword stuffing are blocked in pure code; custom synthetic problems trigger Architect `probe_consistency` automatically with zero Python edits.

---

## 4. Net Impact Summary

| Metric | Before (Current) | After (Phases 0–4) |
|---|---|---|
| Live Slot-3 LLM calls / turn | Up to 2 (`extract` + `bank_router`) | **1** unified `TurnAnalyzer` call |
| Natural-language regexes in core logic | ~50+ scattered across 6 files | **0 in live flow** (isolated to `offline_analyzer.py` for CI `mock` fallback only) |
| Post-LLM `OutputGuard` speed & determinism | Pure code (`0ms`) | **Unchanged (`0ms`, pure code)** |
| Adding a new problem kata | Often needs new regexes in `extraction.py` / `extractor.py` | **JSON-only** (zero Python regex edits) |
| Overlap with `EDGE_CASE_EXECUTION_PLAN.md` | Stages 3–5 pending | Directly solves `EC-015` (anti-farming + `news-feed` collisions) and simplifies `EC-017` (language handling) |
