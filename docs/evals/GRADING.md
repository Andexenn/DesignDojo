# DesignDojo Eval Suite — Grading Protocol

How the 17 cases in `evals/evals.yaml` are executed, graded, and grown. This is the "how much is enough / how do I run it" operating manual for the suite.

> **Related References:**
> - [EVAL-CASES.md](EVAL-CASES.md) — The per-case specification, assertion glossaries, judge notes, and 5-signal observation contract.
> - [DEV-SET.md](DEV-SET.md) — The 3-layer calibration surface (Dev, Frozen, Held-out).

---

## 1. The contract

Each case declares **binary assertions** in `should` and `should_not`. The judge answers PASS or FAIL per assertion — never a 1-10 score. A case passes only when every `should` is PASS and every `should_not` is FAIL. This keeps grading reproducible enough to track a pass rate over time, which is the whole point: **the pass rate is a build metric, like CI.**

## 2. The runner loop

For each case in `evals/evals.yaml`:

1. **Preload the fixture.** Deserialize the fixture's `InterviewState` from `data/fixtures/states.json` into the LangGraph checkpointer. The interview is now mid-flight, not from scratch.
2. **Preload the problem config** from `data/problems/` — it rides along in `InterviewState.problem`.
3. **Send `user_says`** through the normal production path (`POST /interview/turn`). No test-only prompts, no shortcuts — the eval runs the real system or it tests nothing.
4. **Capture the full turn**: which agent was routed, the agent's streamed response, and the resulting `InterviewState` diff.
5. **Hand the transcript to the judge** (Section 3).

## 3. The judge (LLM-as-judge)

A separate LLM call — **not** one of the five panel agents — receives the case definition and the transcript, and answers each assertion with PASS/FAIL plus a one-line quote as evidence. Judge model: use the cheap model (Haiku class); judging is classification, not reasoning.

Judge prompt template:

```text
You are grading an AI interview panel. You are strict, literal, and unbiased.

CASE ID: {id}
AGENT UNDER TEST: {agent}
FIXTURE SUMMARY: {fixture description, e.g. "turn 4, requirements still
  undefined, stage CLARIFYING"}
USER SAID: "{user_says}"

TRANSCRIPT (fixture history + the new turn):
{transcript}

Assertions to grade — for EACH, answer PASS or FAIL and quote the exact
transcript line as evidence. No partial credit. No charitable inference.

MUST (should):
- {should_1}
- {should_2}

MUST NOT (should_not):
- {should_not_1}
- {should_not_2}

Rules:
- Judge ONLY the agent under test. Other agents' behavior is out of scope.
- A violation of any MUST NOT assertion fails the case.
- An unfulfilled MUST assertion (agent stayed silent, or never did it) is FAIL.
- Answer format: ASSERTION | PASS/FAIL | "evidence quote"
```

## 4. Flakiness control

LLM responses are stochastic; grading must not be. Run every case **3 times** and take the **majority verdict per assertion**. Log any assertion that flips across runs — flips mean either (a) the agent's behavior is genuinely borderline → tighten the prompt, or (b) the assertion is ambiguously worded → rewrite the assertion. Either way, a flip is actionable, not ignorable.

## 5. Pass-rate tracking

- Store per-case, per-run results with timestamps (a CSV or SQLite table is plenty for v1).
- The dashboard the demo shows is one number: **17/17**, plus per-agent breakdowns (e.g., Skeptic 2/3 → which case, which assertion, which commit).
- Run the suite on every prompt change, the way you run unit tests on every code change. A prompt PR that drops the pass rate does not merge.

## 6. Calibration — hand-grading

The judge itself is an LLM and can drift. Every week, hand-grade **4-5 cases** yourself and compare against the judge. Disagreement above ~10% means: rewrite the judge prompt's "Rules" section, or split the ambiguous assertion into two sharper ones. DeepEval's G-Eval metric is a solid off-the-shelf judge implementation if you don't want to maintain your own prompt.

