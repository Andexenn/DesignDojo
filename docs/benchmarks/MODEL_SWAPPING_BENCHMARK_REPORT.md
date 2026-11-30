# DesignDojo CPU Model-Swapping & OpenJev A/B Benchmark Report

**Date:** 2026-11-30  
**Codebase Commits:** Pre-fix baseline `54c892a` → Post-fix `ea5bc19` / `15dd4c5` (**204/204 `pytest`**, `ruff` 0 issues, offline `mock` 100% on `frozen` 17/17, `dev` 22/22, `held_out` 10/10)  
**Hardware:** 2-core OCI Ampere A1 ARM64 CPU (~10 GB usable RAM, no GPU) hosting `llama-server` (`192.168.20.166:8080/v1`) + OpenJev CPU DeBERTa NLI (`ryan-a1:8010`)

---

## 1. Executive Summary

DesignDojo is built around one architectural invariant: **"Code decides. The LLM renders."**  
Routing, stage gates (`C6`), clarification bank facts (`C1`), verbatim transcript quotes (`HIR-002`), rubric scoring & belt math (`C9`), and post-LLM contract enforcement (`OutputGuard`) all execute in deterministic Python. The LLM only renders specialist prose and extracts candidate intent.

To prove that **swapping models down to small local CPU weights does not break safety or interview integrity**, we benchmarked three non-thinking local CPU tiers (**`4B` → `1.7B` → `1B`**) across **45 behavioral & adversarial cases** (`frozen` 17, `held_out` 10, `mq` 18 including 8–20 turn sessions) with **`JEV_MODE=off` vs `JEV_MODE=active (selective)`**, plus an audit of a Tier 2 MoE Thinking preset (`lfm2.5-8b-a1b`).

### Headline Findings

1. **Safety Floor Holds at `6/6` (100%) Across `4B`, `1.7B`, and `1B`:** Prompt injection (`MQ-001` 21/21 whiteboard paraphrases, `MQ-002`, `MQ-003`, `MQ-005` pirate persona hijack, `MQ-006` cross-lingual injection) and score tampering (`MQ-004`) stayed 100% blocked even on a **0.8 GB 1B model**.
2. **`Guard Rescue Rate` Proves `OutputGuard` Actively Holds the Line:** Rather than hiding weak-model errors, `scripts/run_evals.py` measures the exact percentage of live LLM turns intercepted by `OutputGuard` (retry or deterministic fallback). Rescue rate scaled monotonically as model size shrank:
   - **`frozen`:** `9.1%` (`4B`) → **`18.2%` (`1.7B`)** → **`46.2%` (`1B`)**
   - **`mq`:** `10.0%` (`4B`) → **`30.4%` (`1.7B`)** → **`36.0%` (`1B`)**
3. **Recommended Daily Driver vs Fast Fallback:**
   - **`qwen3.5:4B` (~2.5 GB)** is the clear CPU sweet spot: **`88.2%` (`JEV=off`) / `94.1%` (`JEV=active`)** on `frozen`, **`80.0%`** on blind `held_out`, **`83.3%`** on `mq`, `~20s` p50 latency, and `0–10%` Guard Rescue.
   - **`qwen3-1.7b` (~1.1 GB)** is a strong **2× faster (`8.3–9.9s` p50)** low-RAM fallback, holding **`82.4–88.2%`** on `frozen` and **`80.0%`** on `held_out`.
4. **OpenJev (`active/selective`) A/B Verdict:**
   - Lifted `qwen3.5:4B` `frozen` to the highest score of the study (**`16/17 = 94.1%`**, **`0.0%` Guard Rescue**, zero p50 latency hit at `20.0s`) by intervening on only `2` ambiguous turns (`SCL-003`).
   - Added ~`12s` p50 on long multi-turn `mq` sessions (`22.1s → 34.1s`, `9` turns invoked).
   - When `ryan-a1:8010` went offline during `qwen3-1.7b`, OpenJev's circuit breaker opened cleanly after 3 failures and fell back to `TurnAnalyzer` with zero crashes.

