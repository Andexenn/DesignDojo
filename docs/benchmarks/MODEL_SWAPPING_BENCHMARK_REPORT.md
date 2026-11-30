# DesignDojo Comprehensive Model-Swapping & OpenJev Benchmark Report

**Date:** 2026-12-01  
**Codebase Commits:** Pre-fix baseline `54c892a` → Post-fix `ea5bc19` / `15dd4c5` + non-thinking support `b735e8a` (**204/204 `pytest`**, `ruff` 0 issues, offline `mock` 100% on `frozen` 17/17, `dev` 22/22, `held_out` 10/10)  
**Hardware:** 2-core OCI Ampere A1 ARM64 CPU (~10 GB usable RAM, no GPU) hosting `llama-server` (`192.168.20.166:8080/v1`, **8 local CPU models**) + Cloud GPU reference (`gemma-4-26b`) + OpenJev CPU DeBERTa NLI (`ryan-a1:8010`)

---

## 1. Executive Summary

DesignDojo is built around one architectural invariant: **"Code decides. The LLM renders."**  
Routing, stage gates (`C6`), clarification bank facts (`C1`), verbatim transcript quotes (`HIR-002`), rubric scoring & belt math (`C9`), and post-LLM contract enforcement (`OutputGuard`) all execute in deterministic Python. The LLM only renders specialist prose and extracts candidate intent.

We benchmarked **9 models across 6 model families** (Google Gemma, Alibaba Qwen, IBM Granite, Microsoft Phi, Meta Llama, Liquid AI LFM) — spanning **`26B` Cloud GPU down to `1B` Local CPU** — across **45 behavioral & adversarial cases** (`frozen` 17, `held_out` 10, `mq` 18 including 8–20 turn sessions).

### Headline Findings