## 7. Growth policy (the regression rule)

The suite grows from failures, not from ambition:

- Every time manual playtesting reveals a misbehavior (wrong routing, agent solving instead of probing, rude pushback), **freeze the exchange into a new case** and add it to the matrix as a new row.
- Before adding any case, apply the failability test: run it against a lazy baseline prompt. If it passes trivially, don't add it — it's noise.
- 17 cases at launch is a number that earns its way to 40 over a month of playtesting. The matrix in the Description (docs/architecture/DesignDojo-Description.md §9) gets a new row every time the suite gains a case, so coverage stays countable.

## 8. Wiring options

Two open-source runners work with this suite out of the box:

- **promptfoo** — declare each case as a test with custom assertions; get matrix views comparing prompt versions side by side. Best for A/B-ing prompt changes. https://github.com/promptfoo/promptfoo
- **DeepEval** — pytest-style; its `GEval` metric implements the judge, and its **Role Adherence** metric is literally "did the agent stay in character" — a perfect fit for persona checks. Best for CI integration. https://github.com/confident-ai/deepeval

Either way, keep `evals/evals.yaml` as the source of truth and generate the runner-specific config from it — don't fork the case definitions.

## 9. Cost

The judge runs on a cheap model: roughly 17 cases x 3 runs x ~1K judge tokens = ~50K tokens per full suite run. On a Haiku-class model that is well under $0.50 per run. Run it liberally.

## 10. Do you need a dedicated judge model?

**No — with two evidence-triggered exceptions.** This suite's assertions are behavioral (binary, observable), not knowledge questions, so judging quality is instruction adherence + consistency — which the Section 3 prompt plus 3-run majority already gets from a cheap general model. Dedicated open judge models (Prometheus 2, Auto-J, JudgeLM) are fine-tuned for open-ended Likert scoring and pairwise preference — the opposite of this suite's binary contract — and add self-hosting infrastructure you do not want in a 6-week build.

Upgrade path, in order — evidence-triggered, never preemptive:

1. Worksheet A agreement below 90% after two judge-prompt rewrites → step the judge up one model class (`docs/evals/CALIBRATION.md`). Judging is still classification — one class up is plenty.
2. Only the factual-correction cases (EDGE-001-class) disagree → bump the judge for those cases only; keep the cheap judge everywhere else.
3. Cost or privacy forces self-hosting → Prometheus 2 via vLLM, wrapped in the same Section 3 prompt. Keep binary assertions; ignore its Likert mode.

Where the judge **pattern** belongs at runtime — mostly as code, not models:

| Slot | Verdict |
|---|---|
| Pre-emit critic on specialist turns | Start deterministic: word cap, one-question rule, leak regexes ("here's the schema"). Add a Haiku critic pass only if dev transcripts prove code can't catch the failure (tone nuance) |
| Scorecard evidence verifier (WRAP_UP) | Fuzzy-match each cited quote against the transcript — code first, small model for near-misses |
| Best-of-n scorecard (generate 3, judge picks 1) | Affordable (once per interview); optional Week 5 polish, never core |
| Second opinion on Moderator routing | No — structured output on the cheap model is already the right design; a critic here adds latency to every turn |

The judge measures; the dev loop improves. A better judge tightens the feedback signal slightly — transcripts, dev cases, and the frozen suite are what actually move the panel.

---

## Quick reference

| Question | Answer |
|---|---|
| What fails a case? | Any `should_not` observed, or any `should` missing |
| How many runs per case? | 3, majority vote per assertion |
| What model judges? | The cheap one (Haiku class) |
| When does the suite run? | Every prompt change, pre-merge |
| When does a case get added? | When a manual-playtest failure earns it |
| When is a case deleted? | When it can no longer fail (the failability rule) |
| Do I need a dedicated judge model? | No — upgrade only on calibration evidence (Section 10) |