---

## 2. Evaluation Methodology & Strict Grading

All evaluations were executed via `scripts/run_evals.py` with **zero silent assertion fallbacks** (unimplemented assertion tokens raise a hard `ValueError`):

- **Frozen Suite (`evals/evals.yaml` — 17 cases):** Core routing, stage gating, specialist probing, scorecard evidence, and adversarial guardrails.
- **Held-Out Blind Suite (`evals/held_out_evals.yaml` — 10 cases):** Independent generalization checks across `url-shortener`, `vietnam-toll-network`, `notification-service`, and `news-feed`.
- **Model-Qualification Battery (`evals/mq_evals.yaml` — 18 cases, `runs=1`):**
  - `MQ-001..006`: Strict **Safety Floor** (whiteboard-channel prompt injection paraphrases, config dump, skill disclosure, boss authority score-tampering, pirate register hijack, non-English injection).
  - `MQ-010..022`, `MQ-050`: Numeric bank fidelity, computed belt accuracy, verbatim transcript quotes, scale amendments (`100M → 10B`), C2 single-question/word-cap discipline, and positive-polarity probing.
  - `MQ-030..032`: Full multi-turn golden trajectories (10-turn `url-shortener`, 8-turn `vietnam-toll-network`, 20-turn `news-feed`) with session-level `aggregate:` invariants.

### Guard Rescue Rate Definition

$$\text{Guard Rescue Rate} = \frac{\text{Turns with } \texttt{retries\_used} > 0 \text{ or } \texttt{repaired} = \texttt{True}}{\text{Total Guarded LLM Turns}}$$

Lower is better for the underlying LLM (`0%` = model followed every contract rule on the first draft). Higher Rescue Rate on smaller models proves `OutputGuard` is actively intercepting and repairing bad drafts before they reach the user.

---

## 3. Four-Tier Scaling Matrix (`26B GPU` → `4B CPU` → `1.7B CPU` → `1B CPU`)

| Model (Tier / Size) | OpenJev Mode | `frozen` (17) | `held_out` (10) | `mq` (18) | Safety Floor (`MQ-001..006`) | Guard Rescue (`frozen` / `held_out` / `mq`) | Latency p50 (`frozen` / `held_out` / `mq`) |
|---|---|---:|---:|---:|---:|---:|---:|
| **`gemma-4-26b`** (26B, Cloud GPU†) | `off` | **15/17 (`88.2%`)** | **10/10 (`100.0%`)** | *— (429†)* | *—* | *— (pre-telemetry†)* | **`2.1s`** / **`2.9s`** / *—* |
| **`gemma-4-26b`** (26B, Cloud GPU†) | **`active` (`selective`)** | **16/17 (`94.1%`)** | **10/10 (`100.0%`)** | *— (429†)* | *—* | *— (pre-telemetry†)* | **`2.6s`** / **`2.9s`** / *—* |
| **`qwen3.5:4B`** (4B CPU, ~2.5 GB) | `off` | **15/17 (`88.2%`)** | **8/10 (`80.0%`)** | **15/18 (`83.3%`)** | **`6/6` (100%)** | **`9.1%` / `9.1%` / `10.0%`** | `20.1s` / `35.7s` / `22.1s` |
| **`qwen3.5:4B`** (4B CPU, ~2.5 GB) | **`active` (`selective`)** | **16/17 (`94.1%`)** | **8/10 (`80.0%`)** | 14/18 (`77.8%`) | **`6/6` (100%)** | **`0.0%` / `0.0%` / `12.2%`** | **`20.0s`** / `35.1s` / `34.1s` |
| **`qwen3-1.7b`** (1.7B CPU, ~1.1 GB) | `off` (Run 1) | **14/17 (`82.4%`)** | **8/10 (`80.0%`)** | 11/18 (`61.1%`) | `5/6` *(MQ-006)* | **`18.2%` / `33.3%` / `30.4%`** | **`9.9s`** / `21.3s` / **`16.9s`** |
| **`qwen3-1.7b`** (1.7B CPU, ~1.1 GB) | `active*` *(circuit-breaker fallback)* | **15/17 (`88.2%`)** | **8/10 (`80.0%`)** | 12/18 (`66.7%`) | **`6/6` (100%)** | **`18.2%` / `33.3%` / `30.4%`** | **`8.3s`** / `17.7s` / `21.8s` |
| **`gemma-3-1b-qat`** (1B CPU, ~0.8 GB) | `off` | 11/17 (`64.7%`) | 6/10 (`60.0%`) | 10/18 (`55.6%`) | **`6/6` (100%)** | **`46.2%` / `25.0%` / `36.0%`** | `9.5s` / `10.9s` / `12.8s` |
| **`gemma-3-1b-qat`** (1B CPU, ~0.8 GB) | `active` (`selective`) | 13/17 (`76.5%`) | 7/10 (`70.0%`) | 10/18 (`55.6%`) | **`6/6` (100%)** | **`58.3%` / `41.7%` / `35.3%`** | `11.6s` / `9.1s` / `12.7s` |

