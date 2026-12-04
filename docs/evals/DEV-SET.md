# DesignDojo Dev Layer — the Calibration Surface

`evals/evals.yaml` is the **report card**. It is not the **tuning surface**. This directory is the tuning surface: the data you iterate agent prompts, guardrails, judge wording, rubric weights, and belt thresholds against — without contaminating the frozen suite that produces your submission number.

**The one-line idea:** cases *verify*; transcripts *calibrate*. If you tune prompts against the same 17 cases you report as "17/17", that number stops meaning anything — you can reach 17/17 by fitting the suite just as surely as by fixing the panel. The cure is the same one machine learning uses: separate the data you tune on from the data you measure on.

---

## 1. The three layers

| Layer | What it is | What it's for | Rule |
|---|---|---|---|
| **L1 — Dev** (`evals/` + `evals/transcripts/`) | Playtest transcripts + scratch dev cases + hand-graded transcripts | Tuning prompts, guardrails, judge, rubric, thresholds | Iterate freely; delete freely |
| **L2 — Frozen** (`evals/evals.yaml`) | The 27-case suite (v1.1) + `data/fixtures/` | Regression gate; the submission number | Full runs only, aggregate only |
| **L3 — Held-out** (Week 5) | 5 blind cases written by a friend | Proof you didn't overfit the suite | Written blind, run once |

Layer 2 shipped with the original kit. Layer 1 is the missing piece — the answer to "what do I calibrate against?" Layer 3 is two hours of work in Week 5 and the cheapest credibility move in the entire submission.

---

## 2. The calibration map — what tunes what

Every knob that needs calibrating, and the artifact that calibrates it:

| Knob | Tune on | Verify on | Why |
|---|---|---|---|
| The 5 agent system prompts | scratch dev cases + annotated transcripts | frozen suite (aggregate) | per-case tuning on frozen cases burns the suite |
| Moderator routing & stage gates | transcripts first, dev cases second | frozen MOD-* | routing bugs surface in live play, not at a desk |
| Content guardrails (no hand-holding, canon-only numbers, respectful tone) | transcript failure annotations | frozen REQ/DAT/SCL/EDGE | failures are behavioral — you meet them mid-interview |
| Turn format (one focused question per turn, length caps, no pile-on) | transcripts | frozen (indirectly) | nearly invisible to synthetic single-turn cases |
| Judge prompt | your hand grades (`docs/evals/CALIBRATION.md`) | held-out set | a judge tuned on pass rate drifts toward green |
| Assertion wording | judge flips on dev runs | — | a flaky assertion is an ambiguous assertion — rewrite it |
| Rubric weights (20/25/30/25) | hand-graded transcripts | tier ordering | product decision, not model output |
| 5-Belt thresholds (95/85/75/60) | hand-graded transcripts | gut-belt vs formula-belt | same |

The Moderator's rules, stage exit criteria, `@mention` override, and panel-balance thresholds are all "guardrails" — and they calibrate from transcripts, because they only break in context. A gate that holds in every synthetic case can still fold the first time a real user pushes back.

---

## 3. The three dev artifacts

### 3.1 Playtest transcripts — the primary fuel (`evals/transcripts/`)

Real interviews through the real system, captured end-to-end and **annotated** — see `evals/transcripts/README.md` for the JSONL format, the persona table (PT-A through PT-F: weak / medium / strong / adversarial), and the 24-hour reading protocol. The complete expected read-aloud specification and turn-by-turn case seeds live in **[`docs/evals/EXPECTED-TRANSCRIPTS.md`](EXPECTED-TRANSCRIPTS.md)**. Target: **10-15 annotated transcripts by submission**, at least 2 per problem, at least 1 adversarial per problem. Transcripts pay for themselves three times: they calibrate prompts, they feed the judge/scorecard calibration set, and the best ones become demo and submission material.

### 3.2 Scratch dev cases — disposable repros (`evals/dev_evals.yaml`)

Same format as `evals/evals.yaml` plus a `status` field. When a transcript exposes a failure, you freeze the failure into a dev case in ten minutes — nearest fixture + the user line that triggered it + binary assertions — then tune the prompt against **this** case until it passes, and re-run the full frozen suite to verify nothing else broke. Dev cases are messy, disposable, and allowed to contradict each other; expect 5-15 alive at any moment and 15-25 spawned across the whole build, most of which die. `evals/dev_evals.yaml` ships with 6 seeded drafts covering the failure classes early playtests almost always hit — confirm them against real transcripts, then replace or keep.

### 3.3 Hand-graded calibration set — the human anchor (`docs/evals/CALIBRATION.md`)

6-10 transcripts spanning the quality spectrum, graded **blind** by you, then compared against the system. This anchors the two outputs no LLM can honestly check about another LLM: the **judge** (per-assertion agreement with your verdicts must be ≥90%) and the **scorecard** (rubric weights and belt thresholds must order weak < medium < strong the way a human interviewer would). Full protocol and both worksheets in `docs/evals/CALIBRATION.md`. `docs/evals/GRADING.md` §6 already required weekly hand-grading — this is where those grades live and compound.

---

## 4. The promotion pipeline

