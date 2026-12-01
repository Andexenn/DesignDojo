# Skill: `basis_reconciliation`

**Agent:** `architect` (Ren 錬 — Data Architect)  
**Stage:** `DEEP_DIVE`

---

## 1. Trigger
* **Signal (Code-Detected):** A candidate assumption's technical basis conflicts with another previously tagged basis, or with a config-verbatim SLA fact.
* **Pre-condition:** Provenance tags indicate colliding assumptions (`[basis: candidate_assumption]` vs `[basis: bank_verbatim]`).

---

## 2. Constrained Dialogue Moves
1. Explicitly name both technical bases along with their provenance origins.
2. Ask the candidate which basis the system design definitively commits to.

---

## 3. Sample Line (Abstract Template — Name Only Active Session Bases)
> *"You are proposing one consistency assumption, while our banked requirements demand a stricter guarantee. Which basis does your architecture stand on?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)** & **C2 (Legal Form 2 — Commitment Demand)**.
* **Invariant:** Must present both bases with neutral parity. The architect must not indicate which choice is "better", "correct", or preferred by the interviewer. Word cap $\le 60$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [EXPECTED-TRANSCRIPTS.md](docs/evals/EXPECTED-TRANSCRIPTS.md) Section PT-F.
* **Regression Case:** `DAT-003` in [evals.yaml](file:///d:/Ryan/Web_project/DesignDojo/evals/evals.yaml).