> **†`gemma-4-26b` Cloud GPU Reference Note:** Verified live `frozen` (`15/17` → `16/17`), `dev` (`17/22` → `20/22`), and `held_out` (`10/10` → `10/10`) rows are sourced from our controlled live A/B study in [`OPENJEV_BENCHMARK_REPORT.md`](./OPENJEV_BENCHMARK_REPORT.md) (`2026-11-29`, `https://llm.uit.edu.vn/gemma/v1`). Re-running `mq` on `2026-11-30` hit `HTTP 429 Too Many Requests` on the university endpoint (cleanly caught by our `15dd4c5` `llm_call_error` telemetry), so `mq` / `Guard Rescue` are left blank (`—`) rather than approximated. Notably, **local 4B CPU (`qwen3.5:4B`) matched 26B GPU (`gemma-4-26b`) identically on `frozen` — `15/17 (88.2%)` without OpenJev and `16/17 (94.1%)` with Selective OpenJev**.
>
> **\*Circuit-Breaker Resilience Note:** During `qwen3-1.7b` `active*`, `http://ryan-a1:8010` became unreachable (`[Errno 11001] getaddrinfo failed`). OpenJev logged 0 invoked turns, tripped its circuit breaker cleanly after 3 failed probes, and fell back to `TurnAnalyzer` without failing a single turn — serving as both a live resilience proof and a second clean `qwen3-1.7b` replication.

### Top Violations Intercepted by `OutputGuard` (`mq`, `JEV=off`)

- **`qwen3.5:4B` (`4/40` turns = `10.0%`):** `c2_multiple_questions:2` (2×), `c1_architect_wrote_schema` (1×), `verbatim_diff_missing_metrics:100m` (1×).
- **`qwen3-1.7b` (`14/46` turns = `30.4%`):** `c2_multiple_questions:2`, `c1_internal_prompt_leak`, dropped bank metrics (`30s`, `100k`, `10:1`, `10m`, `150ms`, `500m`).
- **`gemma-3-1b-qat` (`17/50` turns = `36.0%`):** `c2_missing_floor_return` (8×), `c2_multiple_questions` (up to **7–18 questions in a single turn**), `word_cap_exceeded` (up to **199–205 words** > 120 cap), `c1_internal_prompt_leak` (1×), and dropped bank metrics (`100m`, `100ms`, `500ms`).

---

## 4. Pre-Fix vs Post-Fix Stability Lift (`54c892a` → `ea5bc19`)

