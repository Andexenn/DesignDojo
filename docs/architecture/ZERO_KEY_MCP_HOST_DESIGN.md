# Future Enhancement: Zero-Key MCP Host-LLM Mode (Host-as-Renderer + Slot-3 Passthrough)

> **Status:** Planned / Backlog Idea  
> **Goal:** Let users install `designdojo` and run full semantic interviews directly inside **Claude Desktop, Cursor, or Antigravity** with **zero API keys** (`$0` BYOK setup), leveraging the host coding agent's own LLM for **Slot 3 (extraction/routing)** and **Slot 1 (speech rendering)** while keeping **100% of state, gates, bank facts, and scoring in DesignDojo's pure Python code**.

---

## 1. Motivation

Today, running `designdojo mcp` without an API key works cleanly (`llm_provider="auto"` falls back to `"mock"`), **but**:
- `extractor.py` skips `_run_llm_extraction()` and `_classify_bank_topic_with_llm()`, falling back to offline regex/keywords.
- `analyst.py` and `panel_renderer.py` skip live LLM speech phrasing, returning deterministic drafts or canned mock lines.

Because DesignDojo already separates **"Code decides. The LLM renders."**, an MCP host (Claude Desktop, Antigravity, Cursor) can supply **both** LLM slots without requiring a separate API key or MCP Sampling approval popups.

---

## 2. Proposed Zero-Key Architecture (Single Round-Trip per Turn)

```text
Candidate talks to Claude Desktop / Cursor / Antigravity
  │
  ├─► [Host LLM = Slot 3] Calls MCP tool `candidate_turn(...)` with optional structured fields:
  │       - session_id, user_message, whiteboard
  │       - extracted_constraints: {scale_estimates, functional, non_functional} (verbatim quotes)
  │       - clarification_topic: "<allowed_topic | out_of_bank | none>"
  │
  ├─► [DesignDojo Python = Pure Code Brain]
  │       1. Verifies EVERY quote in `extracted_constraints` via `_apply_verified_llm_items(...)`
  │          (rejects hallucinated quotes automatically; falls back to regex if omitted).
  │       2. Validates `clarification_topic` against the session's frozen `valid_topics` whitelist
  │          and looks up the verbatim bank answer + provenance in code.
  │       3. Runs FactChecker, ModeratorNode (C6 gates & routing), HiringManager (pure-code C9
  │          scoring), MemoryCompactor, and SQLite InterviewCheckpointer.
  │       4. When `settings.resolve_provider() == "mock"`, returns a structured `render_directive`
  │          payload (`speaker`, `persona_rules`, `intent_draft`, `verbatim_bank_answer`,
  │          `active_skill`, C1/C2/C9 constraints, word cap).
  │
  └─► [Host LLM = Slot 1] Speaks in-character following `render_directive`.
```

---

## 3. Files to Touch When Implementing

1. **`backend/src/designdojo/mcp/server.py`**
   - Return `valid_topics` from `start_interview(...)` so the host LLM knows the frozen whitelist for `clarification_topic`.
   - Extend `candidate_turn(...)` with optional `extracted_constraints: dict[str, Any] | None = None` and `clarification_topic: str | None = None`.
   - When running without a backend API key (`settings.resolve_provider() == "mock"`), attach a `render_directive` object to the response guiding the host LLM to render in-character under C1/C2/C9.
   - Update `mcp_server.instructions` to explain both Slot-3 extraction arguments and Slot-1 `render_directive` rules cleanly.

2. **`backend/src/designdojo/models/state.py` & `backend/src/designdojo/services/interview_service.py`**
   - Allow optional `host_extracted_constraints` and `host_clarification_topic` on `TurnRequest` (or pass through `process_turn` → `InterviewGraphState`).

3. **`backend/src/designdojo/graph/workers/extractor.py`**
   - In `process(...)`: if `host_extracted_constraints` is supplied, run `_apply_verified_llm_items(...)` directly (still enforcing strict `_is_valid_verbatim_quote` checks!), skipping the internal LLM call.
   - In `match_bank(...)`: if `host_clarification_topic` is supplied and valid (`in valid_topics` or `"out_of_bank"` / `"none"`), resolve directly via `_resolve_bank_topic(...)`.

4. **Tests (`backend/tests/test_mcp.py`)**
   - Verify host-supplied `extracted_constraints` are banked when quotes are verbatim and **rejected** when hallucinated.
   - Verify host-supplied `clarification_topic` returns verbatim bank answers or `deny_out_of_bank`.
   - Verify `render_directive` is included in zero-key mode and omitted (or optional) when BYOK is configured.

---

## 4. Known Trade-Offs vs. BYOK Mode

| Dimension | Zero-Key MCP Host Mode | BYOK Mode (API key in `.env` / `config.json`) |
|---|---|---|
| **Setup & Cost** | Zero API key, `$0` extra billing | User supplies OpenRouter / Anthropic / OpenAI / Gemini / Ollama |
| **Slot 3 (Extraction & Topic Routing)** | Hard-verified in Python (`_is_valid_verbatim_quote` + `valid_topics` whitelist) | Hard-verified in Python |
| **C6 Gates, Difficulty, C9 Scoring** | 100% pure Python code | 100% pure Python code |
| **Slot 1 `OutputGuard` Enforcement** | **Soft-enforced** (Host LLM renders after tool returns) | **Hard-enforced** in Python before user sees text |

*(Alternative: **MCP Sampling** `sampling/createMessage` would restore hard Python `OutputGuard` on Slot 1, and can be added later as an opt-in path once major MCP hosts support silent sampling without per-turn confirmation popups.)*
