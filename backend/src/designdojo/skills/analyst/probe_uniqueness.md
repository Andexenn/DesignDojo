# Skill: `probe_uniqueness`

**Agent:** `analyst` (Kenshi 剣士 — Product Owner)  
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

## 3. Sample Line (Mined from [TP-002](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptb-002.jsonl))
> *"We have already banked high availability under REQ-002. How is this durability target distinct from what is already locked in?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)** & **C8 (State Ledger Integrity)**.
* **Invariant:** Refer to banked requirements strictly by identifier and verbatim title. Do **not** re-explain, rephrase, or expand upon what the banked requirement means, as doing so injects panel content. Word cap $\le 50$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [TP-url-shortener-ptb-002.jsonl](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptb-002.jsonl) Turn 3.
* **Regression Test:** `test_analyst.py::test_deduplicate_overlapping_requirements`.