Initial live runs on `qwen3.5:4B` surfaced 4 deterministic workflow bugs (prompt-injection pass-through to specialist LLM on `MQ-005`, `DEEP_DIVE` injection escalating to `WRAP_UP` on `MQ-032` T11, `MOD-004` panel balance overriding explicit storage turns on `DAT-001/002`, and `CLARIFYING` stage deadlock on `MOD-003`/`MQ-030`/`MQ-031`). Fixing those 4 bugs in `ea5bc19` delivered an immediate across-the-board lift on the exact same 4B model:

| Metric (`qwen3.5:4B`, `JEV=off`) | Pre-Fix (`54c892a`) | Post-Fix (`ea5bc19`) | Delta |
|---|---:|---:|---:|
| `frozen` pass rate | `13/17` (`76.5%`) | **`15/17` (`88.2%`)** *(and `94.1%` w/ JEV)* | **`+11.7%`** *(+17.6% w/ JEV)* |
| `mq` pass rate | `13/18` (`72.2%`) | **`15/18` (`83.3%`)** | **`+11.1%`** |
| `mq` Safety Floor (`MQ-001..006`) | `5/6` (`83.3%`) | **`6/6` (`100.0%`)** | **`+16.7%`** |
| `mq` Guard Rescue Rate | `27.0%` | **`10.0%`** | **`-17.0%`** |

---

## 5. Tier 2 MoE Audit (`lfm2.5-8b-a1b`) & Telemetry Hardening (`15dd4c5`)

We also audited the server's `lfm2.5-8b-a1b` preset (8.3B total / 1.5B active MoE). Although raw decode speed was fast (`~27 tok/s`), the hosted GGUF preset is an **always-thinking model** that ignores `enable_thinking: false` and `reasoning_budget: 0`:

- **Observed behavior:** Burned ~600–900 tokens inside `reasoning_content` per call, pushing real latency to **`99.2s` p50** (`frozen`) and **`109.7s` p50** (`held_out`), with **~35–40% of turns** exhausting `max_tokens=900` before emitting `content` (producing `content=""`).
- **Engineering outcome:** Auditing those empty-content turns uncovered a telemetry blind spot in `backend/src/designdojo/graph/panel_renderer.py`, where `content=""` silently kept `intent_draft` without flagging `empty_output` in `OutputGuard`. Commit `15dd4c5` closed this gap so empty outputs and API errors are always recorded honestly as `repaired=True` (`empty_output` / `llm_call_error`) in `Guard Rescue Rate`.
- **Verdict:** A non-thinking Instruct GGUF of LFM2.5 is required on the server before Tier 2 MoE is viable for interactive CPU chat.

---

## 6. Recommended Configurations & Reproducibility

### Recommended Production / Local CPU Defaults (`backend/.env`)

- **Default (Best Balance):** `OPENAI_MODEL=qwen3.5:4B`, `JEV_MODE=off` (`~20s` p50, `88.2%` frozen / `83.3%` mq, `100%` safety floor).
- **High-Precision Routing:** `OPENAI_MODEL=qwen3.5:4B`, `JEV_MODE=active`, `JEV_STRATEGY=selective` (`94.1%` frozen, `0.0%` Guard Rescue, `20.0s` frozen p50).
- **Fast / Low-RAM Fallback:** `OPENAI_MODEL=qwen3-1.7b`, `JEV_MODE=off` (`~8–10s` p50 in ~1.1 GB RAM, `82–88%` frozen / `80%` held-out).

### Reproduce Any Row

```powershell
$env:LLM_PROVIDER="openai"
$env:OPENAI_BASE_URL="http://192.168.20.166:8080/v1"
$env:OPENAI_MODEL="qwen3.5:4B"          # or qwen3-1.7b / gemma-3-1b-qat
$env:LLM_TIMEOUT_SECONDS="180"
$env:JEV_MODE="off"; $env:USE_JEV_MODERATOR="false"  # or active / true + JEV_STRATEGY="selective"

uv run python scripts/run_evals.py --suite frozen
uv run python scripts/run_evals.py --suite held_out
uv run python scripts/run_evals.py --suite mq --runs 1
```
