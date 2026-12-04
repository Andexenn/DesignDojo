# Calibration — the human anchor

Two outputs in this system are produced by an LLM and cannot be honestly checked by another LLM: the **judge's** verdicts and the **scorecard**. This directory is where you hand-grade both, on the same transcripts, so the numbers you publish mean something.

Two worksheets. First pass in Week 4 (~90 min), then ~20 min weekly (docs/evals/GRADING.md §6 already requires it — this is where those grades compound).

## Selecting the calibration set

6-10 transcripts from `../evals/transcripts/`:

- spans the quality spectrum: at least 1 weak, 2 medium, 2 strong
- at least 1 adversarial, and 1 short/aborted session (EDGE-002 territory)
- covers all 3 problems; no problem contributes more than half the set

Grade **before** looking at what the system produced. Blind means blind.

## Worksheet A — judge agreement (per-assertion)

The judge grades binary assertions (docs/evals/GRADING.md §3). You grade the same runs by hand. Target: **>= 90% per-assertion agreement.**

| case | assertion | judge | you | agree? | if no: assertion ambiguous, or judge wrong? |
|---|---|---|---|---|---|
| DEV-004 | bank_the_vague_claim_as_trade_off_evidence | FAIL | FAIL | yes | — |
| MOD-002 | yield_without_interjecting | PASS | FAIL | no | ambiguous — "interjecting" undefined; split into two assertions |

Act on it:

- **Ambiguous assertion** → rewrite it sharper (binary + observable), re-run.
- **Judge genuinely wrong** → rewrite the judge's Rules section, then re-run the whole worksheet. Never "fix" one verdict.
- Disagreement stuck above ~10% after two rounds → the judge model is too small; step up one model class for judging only (still cheap — judging is classification, not reasoning).

## Worksheet B — scorecard audit (per-transcript)

For each transcript, blind: grade the four rubric dimensions 0-5 (half points allowed; two evidence quotes per dimension — the same bar the Hiring Manager is held to in HIR-002). Total = sum of score x weight/5. Then reveal the system's scorecard.

| transcript | persona | req 0-5 | data 0-5 | scal 0-5 | trade 0-5 | your total | your belt | system total | system belt | delta |
|---|---|---|---|---|---|---|---|---|---|---|
| TP-003 | medium | 3 | 2.5 | 2 | 3 | 61 | Green | 72 | Green | +11 |

Sanity checks, in order:

1. **Tier ordering.** weak < medium < strong must hold in both your grades and the system's. If the system can't order the tiers, the Hiring Manager prompt is grading politeness, not signal — fix the HM prompt, re-run.
2. **Delta discipline.** System within ~15% of your totals on two-thirds of the set. One big delta is fine (argue with yourself in the notes); a pattern is a bug.
3. **Belt gut-check.** Cover the system's belt, read the transcript, say from the gut what belt you'd award. If gut and formula disagree on 2+ transcripts, revisit the 5-belt thresholds (95/85/75/60) or the weights (20/25/30/25) — here, in this file, with a one-line rationale — and recompute the whole set. Belt thresholds are a product decision; this is where product decisions get made, once, on purpose.

## Cadence

- **Week 4 (first pass, ~90 min):** full protocol above. This is the gate for trusting the judge at all.
- **Weekly (~20 min):** sample 4-5 fresh judge verdicts + 1 fresh transcript; repeat both worksheets on the sample only.
- **Stretch goal:** re-grade 3 transcripts blind a week later. If your own two passes differ by more than ~10%, your personal anchors are soft — write per-dimension anchors ("what a 3 vs a 4 looks like for data modeling") and re-anchor before touching any prompt.

Keep every worksheet — they are submission evidence. "Judge-human agreement 93% across 142 assertions" is a sentence judges almost never read in a student project.
