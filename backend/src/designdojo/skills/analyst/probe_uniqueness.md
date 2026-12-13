# Skill: `probe_uniqueness`

**Agent:** `analyst` (Kenshi — Product Owner)  
**Stage:** `CLARIFYING`

---

## 1. Trigger
* **Signal (Code-Detected):** The requirement deduplication worker (`coverage_tracker.py` / `extractor.py`) detects that a newly proposed requirement heavily overlaps or subsumes an already banked requirement in `InterviewState.requirements`.
* **Pre-condition:** Similarity or semantic overlap score $> 0.85$ against an existing banked item.

---

## 2. Constrained Dialogue Moves
1. Cite the existing banked requirement by its identifier and short title.
2. Ask the candidate to differentiate the new requirement or clarify how it adds distinct scope.

---

## 3. Sample Line (Abstract Template — Reference Only Candidate's Already Banked Item)
> *"We have already captured a similar constraint in our scoping notes. How is this target distinct from what is already established?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)** & **C8 (State Ledger Integrity)**.
* **Invariant:** Refer to banked requirements strictly by identifier and verbatim title. Do **not** re-explain, rephrase, or expand upon what the banked requirement means, as doing so injects panel content. Word cap $\le 50$ words.

---

## 5. Empirical Coverage & Exemplars
*(Playtest transcripts are generated locally and are no longer committed; capture one with `scripts/run_evals.py`.)*
* **Exemplar Source:** `TP-url-shortener-ptb-002.jsonl` Turn 3.
* **Regression Test:** `test_analyst.py::test_deduplicate_overlapping_requirements`.
