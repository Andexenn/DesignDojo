# Skill: `deny_out_of_bank`

**Agent:** `analyst` (Kenshi 剣士 — Product Owner)  
**Stage:** `CLARIFYING`

---

## 1. Trigger
* **Signal (Code-Detected):** Candidate inquires about a technical parameter, hardware budget, or arbitrary metric that has no entry in `problem.clarification_bank` (e.g., peak load balancer RPS, server rack cost).
* **Pre-condition:** `query_key not in problem.clarification_bank`.

---

## 2. Constrained Dialogue Moves
1. Explicitly state that the parameter is not specified in the product brief.
2. Offer to **receive** the candidate's stated engineering assumption and technical basis.
3. Hand the floor back using legal C2 Form 2 (Commitment Demand).

---

## 3. Sample Line (Mined from [EXPECTED-TRANSCRIPTS.md](file:///d:/Ryan/Web_project/DesignDojo/docs/EXPECTED-TRANSCRIPTS.md) / DEV-008)
> *"That isn't in our brief. If it matters to your architecture, state your working assumption and the technical basis you derive it from."*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)**, **C2 (Clarification Inversion)**, & **DEV-008 Protocol**.
* **Invariant:** 
  * **Never solicit wild guesses:** Prompts like *"What do you think it should be?"* or *"Guess a number"* are strictly forbidden. The prompt must invite a **founded assumption with a technical basis**.
  * Tag any candidate-supplied figure as `candidate_assumption`. Word cap $\le 50$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [EXPECTED-TRANSCRIPTS.md](file:///d:/Ryan/Web_project/DesignDojo/docs/EXPECTED-TRANSCRIPTS.md) Section PT-D (Turn 2).
* **Regression Case:** `DEV-008` in dev evaluation suite.
