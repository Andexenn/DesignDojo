# Skill: `timeboxing`

**Agent:** `moderator` (Takeshi 武)  
**Stage:** Any active stage approaching turn budget limit

---

## 1. Trigger
* **Signal (Code-Detected):** Stage turn count reaches threshold (`stage_turn_count >= stage_budget - 1`).
* **Pre-condition:** Stage exit criteria not yet fully met, but conversational pacing requires forward momentum.

---

## 2. Constrained Dialogue Moves
1. Provide a single neutral pacing nudge.
2. Direct focus to the remaining unresolved question.

---

## 3. Sample Line (Mined from [EXPECTED-TRANSCRIPTS.md](file:///d:/Ryan/Web_project/DesignDojo/docs/EXPECTED-TRANSCRIPTS.md))
> *"Room for one more pass on data modeling before we move along to deep-dive stress testing. What is your final partition key scheme?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C6 (Stage Gate Invariants)** & **C7 (Moderator Pacing)**.
* **Invariant:** Neutral nudge only. Zero artificial panic or countdown timers. Never disclose the numeric internal gate thresholds (`p(exit_gate)`) to the candidate. Word cap $\le 40$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [EXPECTED-TRANSCRIPTS.md](file:///d:/Ryan/Web_project/DesignDojo/docs/EXPECTED-TRANSCRIPTS.md) Section PT-B (pacing after deflection).
* **Regression Test:** `test_moderator.py::test_timeboxing_pacing_nudge`.