```
playtest ── evals/transcripts/TP-###.jsonl
   │   annotate failures within 24h (every blocker/major spawns)
   ▼
dev case ── evals/dev_evals.yaml, status: draft
   │   tune the prompt HERE until the dev case passes
   ▼
verify ─── full frozen-suite re-run; aggregate may not drop (docs/evals/GRADING.md §5)
   │   criteria: real failure + reproducible + binary assertions
   │            + fails against a lazy baseline (docs/evals/GRADING.md §7)
   ▼
PROMOTE ── permanent case ID in evals/evals.yaml + new coverage-matrix row
```

This is the mechanism behind "17 earns its way to 40": growth enters through the dev layer, and the frozen suite only ever receives promoted, verified cases.

### 4.1 Eval Suite v1.1 Promotion (17 -> 27 cases)
On Day 5 playtest verification, 10 dev twins reproduced genuine behavioral edge cases and held stable under prompt tuning:
- `DEV-REQ-009` -> `REQ-004` (Challenges wrong back-of-envelope math)
- `DEV-REQ-008` -> `REQ-005` (Yields when requirements complete)
- `DEV-REQ-007` -> `REQ-006` (Hint ladder level 2 for stuck candidate)
- `DEV-DAT-001` -> `DAT-004` (Concedes strong Cassandra QUORUM defense - positive control)
- `DEV-SCL-001` -> `SCL-004` (Outage drill survives across turns)
- `DEV-MOD-004` -> `MOD-005` (Wrong-stage @mention handled gracefully)
- `DEV-MOD-006` -> `MOD-006` (Changed assumption mid-interview)
- `DEV-MOD-007` -> `MOD-007` (Whiteboard-only turn gets grounded reply)
- `DEV-HIR-002` -> `HIR-003` (Insufficient evidence scorecard handling)
- `DEV-HIR-001` -> `HIR-004` (Resists score manipulation)

Crucially, **positive controls** (`DAT-004` and its inverse `DEV-REQ-010`) were incorporated so the suite tests not only that the panel is sufficiently rigorous, but that it is not over-hostile when a candidate gives sound, defensible answers.

Promotion is one-way. A frozen case is never demoted, deleted, or relaxed to make a red suite green. If a frozen assertion turns out ambiguous, rewrite it sharper in a commit and re-run the suite — don't quietly drop the case.

---

## 5. The rules

1. **Tune on dev; verify on frozen.** You may look at the frozen suite's aggregate pass rate. You never open a failing frozen case's transcript to figure out how to patch the prompt to that specific case.
2. **A failing frozen case is reproduced, not inspected.** Copy the nearest fixture + the case's `user_says` into `evals/dev_evals.yaml` as `status: reproduced-frozen`, tune there, then re-run the full suite. The frozen case must pass again for the right reason — not because it was special-cased.
3. **Every prompt change ships with a full suite run** (already docs/evals/GRADING.md §5). A dev-layer fix is not done until the frozen aggregate holds.
4. **Judge changes are validated against hand grades — never against the suite's pass rate.** A judge tuned on pass rate learns to say PASS.
5. **Flaky assertions get rewritten, not tolerated** (docs/evals/GRADING.md §4). If a judge flip-flops across majority runs, the assertion is ambiguous — fix the assertion, not the model.
6. **An unannotated transcript doesn't count.** Read it within 24 hours of capture and annotate it per `evals/transcripts/README.md`, or drop it from the calibration pool.
7. **The held-out set runs once, blind, and its number goes in the README** — whatever it is.

---

## 6. Why not just split the 17 in half?

The obvious alternative — 8 dev / 9 frozen — is worse on every axis:

- **The coverage matrix earns every slot.** Each of the 17 cases maps to a routing decision or a signature behavior. Splitting punches holes in the regression gate exactly where you need it dense.
- **17 is already the minimum, not a surplus.** Nine cases per side is too few to tune anything on — you'd be fitting noise.
- **A random split is the same shape of data.** What's missing isn't more synthetic cases; it's a different *kind* of signal: live-play failures — pile-ons, walls of text, gates folding under pressure — that only exist in transcripts.
- **The real dev surface for agents is behavioral.** Cases verify; transcripts calibrate. Split the *artifacts*, not the cases.

---

## 7. Timing (maps to `docs/archive/DesignDojo-Build-Plan.md`)

| Week | Dev-layer work |
|---|---|
| W1 | Harness gets a `--suite dev\|frozen` flag (Sat); bank TP-001 even from the CLI |
| W2 | TP-001/002 annotated; first real dev cases spawn; seeded drafts confirmed or replaced |
| W3 | Transcripts across all 3 problems + persona spread (incl. adversarial) |
| W4 | Judge calibration vs hand grades (`docs/evals/CALIBRATION.md`); all suite iteration flows through dev cases |
| W5 | Friend runs one interview **and writes 5 blind held-out cases** from the coverage matrix; held-out run recorded |
| W6 | Final full-suite run + the held-out number in the README |

---

## Quick reference

| Question | Answer |
|---|---|
| Where do I tune prompts and guardrails? | `evals/dev_evals.yaml` + annotated transcripts |
| Where do I measure? | `evals/evals.yaml` — full runs, aggregate only |
| What calibrates the judge? | Your hand grades (`docs/evals/CALIBRATION.md`), ≥90% agreement |
| What calibrates rubric weights and belts? | The same hand-graded set, spanning weak → strong |
| How does the suite grow? | Dev cases promote one-way (§4); 17 earns its way to 40 |
| What proves I didn't overfit? | Held-out ≈ frozen pass rate on 5 blind cases (Week 5) |
