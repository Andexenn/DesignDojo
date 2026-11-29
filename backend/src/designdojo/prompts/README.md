# DesignDojo Centralized Prompts

All LLM prompts live here as plain, human-readable Markdown files (with YAML frontmatter).
Python code never hardcodes system prompts — it loads and renders them via `prompt_registry.render("<id>", ...)`.

> **Core Rule:** **Code decides. The LLM renders.**  
> Prompts only instruct the LLM *how to phrase* a code-decided intent inside the C1 / C2 / C9 contract. Routing, stage gates (C6), difficulty, and scoring (C9) happen strictly in Python code.

---

## Prompt Catalog

| File | Prompt ID | LLM Slot | Static Prefix? | Word Cap |
|---|---|---|---|---|
| `shared_contract.md` | *(via `{{shared_contract}}`)* | Shared | 100% static across all agents | — |
| `analyst.md` | `analyst` | Slot 1 (Live Speech) | 100% static per session | 80 words |
| `architect.md` | `architect` | Slot 1 (Live Speech) | 100% static per session | 120 words |
| `skeptic.md` | `skeptic` | Slot 1 (Live Speech) | 100% static per session | 120 words |
| `moderator.md` | `moderator` | Slot 1 (Live Speech) | 100% static per session | 60 words |
| `scorecard_narrative.md` | `scorecard_narrative` | Slot 2 (Post-Session) | 100% static | 55 words |
| `extractor_extract.md` | `extractor_extract` | Slot 3 (Legacy Worker JSON) | 100% static | 150 words |
| `extractor_bank_router.md` | `extractor_bank_router` | Slot 3 (Legacy Worker JSON) | 100% static per session | 50 words |
| `turn_analyzer.md` | `turn_analyzer` | Slot 3 (Unified Turn Analyzer) | 100% static per stage | 350 words |
| `input_translator.md` | `input_translator` | Slot 3 (Input Translator) | 100% static | 200 words |

---

## Prefix-Cache + Just-In-Time Architecture (All 4 Live Panel Agents)

Every live call (`analyst`, `architect`, `skeptic`, `moderator`) separates **static prefix** from **volatile turn context** so KV prompt caches stay intact turn after turn:

1. **`system` message (100% static between compactions):**
   - `{{shared_contract}}` + `### SESSION BRIEF (STATIC)` (identical leading prefix across *all* 4 agents in a session!)
   - Persona role & contract rules
   - Optional `### COMPACTED PRIOR CONTEXT` (only changes when episodic compaction fires)
   - On Anthropic, tagged with `cache_control: {"type": "ephemeral"}` (`LLM_ENABLE_PROMPT_CACHING=true`).
2. **History messages (append-only):**
   - Uncompacted turns starting at `state.memory.compacted_up_to_index` (no per-turn sliding window).
3. **Final `user` message (volatile turn tail):**
   - `### CURRENT TURN STATE` / `### CURRENT TURN INTENT`
   - `### JUST-IN-TIME BANK DISCLOSURE` (only when `match_bank` matched a frozen entry)
   - `### ACTIVE SKILL DIRECTIVE` (only the 1 code-triggered Layer-1 skill)
   - `### CODE-DECIDED INTENT ANCHOR` (for `architect`, `skeptic`, `moderator`)
   - `### CANDIDATE MESSAGE`

---

## Editing or Overriding Prompts

- **Edit directly:** modify any `.md` file in this folder. Placeholders use `{{variable_name}}` syntax and are validated fail-fast by `PromptRegistry.render(...)`.
- **Override via config:** set `PROMPTS_DIR=/path/to/custom/prompts` in `.env` to load an alternate prompt pack without modifying code.