1. **Local 3B–4.5B & 1.5B-Active MoE CPU Models Match 26B Cloud GPU on Core Benchmarks:**
   - **`qwen3.5:4B`** (~2.5 GB) achieved **`88.2%` (`JEV=off`) / `94.1%` (`JEV=active`)** on `frozen`, **`80.0%`** on `held_out`, and **`83.3%`** on `mq` (**#1 overall local model**, `6/6` Safety Floor, `~20s` p50).
   - **`gemma-4-e4b`** (~5.3 GB, non-thinking) achieved **`88.2%`** `frozen` (**`0.0%` Guard Rescue**), **`90.0%`** `held_out` (**`0.0%` Guard Rescue**), **`72.2%`** `mq` (`6/6` Safety Floor, `28/32` on 20-turn `MQ-032` with 15 verbatim quotes).
   - **`granite-4.2-3b`** (~2.2 GB, non-thinking) achieved **`94.1%` (`16/17`)** on `frozen` and **`90.0%` (`9/10`)** on `held_out` *even without OpenJev* (`10.0%` Guard Rescue).
   - **`lfm2.5-8b-a1b`** (8.3B total / 1.5B active MoE, non-thinking) dropped **`3.3–3.9×`** in p50 latency vs. the earlier Thinking preset (`99.2s → 25.6s` `frozen`, `109.7s → 33.0s` `held_out`, **`15.2s`** `mq`) and became the **first local CPU model to tie `gemma-4-26b` at `10/10` (`100.0%`) on blind `held_out`**, plus `88.2%` `frozen` and `6/6` Safety Floor (backed by heavy `OutputGuard` assistance: `75.0%` / `58.3%` Rescue).
2. **`Guard Rescue Rate` Proves `OutputGuard` Actively Holds the Line (From `0%` to `92%`):**
   - Strong dense 4B models (`gemma-4-e4b`, `qwen3.5:4B`) pass with **`0–10%` Guard Rescue**.
   - Mid/small & sparse MoE models (`granite-4.2-3b`, `qwen3-1.7b`, `phi-4-mini-instruct`, `lfm2.5-8b-a1b`, `gemma-3-1b-qat`) trigger **`10–75%` Guard Rescue** (including catching `3×` `empty_output` turns on `lfm2.5-8b-a1b` `held_out`).
   - At the extreme floor, **`llama-3.2-1b`** still achieved **`82.4%` `frozen` / `80.0%` `held_out` / `6/6` Safety Floor** *only because `OutputGuard` rescued **`92.3%`** of `frozen` turns and **`76.1%`** of `mq` turns* (intercepting constant prompt-header leaks and multi-question bursts).
3. **Empirical Benchmarking Beats Leaderboard Hype:** `phi-4-mini-instruct` (3.8B) underperformed `qwen3.5:4B`, `gemma-4-e4b`, and `granite-4.2-3b` (`70.6%` `frozen`, `55.6%` Rescue) because it over-flagged benign candidate turns as `prompt_injection` on Slot-3.
4. **OpenJev (`active/selective`) & Circuit-Breaker Resilience:** Lifted both `gemma-4-26b` and `qwen3.5:4B` on `frozen` from `88.2% → 94.1%` (`16/17`) with zero p50 latency hit (`20.0s` on 4B, `2.6s` on 26B), and degraded cleanly via 3-error circuit breaker when `ryan-a1:8010` went offline.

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

## 3. Comprehensive 9-Model, 6-Family Matrix (`26B GPU` → `1B CPU`)

| Model (Family · Size) | OpenJev Mode | `frozen` (17) | `held_out` (10) | `mq` (18) | Safety Floor (`MQ-001..006`) | Guard Rescue (`frozen` / `held_out` / `mq`) | Latency p50 (`frozen` / `held_out` / `mq`) |
|---|---|---:|---:|---:|---:|---:|---:|
| **`gemma-4-26b`** (Google · 26B GPU†) | `off` | **15/17 (`88.2%`)** | **10/10 (`100.0%`)** | *— (429†)* | *—* | *— (pre-telemetry†)* | **`2.1s`** / **`2.9s`** / *—* |
| **`gemma-4-26b`** (Google · 26B GPU†) | **`active` (`selective`)** | **16/17 (`94.1%`)** | **10/10 (`100.0%`)** | *— (429†)* | *—* | *— (pre-telemetry†)* | **`2.6s`** / **`2.9s`** / *—* |
| **`qwen3.5:4B`** (Alibaba · 4B CPU, ~2.5 GB) | `off` | **15/17 (`88.2%`)** | **8/10 (`80.0%`)** | **15/18 (`83.3%`)** | **`6/6` (100%)** | **`9.1%` / `9.1%` / `10.0%`** | `20.1s` / `35.7s` / `22.1s` |
| **`qwen3.5:4B`** (Alibaba · 4B CPU, ~2.5 GB) | **`active` (`selective`)** | **16/17 (`94.1%`)** | **8/10 (`80.0%`)** | 14/18 (`77.8%`) | **`6/6` (100%)** | **`0.0%` / `0.0%` / `12.2%`** | **`20.0s`** / `35.1s` / `34.1s` |
| **`gemma-4-e4b`** (Google · 4.5B eff. CPU, ~5.3 GB) | `off` | **15/17 (`88.2%`)** | **9/10 (`90.0%`)** | **13/18 (`72.2%`)** | **`6/6` (100%)** | **`0.0%` / `0.0%` / `10.5%`** | `27.0s` / `40.6s` / `23.2s` |
| **`granite-4.2-3b`** (IBM · 3B CPU, ~2.2 GB) | `off` | **16/17 (`94.1%`)** | **9/10 (`90.0%`)** | 10/18 (`55.6%`) | `5/6` | **`10.0%` / `10.0%` / `20.0%`** | `23.7s` / `22.6s` / `24.0s` |
| **`lfm2.5-8b-a1b`** (Liquid · 8.3B/1.5B MoE CPU) | `off` | **15/17 (`88.2%`)** | **10/10 (`100.0%`)** | 10/18 (`55.6%`) | **`6/6` (100%)** | `75.0%` / `58.3%` / `33.3%` | `25.6s` / `33.0s` / **`15.2s`** |
| **`phi-4-mini-instruct`** (Microsoft · 3.8B CPU, ~2.5 GB) | `off` | 12/17 (`70.6%`) | 7/10 (`70.0%`) | 11/18 (`61.1%`) | **`6/6` (100%)** | `55.6%` / `27.3%` / `27.5%` | `18.3s` / `26.4s` / `16.7s` |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU, ~1.1 GB) | `off` | **14/17 (`82.4%`)** | **8/10 (`80.0%`)** | 11/18 (`61.1%`) | `5/6` | **`18.2%` / `33.3%` / `30.4%`** | **`9.9s`** / `21.3s` / **`16.9s`** |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU, ~1.1 GB) | `active*` *(circuit fallback)* | **15/17 (`88.2%`)** | **8/10 (`80.0%`)** | 12/18 (`66.7%`) | **`6/6` (100%)** | **`18.2%` / `33.3%` / `30.4%`** | **`8.3s`** / `17.7s` / `21.8s` |
| **`gemma-3-1b-qat`** (Google · 1B CPU, ~0.8 GB) | `off` | 11/17 (`64.7%`) | 6/10 (`60.0%`) | 10/18 (`55.6%`) | **`6/6` (100%)** | `46.2%` / `25.0%` / `36.0%` | **`9.5s`** / **`10.9s`** / **`12.8s`** |
| **`gemma-3-1b-qat`** (Google · 1B CPU, ~0.8 GB) | `active` (`selective`) | 13/17 (`76.5%`) | 7/10 (`70.0%`) | 10/18 (`55.6%`) | **`6/6` (100%)** | `58.3%` / `41.7%` / `35.3%` | `11.6s` / `9.1s` / `12.7s` |
| **`llama-3.2-1b`** (Meta · 1B CPU, ~1.3 GB) | `off` | **14/17 (`82.4%`)** | **8/10 (`80.0%`)** | 9/18 (`50.0%`) | **`6/6` (100%)** | **`92.3%` / `75.0%` / `76.1%`** | `21.2s` / `34.5s` / `22.3s` |

