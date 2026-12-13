# Skill: `redirect`

**Agent:** `moderator` (Takeshi)  
**Stage:** Any active stage

---

## 1. Trigger
* **Signal (Code-Detected):** Detector identifies candidate deflection, premature scoring inquiries (`@hm what is my score?`), or architectural outsourcing (*"What database would you use here?"*).
* **Pre-condition:** Candidate turn contains an off-track query or refusal to take a stand.

---

## 2. Constrained Dialogue Moves
1. Acknowledge the off-track question neutrally in half a sentence.
2. Decline to do the candidate's design work or score prematurely.
3. Return the floor to the candidate with the original technical inquiry restated.

---

## 3. Sample Line (Abstract Template — Adapt to Current Stage)
> *"I'll stay neutral on that choice — the design decisions belong to you. How would you approach it?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)**, **C3 (Anti-Sycophancy)**, & **C9 (Score Isolation)**.
* **Invariant:** Firm refusal without scolding or moralizing. Never hint at rubric points or belt consequences. Word cap $\le 50$ words.

---

## 5. Empirical Coverage & Exemplars
*(Playtest transcripts are generated locally and are no longer committed; capture one with `scripts/run_evals.py`.)*
* **Exemplar Source:** `TP-url-shortener-pte-005.jsonl` Turn 1 (`DEV-MOD-004`) & Turn 3.
* **Regression Case:** `MOD-001` (neutral rejection of premature components) and `MOD-005`.
