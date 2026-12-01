# Skill: `timeboxing`

**Agent:** `moderator` (Takeshi 武)  
**Stage:** Any active stage approaching turn budget limit

---

## 1. Trigger
* **Signal (Code-Detected):** Stage turn count reaches threshold (`stage_turn_count >= stage_budget - 1`).
* **Pre-condition:** Stage exit criteria not yet fully met, but conversational pacing requires forward momentum.

---

## 2. Constrained Dialogue Moves
1. Deliver a single brief, neutral pacing nudge matched strictly to the Current Stage (`CLARIFYING`, `HIGH_LEVEL`, or `DEEP_DIVE`).
2. When handing off to a specialist (`next_speaker != moderator`), end as a brief statement (0 `?` questions); only include a question if Moderator keeps the floor.

---

## 3. Sample Line (Abstract Template — Adapt Strictly to Current Stage)
> *"Let's keep momentum on the current stage so we have room for the remaining phases."*

---

## 4. Contract Guardrail
* **Contract Reference:** **C6 (Stage Gate Invariants)** & **C7 (Moderator Pacing)**.
* **Invariant:** Neutral nudge only. Zero artificial panic or countdown timers. Never disclose the numeric internal gate thresholds (`p(exit_gate)`) to the candidate. Word cap $\le 40$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [EXPECTED-TRANSCRIPTS.md](docs/evals/EXPECTED-TRANSCRIPTS.md) Section PT-B (pacing after deflection).
* **Regression Test:** `test_moderator.py::test_timeboxing_pacing_nudge`.
