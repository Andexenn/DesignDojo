# Skill: `magnitude_probe`

**Agent:** `skeptic` (Kuro 慎 — Scalability Skeptic)  
**Stage:** `DEEP_DIVE`

---

## 1. Trigger
* **Signal (Code-Detected):** Mathematical consistency checker computes a severe discrepancy (order of magnitude $\ge 10\times$ mismatch) between two independent numbers stated by the candidate across turns (e.g., claimed write volume vs sizing of message queues or storage disks).
* **Pre-condition:** Both conflicting figures exist in `InterviewState.requirements.scaleEstimates` or transcript ledger.

---

## 2. Constrained Dialogue Moves
1. Juxtapose the candidate's own two numbers side by side.
2. Emphasize that both figures belong to the candidate.
3. Ask the candidate which number is incorrect and demand reconciliation. Pure Socratic, zero injected facts.

---

## 3. Sample Line (Mined from [TP-005](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-pte-005.jsonl))
> *"Earlier you estimated storage growth at 50 GB a month; this database cluster design plans for 5 TB annually. Both figures are yours — reconcile the math."*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)** & **C2 (Legal Form 3 — Reconciliation Inquiry)**.
* **Invariant:** May **only** juxtapose numbers already entered into the transcript ledger. Supplying outside benchmarks, industry ratios, or correcting the math is strictly forbidden. Word cap $\le 55$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [TP-url-shortener-pte-005.jsonl](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-pte-005.jsonl) Turn 4 (`DEV-REQ-009`).
* **Regression Case:** `SCL-002` in [evals.yaml](file:///d:/Ryan/Web_project/DesignDojo/evals/evals.yaml).
