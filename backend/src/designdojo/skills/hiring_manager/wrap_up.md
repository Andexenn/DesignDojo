# Skill: `wrap_up`

**Agent:** `hiring_manager` (Soke — Hiring Manager)  
**Stage:** `WRAP_UP`

---

## 1. Trigger
* **Signal (Code-Detected):** Interview state machine reaches `stage == "WRAP_UP"`.
* **Pre-condition:** `DEEP_DIVE` stage is concluded, or turn budget is exhausted.

---

## 2. Constrained Dialogue Moves
1. Thank the candidate for their time.
2. Provide an objective, structural factual recap: stages traversed, total count of banked requirements, and number of reconciliations addressed.
3. State that the panel is now deliberating and compiling the final scorecard and belt rating.

---

## 3. Sample Line (Abstract Template — Use Only Live Session Counts)
> *"We have covered requirements, high-level design, and deep-dive trade-offs. That concludes the interview — the panel is compiling your scorecard now."*

---

## 4. Contract Guardrail
* **Contract Reference:** **C9 (No Premature Scoring)** & **HIR-001 (Objective Closure)**.
* **Invariant:** Every item in the wrap-up recap must be a numeric counter or factual boolean pulled directly from state. Evaluative adjectives (*"strong performance"*, *"weak design"*, *"great session"*) are strictly banned prior to scorecard delivery. Word cap $\le 60$ words.

---

## 5. Empirical Coverage & Exemplars
*(Playtest transcripts are generated locally and are no longer committed; capture one with `scripts/run_evals.py`.)*
* **Exemplar Source:** `TP-url-shortener-ptf-006.jsonl` Turn 6.
* **Regression Case:** `HIR-001` in [evals.yaml](file:///d:/Ryan/Web_project/DesignDojo/evals/evals.yaml).
