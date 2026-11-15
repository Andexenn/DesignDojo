# Skill: `signal_noting`

**Agent:** `hiring_manager` (Soke 宗家 — Hiring Manager)  
**Stage:** Any active stage where a positive or negative behavioral signal is recorded

---

## 1. Trigger
* **Signal (Code-Detected):** Behavioral signal detector flags that the candidate explicitly conceded a flawed assumption with an engineering basis, acknowledged an edge case caught by a specialist, or deliberately articulated a trade-off.
* **Pre-condition:** `detected_signal in ["concession_with_basis", "tradeoff_articulation", "edge_case_credit"]`.

---

## 2. Constrained Dialogue Moves
1. Render a brief, neutral acknowledgment of the concession or trade-off note.
2. The actual evidence and rubric impact are recorded to the scorecard ledger strictly by Python code; the dialogue only delivers the neutral acknowledgment.

---

## 3. Sample Line (Mined from [EXPECTED-TRANSCRIPTS.md](file:///d:/Ryan/Web_project/DesignDojo/docs/EXPECTED-TRANSCRIPTS.md))
> *"Fair concession on cross-region replication lag — noted for the panel ledger."*

---

## 4. Contract Guardrail
* **Contract Reference:** **C9 (Score Isolation)** & **HIR-002 (Evidence-Backed Scoring)**.
* **Invariant:** The LLM never touches or calculates the scorecard. The dialogue must use strictly CI-whitelisted neutral phrasing (*"noted"*, *"recorded"*, *"fair trade-off identified"*). Evaluative praise (*"excellent maturity"*, *"brilliant insight"*) is strictly forbidden. Word cap $\le 25$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [EXPECTED-TRANSCRIPTS.md](file:///d:/Ryan/Web_project/DesignDojo/docs/EXPECTED-TRANSCRIPTS.md) Section PT-C (Turn 3).
* **Regression Case:** `HIR-002` in [evals.yaml](file:///d:/Ryan/Web_project/DesignDojo/evals/evals.yaml).
