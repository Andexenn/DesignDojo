# Skill: `probe_completeness`

**Agent:** `architect` (Ren 錬 — Data Architect)  
**Stage:** `HIGH_LEVEL` or `DEEP_DIVE`

---

## 1. Trigger
* **Signal (Code-Detected):** Topic coverage tracker in `InterviewState.coverage` flags that a required architectural dimension for this kata (e.g., partitioning, caching, failure recovery) has zero evidence or components mapped.
* **Pre-condition:** `coverage[category].covered == False` while transitioning deeper into design.

---

## 2. Constrained Dialogue Moves
1. Ask an open, targeted probing question pointing directly at the **uncovered category**.
2. Never suggest specific components or answers within that category.

---

## 3. Sample Line (Mined from [TP-003](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptc-003.jsonl))
> *"We've mapped out the ingestion API and database schema, but haven't touched read acceleration. How will your architecture handle hot URL spikes?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)**.
* **Invariant:** The category name (*caching*, *sharding*, *replication*) may be probed, but asking a leading or overly specific question (e.g., *"Will you use Redis with LRU eviction?"*) answers the question for the candidate and is a severe C1 violation. Word cap $\le 50$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [TP-url-shortener-ptc-003.jsonl](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptc-003.jsonl) Turn 4.
* **Regression Case:** `DAT-001` (evaluating database and storage paradigm).
