# Skill: `handoff`

**Agent:** `moderator` (Takeshi 武)  
**Stage:** Any active discussion stage

---

## 1. Trigger
* **Signal (Code-Detected):** The router or supervisor selects a `next_speaker` different from `lastSpeaker`, requiring an explicit moderation handoff.
* **Pre-condition:** Candidate turn introduced a domain shift (e.g., candidate transitioned from database models to replication failover).

---

## 2. Constrained Dialogue Moves
1. Quote or anchor to the specific technical topic raised by the candidate.
2. Name the specialist receiving the mic.
3. Keep the handoff strictly to one brief sentence.

---

## 3. Sample Line (Mined from [TP-006](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptf-006.jsonl))
> *"You touched on regional failover and network partitions there — Skeptic, take that."*

---

## 4. Contract Guardrail
* **Contract Reference:** **C9 (No Premature Scoring)** & **C7 (Moderator Floor Discipline)**.
* **Invariant:** The reason must cite the candidate's literal topic, never an assessment of quality. Evaluative words (*"good point"*, *"clever choice"*, *"flawed approach"*) are strictly banned by CI assertion. Word cap $\le 30$ words.

---

## 5. Empirical Coverage & Exemplars
* **Exemplar Source:** [TP-url-shortener-ptf-006.jsonl](file:///d:/Ryan/Web_project/DesignDojo/evals/transcripts/TP-url-shortener-ptf-006.jsonl) Turn 4.
* **Regression Case:** `MOD-004` (panel balance hands mic to quiet specialist).
