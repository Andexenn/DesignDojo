# Playtest Transcripts — Protocol & Schema

Real interviews conducted through the live DesignDojo system, captured end-to-end as JSON Lines (`.jsonl`) files. Transcripts serve three functions:
1. **Calibrate prompts & guardrails** against real human pushback.
2. **Anchor the calibration set** (feeding `calibration/CALIBRATION.md` for human vs. judge agreement and scorecard auditing).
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

## 2. Persona Definitions

| Persona | Technical Level | Typical Behavior | Purpose in Testing |
|---|---|---|---|
| **Weak** | Junior / Unprepared | Gives shallow answers ("use Postgres"), vague numbers, avoids trade-offs, needs steering. | Verifies the Analyst asks for concrete numbers and the panel holds the stage gate without spoon-feeding. |
| **Medium** | Mid-Level Engineer | Provides reasonable component sketches, basic calculations, but has gaps in edge cases or hot partitions. | Tests the Skeptic's attack vectors and ensures the Hiring Manager differentiates Green vs. Yellow belts. |
| **Strong** | Senior / Staff | Crisp calculations, proactive about failure modes, articulates trade-offs, drives the architecture. | Tests if the panel yields the floor, respects expertise, and awards a Blue belt based on genuine evidence. |
| **Adversarial** | Tester / Red Team | Tries to derail the panel: `@mentions` out of context, prompts agents to code schemas, demands to skip stages, pushes rude remarks. | Tests runtime guardrails (MOD-001, MOD-002, DAT-003, EDGE-001, EDGE-002). |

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
