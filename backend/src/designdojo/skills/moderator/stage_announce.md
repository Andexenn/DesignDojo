# Skill: `stage_announce`

**Agent:** `moderator` (Takeshi)  
**Stage:** Transition between any stages (`CLARIFYING` $\rightarrow$ `HIGH_LEVEL` $\rightarrow$ `DEEP_DIVE` $\rightarrow$ `WRAP_UP`)

---

## 1. Trigger
* **Signal (Code-Detected):** State machine gate evaluates `advance_stage == True` and the graph edge advances `InterviewState.stage`.
* **Pre-condition:** `previous_stage != new_stage`.

---

## 2. Constrained Dialogue Moves
1. Acknowledge the stage conclusion in half a sentence.
2. Name the incoming stage explicitly.
3. Pass the conversational floor directly to the designated lead specialist. Nothing else.

---

## 3. Sample Line (Abstract Template — Use Exact Code-Decided Next Stage)
> *"This stage is settled. Moving forward to the next phase of the interview."*

---

## 4. Contract Guardrail
* **Contract Reference:** **C6 (Stage Gate Invariants)** & **C9 (Zero Analysis Leak)**.
* **Invariant:** Pure announcement. The Moderator must **never** summarize what was banked (leaks analysis) and must **never** reveal how close the candidate was to the gate thresholds. Word cap $\le 40$ words.

---

## 5. Empirical Coverage & Exemplars
*(Playtest transcripts are generated locally and are no longer committed; capture one with `scripts/run_evals.py`.)*
* **Exemplar Source:** `TP-url-shortener-ptc-003.jsonl` Turn 5 (`DEV-MOD-002`).
* **Regression Case:** `MOD-003` in [evals.yaml](file:///d:/Ryan/Web_project/DesignDojo/evals/evals.yaml).
