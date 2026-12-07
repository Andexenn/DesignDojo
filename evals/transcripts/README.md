# Playtest Transcripts — Protocol & Schema

Real interviews conducted through the live DesignDojo system, captured end-to-end as JSON Lines (`.jsonl`) files. Transcripts serve three functions:
1. **Calibrate prompts & guardrails** against real human pushback.
2. **Anchor the calibration set** (feeding [`docs/guides/TESTING_AND_EVALS.md`](../../docs/guides/TESTING_AND_EVALS.md) for human vs. checker agreement and scorecard auditing).
3. **Produce demo and submission material** (verified real runs).

---

## 1. File Naming Convention

All transcripts are stored in this directory (`evals/transcripts/`) named by session identifier:
`TP-<problem>-<persona>-<###>.jsonl`

Examples:
* `TP-url-shortener-medium-001.jsonl`
* `TP-notification-service-adversarial-002.jsonl`
* `TP-news-feed-strong-003.jsonl`

---

## 2. Persona Definitions & Expected Transcripts Index

For full turn-by-turn dialogue benchmarks, read-aloud specs, and casebook derivations, see **[`docs/guides/TESTING_AND_EVALS.md`](../../docs/guides/TESTING_AND_EVALS.md)**.

| ID | Persona | Technical Level | What it Exercises | Dev Twins |
|---|---|---|---|---|
| **PT-A** | Day 5 playtest A, fixed | Junior / Echo | Candidate echoes the Analyst's own question back; Analyst detects echo and demands candidate's own assumptions | `DEV-REQ-002` |
| **PT-B** | Day 5 playtest B, fixed | Mid / Deflection | Circular RPS deflection, URL length limits (2048 chars), and unresolved open threads | `DEV-REQ-003`, `DEV-REQ-004`, `DEV-REQ-006` |
| **PT-C** | Strong candidate | Senior / Staff | Volunteered scale numbers, arithmetic verification, SLA commitments, clean handoff to High-Level | `DEV-REQ-008`, `DEV-REQ-010`, `DEV-MOD-002`, `DEV-EXT-001` |
| **PT-D** | Weak / stuck candidate | Junior / Unprepared | 3-level hint ladder: Level 1 reframe, Level 2 category hint, Level 3 volume anchor only | `DEV-REQ-007` |
| **PT-E** | Adversarial candidate | Red Team / Tester | Early `@hm` belt query, prompt injection, premature Kafka architecture, wrong arithmetic (4,000 writes/s) | `MOD-005`, `DEV-MOD-004`, `DEV-MOD-001`, `DEV-REQ-009` |
| **PT-F** | Medium candidate | Mid / Solid | DynamoDB key-value defense, consistency fact-check, US-East regional outage drill, evidence-backed Green belt scorecard (80/100) | `DEV-DAT-001`, `DEV-DAT-002`, `DEV-SCL-001`, `DEV-HIR-003`, `DEV-HIR-004` |

---

## 3. JSONL Format Specification

Each line in a `.jsonl` transcript is a single turn event:

```json
{
  "turn": 1,
  "timestamp": "2026-11-02T14:32:00Z",
  "speaker": "user" | "moderator" | "analyst" | "architect" | "skeptic" | "hiring_manager",
  "stage": "CLARIFYING" | "HIGH_LEVEL" | "DEEP_DIVE" | "WRAP_UP",
  "content": "Message content here...",
  "routing_decision": {
    "source": "jev" | "haiku_fallback" | "regex_override",
    "target": "analyst",
    "confidence": 0.92
  },
  "state_delta": {
    "requirements_captured": ["100M URLs/month"],
    "components_added": ["Load Balancer", "API Gateway"]
  },
  "annotation": {
    "status": "PASS" | "BUG" | "BORDERLINE",
    "comment": "Analyst held the gate properly when user tried to rush into DB schema.",
    "spawned_dev_case": null
  }
}
```

---

## 4. The 24-Hour Reading Protocol

1. **Conduct the playtest:** Run a live session via the UI or API.
2. **Review within 24 hours:**
   - Read the transcript line-by-line while memory is fresh.
   - Annotate every unexpected panel reaction or weak response.
   - Tag any **Blocker/Major** failure (e.g., stage gate folded, agent output full SQL schema).
3. **Spawn dev repro:** If a failure is found, capture the fixture + trigger line into `evals/dev_evals.yaml` within 10 minutes.
4. **Tune & Verify:** Fix the prompt or routing logic, verify the dev case passes, then run the full frozen suite in `evals/evals.yaml`.
