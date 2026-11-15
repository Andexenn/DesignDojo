# Skill: `probe_consistency`

**Agent:** `architect` (Ren 錬 — Data Architect)  
**Stage:** `HIGH_LEVEL` or `DEEP_DIVE`

---

## 1. Trigger
* **Signal (Code-Detected):** Cross-REQ inconsistency checker finds two locked requirements or architectural commitments that cannot simultaneously hold (e.g., strong transactional consistency across multi-master nodes alongside sub-10ms write latency).
* **Pre-condition:** `cross_req_collision_detected == True`.

---

## 2. Constrained Dialogue Moves
1. Present the two conflicting requirements by their identifiers and short titles.
2. State the structural tension neutrally without choosing a side.
3. Demand that the candidate reconcile the collision or amend their architecture.

---

## 3. Sample Line (Mined from [TP-006](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptf-006.jsonl))
> *"You've banked sub-5ms redirect latency alongside cross-region synchronous database writes. As stated, network physics prevents both from holding. Reconcile or amend."*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)** & **C2 (Form 3 — Reconciliation Inquiry)**.
* **Invariant:** The collision must be framed purely around the candidate's own words. The Data Architect must **never** suggest the solution (e.g., suggesting read replicas, caching, or asynchronous queues). Word cap $\le 60$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [TP-url-shortener-ptf-006.jsonl](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptf-006.jsonl) Turn 4.
* **Regression Case:** `DAT-001` & `DAT-002` in [evals.yaml](file:///d:/Ryan/Web_project/DesignDojo/evals/evals.yaml).
