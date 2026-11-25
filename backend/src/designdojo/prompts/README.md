# DesignDojo Centralized Prompts

All LLM prompts live here as plain, human-readable Markdown files (with YAML frontmatter).
Python code never hardcodes system prompts — it loads and renders them via `prompt_registry.render("<id>", ...)`.

> **Core Rule:** **Code decides. The LLM renders.**  
> Prompts only instruct the LLM *how to phrase* a code-decided intent inside the C1 / C2 / C9 contract. Routing, stage gates (C6), difficulty, and scoring (C9) happen strictly in Python code.

---

## Prompt Catalog

| File | Prompt ID | LLM Slot | Persona / Purpose | Word Cap |
|---|---|---|---|---|
| `shared_contract.md` | *(included via `{{shared_contract}}`)* | Shared | Universal Budo tone + C1 / C2 / C9 rules | — |
| `analyst.md` | `analyst` | Slot 1 (Live Speech) | Requirements Analyst (*Kenshi 剣士*) — Product Owner in `CLARIFYING` | 80 words |
| `architect.md` | `architect` | Slot 1 (Live Speech) | Data Architect (*Kaji-shi 鍛冶師*) — Storage, schema, partitioning, CAP | 120 words |
| `skeptic.md` | `skeptic` | Slot 1 (Live Speech) | Scalability Skeptic (*Kumite 組手*) — Failure drills, spikes, caching | 120 words |
| `moderator.md` | `moderator` | Slot 1 (Live Speech) | Moderator (*Sensei 道場主*) — Neutral stage announcements & redirects | 60 words |
| `scorecard_narrative.md` | `scorecard_narrative` | Slot 2 (Post-Session) | Hiring Manager (*Shihan 師範*) — Short coaching prose around code scores | 55 words |

---

## Layout Convention (Prefix-Cache Friendly + Just-In-Time)

Every live persona prompt is ordered from **most static -> most volatile** and uses **Just-In-Time (JIT)** context loading:
1. **Role & Persona** (static)
2. **`{{shared_contract}}` & Role Rules** (static)
3. **Problem Brief & Available Topic Labels** (static per session — raw `clarification_bank` answers are **not** dumped upfront)
4. **Current Turn State** (stage, banked requirements, whiteboard — at the bottom)
5. **Just-In-Time Runtime Blocks** (injected only on the turns they apply):
   - `### COMPACTED PRIOR CONTEXT` (only after episodic compaction fires)
   - `### JUST-IN-TIME BANK DISCLOSURE` (only the 1 matched verbatim answer + provenance when the candidate asks an in-bank question)
   - `### ACTIVE SKILL DIRECTIVE` (only the 1 code-triggered Layer-1 skill for the current turn)

---

## Editing or Overriding Prompts

- **Edit directly:** modify any `.md` file in this folder. Placeholders use `{{variable_name}}` syntax and are validated fail-fast by `PromptRegistry.render(...)`.
- **Override via config:** set `PROMPTS_DIR=/path/to/custom/prompts` in `.env` to load an alternate prompt pack without modifying code.