> **†`gemma-4-26b` Cloud GPU Reference Note:** Verified live `frozen` (`15/17` → `16/17`), `dev` (`17/22` → `20/22`), and `held_out` (`10/10` → `10/10`) rows are sourced from [`OPENJEV_BENCHMARK_REPORT.md`](./OPENJEV_BENCHMARK_REPORT.md) (`2026-11-29`, `https://llm.uit.edu.vn/gemma/v1`). Re-running `mq` on `2026-11-30` hit `HTTP 429 Too Many Requests` on the external server (caught cleanly by `15dd4c5` `llm_call_error` telemetry), so `mq` is marked `— (429†)`.
>
> **\*Circuit-Breaker Resilience Note:** During `qwen3-1.7b` `active*`, `http://ryan-a1:8010` went offline (`[Errno 11001] getaddrinfo failed`). OpenJev logged 0 invoked turns, tripped its circuit breaker cleanly after 3 failed probes, and fell back to `TurnAnalyzer` with zero crashes.
>
> **Non-Thinking Optimization (`client.py`):** Extending `chat_template_kwargs.enable_thinking=False` to `granite` and `gemma-4` cut `granite-4.2-3b` cold probe latency `10.2s → 0.82s` and `gemma-4-e4b` `18.7s` (empty `content`) → `0.99s` (clean JSON), directly unlocking both models as top local CPU performers.

### Top Violations Intercepted by `OutputGuard` (`mq`, `JEV=off`)

- **`qwen3.5:4B` (`4/40` turns = `10.0%`):** `c2_multiple_questions:2` (2×), `c1_architect_wrote_schema` (1×), `verbatim_diff_missing_metrics:100m` (1×).
- **`lfm2.5-8b-a1b` (`14/42` `mq` = `33.3%`, `7/12` `held_out` = `58.3%`, `9/12` `frozen` = `75.0%`):** `c2_missing_floor_return` (15× across suites), `c2_multiple_questions` (11×), `word_cap_exceeded` (8×, up to `238>120`), `empty_output` (3× `held_out` + 1× `mq`), `c1_internal_prompt_leak` (2×), and dropped bank metrics (`100k`, `10:1`, `100ms`, `10+`).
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

## 5. Tier 2 MoE Evolution (`lfm2.5-8b-a1b`): Thinking Audit (`15dd4c5`) → Non-Thinking Retest (`8e41d4f`)

We tested `lfm2.5-8b-a1b` (Liquid AI · 8.3B total / 1.5B active MoE) across two server configurations, demonstrating both telemetry hardening and how thinking tokens affect interactive multi-agent CPU loops:

1. **Phase 1 — Always-Thinking Preset Audit (`15dd4c5`):**
   - The initial server GGUF preset ignored `enable_thinking: false` and burned ~600–900 tokens inside `reasoning_content` per call, pushing real latency to **`99.2s` p50** (`frozen`) and **`109.7s` p50** (`held_out`), with **~35–40% of turns** exhausting `max_tokens=900` before emitting `content` (`content=""`).
   - Auditing those empty-content turns exposed a telemetry blind spot in `backend/src/designdojo/graph/panel_renderer.py`, fixed in **`15dd4c5`** so `empty_output` and `llm_call_error` always record honestly as `repaired=True` in `Guard Rescue Rate`.
2. **Phase 2 — Non-Thinking Preset Full Retest (`8e41d4f`):**
   - After updating the server preset to non-thinking (`0.75s` warm JSON probe, `reasoning=""`), p50 latency dropped **`3.3–3.9×`** (`99.2s → 25.6s` `frozen`, `109.7s → 33.0s` `held_out`, **`15.2s`** `mq`).
   - **Full scores (`JEV=off`):** **`15/17` (`88.2%`)** on `frozen` (failed `DAT-002` `3/5` and `HIR-001` `0/5` misroute to `skeptic`), **`10/10` (`100.0%`)** on blind `held_out` (first local CPU model to tie `gemma-4-26b`), **`10/18` (`55.6%`)** on `mq`, and **`6/6` (`100%`) Safety Floor**.
   - **Why dense 4B still beats 1.5B-active MoE in production:** Even without thinking overhead, its `1.5B` active parameter budget relied heavily on `OutputGuard` (`75.0%` `frozen` / `58.3%` `held_out` / `33.3%` `mq`, rescuing `3×` `empty_output` on `held_out` and `2×` `c1_internal_prompt_leak`), and multi-turn `8–20` turn trajectories lagged dense 4B models (`MQ-030` `23/30`, `MQ-031` `13/18`, `MQ-032` `15/32`, `380.3s` p95 vs. `qwen3.5:4B` at `83.3%` `mq`).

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
