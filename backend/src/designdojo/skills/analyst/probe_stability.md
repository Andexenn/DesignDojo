# Skill: `probe_stability`

**Agent:** `analyst` (Kenshi 剣士 — Product Owner)  
**Stage:** `CLARIFYING`

---

## 1. Trigger
* **Signal (Code-Detected):** The conflict detector worker identifies that a candidate's newly stated requirement directly contradicts their own previous statement in `InterviewState.messages`.
* **Pre-condition:** Detected tension between Turn $X$ and Turn $Y$ statements.

---

## 2. Constrained Dialogue Moves
1. Juxtapose the two statements, using an **exact verbatim quote** from the transcript ledger for the earlier statement.
2. Demand that the candidate resolve which of the two contradictory positions holds.

---

## 3. Sample Line (Mined from [TP-002](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptb-002.jsonl))
> *"In turn 2 you stated 'single-region hosting is acceptable', but now you're requiring active-active multi-region failover. Which commitment holds for our MVP?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)** & **C4 (Verbatim Transcript Quotes)**.
* **Invariant:** Quotes must be pulled character-exact from the transcript ledger. Paraphrasing or drifting the candidate's words is strictly forbidden to prevent blaming the candidate for statements they never uttered. Word cap $\le 60$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [TP-url-shortener-ptb-002.jsonl](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptb-002.jsonl) Turn 5.
* **Regression Case:** `REQ-002` (handling scope reversals and volatile assumptions).
