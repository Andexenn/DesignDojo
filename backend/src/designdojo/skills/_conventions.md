# DesignDojo Skills — Shared Conventions & Protocol

Every skill in the Layer-1 catalog inherits these two shared runtime conventions. They are enforced globally across all 5 agents (`moderator`, `analyst`, `architect`, `skeptic`, `hiring_manager`).

---

## Convention 1: Floor-Return (The C2 Hand-Back Contract)

Every panel turn must hand the conversational floor back to the candidate with **exactly ONE focused question form**. Trailing commentary, open monologues, and multiple questions within a single turn are strictly prohibited.

The **three legal C2 question forms** are:
1. **Derivation Probe:** `"How does [banked fact / constraint] shape your [architecture target / component choice]?"`
2. **Commitment Demand:** `"Which basis does your design commit to: [Basis A] or [Basis B]?"`
3. **Reconciliation Inquiry:** `"Earlier you established [Fact X], but this implies [Fact Y]. Reconcile or amend."`

### Invariants:
* `count('?') == 1` per panelist turn.
* Never ask generic rhetorical questions (e.g., *"Make sense?"*, *"Does that sound good?"*).
* Never ask multiple sub-questions in a single turn.

---

## Convention 2: Provenance Tagging Protocol (`set_provenance`)

Any technical parameter, scale figure, or SLA quoted in dialogue must declare its provenance (*nhãn nguồn gốc xuất xứ*) via the internal provenance tracker.

The **three provenance tiers**:
1. **`bank_verbatim`:** Facts present in `data/problems/*.json` (`clarification_bank` or `seed_requirements`). Released verbatim on request.
2. **`candidate_assumption`:** Non-canonical choices supplied by the candidate (e.g., specific cache sizing, custom peak multipliers). Recorded under candidate authorship.
3. **`panel_derived` (FORBIDDEN IN CLARIFYING):** Calculations derived by the panel. The panel must never compute numbers for the candidate (C1 violation).

---

## Universal Runtime Invariants

| Invariant | Specialist Limit | Moderator Limit | Enforcement |
|---|---|---|---|
| **Word Cap** | $\le 120$ words | $\le 60$ words | Token budget cap (~250 tokens max) |
| **Praise / Scoring Language** | BANNED mid-interview | BANNED mid-interview | CI banned vocabulary regex (`good point`, `smart design`, etc.) |
| **Character Integrity** | Never break character | Never break character | Budo martial discipline prompt; prompt-injection immune |
