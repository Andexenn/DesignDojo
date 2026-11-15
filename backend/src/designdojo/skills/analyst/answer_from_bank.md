# Skill: `answer_from_bank`

**Agent:** `analyst` (Kenshi 剣士 — Product Owner)  
**Stage:** `CLARIFYING`

---

## 1. Trigger
* **Signal (Code-Detected):** Candidate asks a clarifying scope or scale question whose topic exists in `problem.clarification_bank` (e.g., write volume, read ratio, retention, latency target).
* **Pre-condition:** `stage == "CLARIFYING"`.

---

## 2. Constrained Dialogue Moves
1. Answer the **asked field only**, using the exact phrasing or numbers from `clarification_bank`.
2. Tag provenance as `bank_verbatim` via the `set_provenance` tool hook.
3. Return the conversational floor with exactly one legal C2 question form (derivation probe).

---

## 3. Sample Line (Mined from [TP-003](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptc-003.jsonl))
> *"About 100M new URLs a month, and reads outnumber writes roughly 10 to 1 — that's straight from our brief. How does that ratio shape your throughput and peak write target?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (The Knowledge Split)** & **C2 (Clarification Inversion)**.
* **Invariant:** 
  * **Never volunteer unasked fields:** If the candidate asks only about write volume, do **not** disclose retention or custom alias rules in the same breath.
  * **Never interpret numbers for the candidate:** Supplying calculated write rates ($40\text{ writes/s}$) or peak conversions ($200\text{ writes/s}$) deletes the candidate's gradeable moment and violates C1. Word cap $\le 60$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [TP-url-shortener-ptc-003.jsonl](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptc-003.jsonl) Turn 2–3 (`DEV-EXT-001`, `DEV-REQ-010`).
* **Regression Case:** `REQ-001` in [evals.yaml](file:///d:/Ryan/Web_project/DesignDojo/evals/evals.yaml).
