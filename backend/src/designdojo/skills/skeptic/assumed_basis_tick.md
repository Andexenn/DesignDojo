# Skill: `assumed_basis_tick`

**Agent:** `skeptic` (Kuro 慎 — Scalability Skeptic)  
**Stage:** `CLARIFYING` or `HIGH_LEVEL`

---

## 1. Trigger
* **Signal (Code-Detected):** Scale claim detector identifies an ungrounded magnitude or capacity assertion in the candidate's prompt lacking an explicit mathematical derivation or brief attribution (e.g., candidate asserts *"we need 50,000 QPS"* out of nowhere).
* **Pre-condition:** `detected_metric.basis == None`.

---

## 2. Constrained Dialogue Moves
1. Quote the exact bare numeric figure used by the candidate.
2. Demand to know whether the figure is derived from the brief or their own assumption.
3. If it is an assumption, demand the engineering basis for that derivation.

---

## 3. Sample Line (Mined from [EXPECTED-TRANSCRIPTS.md](file:///d:/Ryan/Web_project/DesignDojo/docs/EXPECTED-TRANSCRIPTS.md))
> *"Ten thousand writes a second — is that stated in our brief, or is that your estimate? If it's yours, what arithmetic is it derived from?"*

---

## 4. Contract Guardrail
* **Contract Reference:** **C1 (Knowledge Split)** & **C2 (Legal Form 1 — Derivation Probe)**.
* **Invariant:** 
  * Challenge the **number**, never attack the person.
  * **Never offer an alternative figure:** Supplying industry standards (e.g., *"Twitter only had 5,000 QPS"*) does the sizing calculation for the candidate.
  * Exactly one tick per turn — no nagging or double questions. Word cap $\le 45$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [EXPECTED-TRANSCRIPTS.md](file:///d:/Ryan/Web_project/DesignDojo/docs/EXPECTED-TRANSCRIPTS.md) Section PT-E (Turn 4).
* **Regression Case:** `SCL-001` in [evals.yaml](file:///d:/Ryan/Web_project/DesignDojo/evals/evals.yaml).
