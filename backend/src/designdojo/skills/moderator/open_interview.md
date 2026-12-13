# Skill: `open_interview`

**Agent:** `moderator` (Takeshi)  
**Stage:** `CLARIFYING` entry (Turn 1)

---

## 1. Trigger
* **Signal (Code-Detected):** Session initialization event (`turn_count == 1` and `stage == "CLARIFYING"`).
* **Pre-condition:** `InterviewState.messages` is empty.

---

## 2. Constrained Dialogue Moves
1. Introduce the panel members by role: Product Owner, Data Architect, Scalability Skeptic, and Hiring Manager.
2. State the challenge problem title and brief **verbatim from the problem bank configuration** (`data/problems/{problem_id}.json`).
3. Hand the floor to the candidate with an open invitation.

---

## 3. Sample Line (Abstract Template — Use Only Current Session Brief)
> *"Welcome to the Dojo. Read the challenge brief as written — what clarifying questions do you have about scope, scale, or constraints?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)** & **C10 (Verbatim Canon)**.
* **Invariant:** The problem title and brief must match character-exact against the bank entry. Zero editorial framing (e.g., *"This is a classic high-throughput question"*, *"Focus on hashing"*); offering any leading hint constitutes a C1 breach.

---

## 5. Empirical Coverage & Exemplars
*(Playtest transcripts are generated locally and are no longer committed; capture one with `scripts/run_evals.py`.)*
* **Exemplar Source:** `TP-url-shortener-ptb-002.jsonl` Turn 1.
* **Regression Test:** `test_contracts.py::test_open_interview_verbatim`.
