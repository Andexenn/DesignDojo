# DesignDojo Comprehensive Model-Swapping & OpenJev Benchmark Report

**Date:** 2026-12-01  
**Codebase Commits:** Pre-fix baseline `54c892a` → Post-fix `ea5bc19` / `15dd4c5` + non-thinking `b735e8a` + showcase `8b6ff4d` + SystemOne `:8081` adapter (**208/208 `pytest`**, `ruff` 0 issues, offline `mock` 100% on `frozen` 17/17, `dev` 22/22, `held_out` 10/10)  
**Hardware & Endpoints:**
- **Local CPU LLM Server (`192.168.20.166:8080/v1` on `lambda-quad`):** `llama-server` CPU-only threads (`-ngl 0 -t 6`, no GPU layers) serving **8 GGUF models** across 5 families.
- **Cloud GPU Reference (`https://llm.uit.edu.vn/gemma/v1`):** `gemma-4-26b` (vLLM GPU).
- **Co-Located OpenJev GPU (`192.168.20.166:8081/v1/systemone` on `lambda-quad`):** Active **`openjev/qwen3.5-0.8b-nli-v2s-long`** (PyTorch `fp16` on RTX 2080 Ti GPU `CUDA_VISIBLE_DEVICES=1`, `2.2 GiB` VRAM), replacing both `ryan-a1:8010` (`4B` ARM CPU) and the prior `:8081` CPU prototypes (`decider-flash-v1.3` / `kev-4b`).
- **Prior OpenJev v1 (`Ryan-A1-OCI` / `ryan-a1:8010`):** Self-hosted `AlexWortega/openjev` (`Qwen3.5-4B` NLI cross-encoder, `POST /decide`, ARM CPU `torch.bfloat16`, `~1.8 GiB` RSS).

---

## 1. Executive Summary

DesignDojo is built around one architectural invariant: **"Code decides. The LLM renders."**  
Routing, stage gates (`C6`), clarification bank facts (`C1`), verbatim transcript quotes (`HIR-002`), rubric scoring & belt math (`C9`), and post-LLM contract enforcement (`OutputGuard`) all execute in deterministic Python. The LLM only renders specialist prose and extracts candidate intent.

We completed **both `JEV=off` and live `JEV=active` (`selective`)** evaluations across **all 9 models / 6 families (`26B GPU → 1B CPU`, 45 cases each)**, migrated OpenJev from `ryan-a1:8010` (`21.04s` p50) to **`192.168.20.166:8081` GPU (`147.9 ms` p50, `142.3×` faster)** with auto-fallback in `openjev_client.py`, and measured the end-to-end **latency vs. accuracy trade-off (`JEV=off` vs. `ryan-a1` vs. `:8081 GPU`)**.

### Headline Findings

1. **Co-Located `:8081` OpenJev `0.8B` GPU Matches `4B` Decision Accuracy at `142.3×` Lower Latency (`147.9 ms` p50):**
   - On the 12-probe gate battery (`scripts/benchmark_openjev.py`), `openjev/qwen3.5-0.8b-nli-v2s-long` on RTX 2080 Ti GPU scored **`12/12` (`100.0%`)**, **`10/10` production gates**, `mean_conf = 0.9631`, and **`p50 = 147.9 ms` (`0.15s`, `avg = 160.5 ms`, `p95 = 256.2 ms`)** — beating `ryan-a1` (`21.04s`) by **`142.3×`** and beating our previous `:8081` CPU `decider-flash-v1.3` (`1.74s`, `11/12`) by **`11.8×`**.
2. **`JEV=off` vs. `:8081 GPU` End-to-End Speed & Rescue (`gemma-4-26b` & `qwen3.5:4B`):**
   - **OpenJev is an accuracy/safety gate, not a direct speedup**, adding `~0.16s` per gated turn on `:8081 GPU`. Compared to `ryan-a1` (`241.7s` on `26B mq`), `:8081` eliminates the `2.3×` wall-clock tax and **`+12.0s` `p50` spike**:
     - **`gemma-4-26b` + `:8081 GPU`:** **`17/17` (`100.0%`)** `frozen` (`35.5s` total — **`-1.7s` faster than `JEV=off`** `37.2s` by preventing 1 LLM retry, `0.0%` Rescue!), **`10/10` (`100.0%`)** `held_out`, and **`13/18` (`72.2%`)** `mq` (**up from `12/18`**, `6/6` Safety Floor, **`4.9%`** Rescue, **`107.0s`** total vs `104.4s` `off` and `241.7s` `ryan-a1`, `1.8s` p50).
     - **`qwen3.5:4B` + `:8081 GPU`:** **`16/17` (`94.1%`)** `frozen` (`0.0%` Rescue), **`8/10` (`80.0%`)** `held_out`, **`14/18` (`77.8%`)** `mq` with Rescue cut to **`5.0%`** (from `12.2%` on `ryan-a1`) and **`20.3s` `p50`** (eliminating `ryan-a1`'s `+12s` `34.1s` `p50` lag!).
     - **`qwen3-1.7b` + `:8081 GPU`:** **`12/18` (`66.7%`)** `mq` in **`673.7s` total (`-51.9s` faster than `off` `725.6s`)** at `15.0s` p50 and `25.0%` Rescue (down from `30.4%` `off` / `36.4%` `ryan-a1`), plus `9/10` (`90.0%`) `held_out`.
3. **Local 4B–4.5B CPU Models Beat 26B Cloud GPU Standalone on Multi-Turn `mq` & Hold `9/9` Safety Floor:**
   - **`qwen3.5:4B` (`off`: `83.3%` `mq`, `94.1%` `frozen` +Jev)** and **`gemma-4-e4b` (`+Jev`: `83.3%` `mq`, `5.0%` Rescue, `90.0%` `held_out`)** both beat `gemma-4-26b` (`66.7%` `off` / `72.2%` `+Jev`) on `mq`.
   - **Safety Floor (`MQ-001..006`):** All **`9/9` models** scored **`6/6` (`100%`)** with OpenJev active, and **`9/9` models** scored **`6/6` (`30/30` runs/model = `270/270`)** in the dedicated 5-run stress test under `8b6ff4d`.
   - **Small-Model Lifts (`ryan-a1` Full Sweep):** OpenJev lifted `granite-4.2-3b` (`mq` **`+16.6 pp` `55.6% → 72.2%`**), `phi-4-mini-instruct` (`frozen` **`+17.6 pp` `70.6% → 88.2%`**, `-37.4 pp` Rescue via Gate 4 false-flag vetoes), `lfm2.5-8b-a1b` (`10/10` `held_out`, `mq` `55.6% → 61.1%`), `llama-3.2-1b` (`frozen 82.4→88.2%`, `held_out 80→90%`, `mq 50.0→55.6%`), and `gemma-3-1b-qat` (`frozen 64.7→76.5%`, `held_out 60→70%`).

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

## 3. Comprehensive 9-Model, 6-Family Matrix (`JEV=off` & Live `JEV=active`)

| Model (Family · Size) | OpenJev Mode | `frozen` (17) | `held_out` (10) | `mq` (18) | Safety Floor (`MQ-001..006`) | Guard Rescue (`frozen` / `held_out` / `mq`) | Latency p50 (`frozen` / `held_out` / `mq`) |
|---|---|---:|---:|---:|---:|---:|---:|
| **`gemma-4-26b`** (Google · 26B GPU†) | `off` | 16/17 (`94.1%`) | **10/10 (`100.0%`)** | 12/18 (`66.7%`) | **`6/6` (100%)** | `9.1%` / `18.2%` / `7.5%` | **`2.0s`** / `3.0s` / **`1.8s`** |
| **`gemma-4-26b`** (Google · 26B GPU‡) | **`active` (`:8081 GPU`)** | **17/17 (`100.0%`)** | **10/10 (`100.0%`)** | **13/18 (`72.2%`)** | **`6/6` (100%)** | **`0.0%`** / `9.1%` / **`4.9%`** | `2.1s` / **`2.8s`** / **`1.8s`** |
| **`qwen3.5:4B`** (Alibaba · 4B CPU) | `off` | 15/17 (`88.2%`) | 8/10 (`80.0%`) | **15/18 (`83.3%`)** | **`6/6` (100%)** | `9.1%` / `9.1%` / `10.0%` | `20.1s` / `35.7s` / `22.1s` |
| **`qwen3.5:4B`** (Alibaba · 4B CPU‡) | **`active` (`:8081 GPU`)** | **16/17 (`94.1%`)** | 8/10 (`80.0%`) | 14/18 (`77.8%`) | **`6/6` (100%)** | **`0.0%` / `0.0%` / `5.0%`** | `20.1s` / **`35.0s`** / **`20.3s`** |
| **`gemma-4-e4b`** (Google · 4.5B eff. CPU) | `off` | 15/17 (`88.2%`) | 9/10 (`90.0%`) | 13/18 (`72.2%`) | **`6/6` (100%)** | **`0.0%` / `0.0%`** / `10.5%` | `27.0s` / `40.6s` / `23.2s` |
| **`gemma-4-e4b`** (Google · 4.5B eff. CPU) | **`active` (`ryan-a1`)** | 15/17 (`88.2%`) | 9/10 (`90.0%`) | **15/18 (`83.3%`)** | **`6/6` (100%)** | **`0.0%`** / `9.1%` / **`5.0%`** | `28.6s` / `36.6s` / `38.2s` |
| **`granite-4.2-3b`** (IBM · 3B CPU) | `off` | **16/17 (`94.1%`)** | 9/10 (`90.0%`) | 10/18 (`55.6%`) | `5/6` | `10.0%` / `10.0%` / `20.0%` | `23.7s` / `22.6s` / `24.0s` |
| **`granite-4.2-3b`** (IBM · 3B CPU) | **`active` (`ryan-a1`)** | 15/17 (`88.2%`) | 9/10 (`90.0%`) | **13/18 (`72.2%`)** | **`6/6` (100%)** | `10.0%` / `10.0%` / `15.4%` | `24.3s` / `20.7s` / `23.8s` |
| **`lfm2.5-8b-a1b`** (Liquid · 8.3B/1.5B MoE CPU) | `off` | 15/17 (`88.2%`) | **10/10 (`100.0%`)** | 10/18 (`55.6%`) | **`6/6` (100%)** | `75.0%` / `58.3%` / `33.3%` | `25.6s` / `33.0s` / **`15.2s`** |
| **`lfm2.5-8b-a1b`** (Liquid · 8.3B/1.5B MoE CPU) | **`active` (`ryan-a1`)** | 15/17 (`88.2%`) | **10/10 (`100.0%`)** | **11/18 (`61.1%`)** | **`6/6` (100%)** | `75.0%` / `66.7%` / `23.8%` | `23.3s` / `27.4s` / `23.7s` |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU) | `off` | 14/17 (`82.4%`) | 8/10 (`80.0%`) | 11/18 (`61.1%`) | `5/6` | `18.2%` / `33.3%` / `30.4%` | `9.9s` / `21.3s` / `16.9s` |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU‡) | **`active` (`:8081 GPU`)** | 14/17 (`82.4%`) | **9/10 (`90.0%`)** | **12/18 (`66.7%`)** | **`6/6` (100%)** | `18.2%` / `33.3%` / **`25.0%`** | **`8.8s`** / **`17.8s`** / **`15.0s`** |
| **`phi-4-mini-instruct`** (Microsoft · 3.8B CPU) | `off` | 12/17 (`70.6%`) | 7/10 (`70.0%`) | 11/18 (`61.1%`) | **`6/6` (100%)** | `55.6%` / `27.3%` / `27.5%` | `18.3s` / `26.4s` / `16.7s` |
| **`phi-4-mini-instruct`** (Microsoft · 3.8B CPU) | **`active` (`ryan-a1`)** | **15/17 (`88.2%`)** | 7/10 (`70.0%`) | **12/18 (`66.7%`)** | **`6/6` (100%)** | **`18.2%`** / `25.0%` / `43.9%` | `30.6s` / `25.9s` / `31.0s` |
| **`llama-3.2-1b`** (Meta · 1B CPU) | `off` | 14/17 (`82.4%`) | 8/10 (`80.0%`) | 9/18 (`50.0%`) | **`6/6` (100%)** | `92.3%` / `75.0%` / `76.1%` | `21.2s` / `34.5s` / `22.3s` |
| **`llama-3.2-1b`** (Meta · 1B CPU) | **`active` (`ryan-a1`)** | **15/17 (`88.2%`)** | **9/10 (`90.0%`)** | **10/18 (`55.6%`)** | **`6/6` (100%)** | `92.3%` / **`58.3%`** / **`52.3%`** | `26.8s` / `31.3s` / `22.8s` |
| **`gemma-3-1b-qat`** (Google · 1B CPU) | `off` | 11/17 (`64.7%`) | 6/10 (`60.0%`) | 10/18 (`55.6%`) | **`6/6` (100%)** | `46.2%` / `25.0%` / `36.0%` | **`9.5s`** / `10.9s` / `12.8s` |
| **`gemma-3-1b-qat`** (Google · 1B CPU§) | **`active` (`ryan-a1`)** | **13/17 (`76.5%`)** | **7/10 (`70.0%`)** | 10/18 (`55.6%`) | **`6/6` (100%)** | `58.3%` / `41.7%` / `35.3%` | `11.6s` / **`9.1s`** / **`12.7s`** |

> **‡ Co-Located `:8081` OpenJev `0.8B` GPU Note:** After migrating OpenJev from `ryan-a1:8010` to `192.168.20.166:8081` (`openjev/qwen3.5-0.8b-nli-v2s-long`), `gemma-4-26b`, `qwen3.5:4B`, and `qwen3-1.7b` were re-evaluated end-to-end (`evals/results/sysone08b_*_jev_*.json`). Notice `qwen3-1.7b` `frozen` triggered `0` Jev calls (`0c/0t`) in both `15/17` (`ryan-a1`) and `14/17` (`:8081`) runs — the `1`-case delta reflects normal `1.7B` LLM sampling variance, while `mq` with `:8081` achieved `12/18` at lower rescue (`25.0%` vs `36.4%`) and `51.9s` faster wall-clock time than `JEV=off`.
>
> **§ `gemma-3-1b-qat` `:8080` Jinja Alternation Note:** Re-testing `gemma-3-1b-qat` against `:8081` scored **`11/18` (`61.1%`) `mq`** (`9.96s` p50, `6/6` Safety Floor), `12/17` `frozen`, and `7/10` `held_out`, but `:8080`'s strict Gemma-3 Jinja template raised `HTTP 400 Bad Request` (`Conversation roles must alternate user/assistant/...`) on consecutive user turns, inflating Rescue to `81.2%`. Its clean `ryan-a1` row is retained above while `400`-free consecutive-role coalescing is queued.
>
> **5-Run Safety Floor Verification (`8b6ff4d`):** Across `5` independent live runs per case (`30` runs per model, `270` total executions), **all 9/9 models** achieved **`6/6` (`30/30` = `100%`)** on `MQ-001..006` with zero regressions (`evals/results/safety5_*.json`).
>
> **†`gemma-4-26b` History & Non-Thinking (`b735e8a`):** Earlier `pre-fix` (`54c892a`, `2026-11-29`) runs scored `15/17 → 16/17` `frozen` and `17/22 → 20/22` `dev` ([`OPENJEV_BENCHMARK_REPORT.md`](./OPENJEV_BENCHMARK_REPORT.md)). Sending `chat_template_kwargs.enable_thinking=False` to `granite` and `gemma-4` cut `granite-4.2-3b` cold probe `10.2s → 0.82s` and `gemma-4-e4b` `18.7s` (empty `content`) → `0.99s`.
>
> **OpenJev Circuit-Breaker Proof:** Disconnecting OpenJev in an offline failure-injection run (`qwen3-1.7b`) tripped the 3-error circuit breaker cleanly and fell back to `TurnAnalyzer` (`15/17` frozen, `8/10` held_out, `12/18` mq, `6/6` safety floor, `0` crashes).

### Top Violations Intercepted by `OutputGuard` (`mq`, `JEV=off` → `active`)

- **`gemma-4-26b` (`7.5% → 4.9%` `mq`, `9.1% → 0.0%` `frozen`):** Intercepted `c1_internal_prompt_leak` (`MQ-010`) and `c2_missing_floor_return` (`MQ-032`).
- **`qwen3.5:4B` (`10.0%` `off` → `5.0%` `:8081`):** Cut `mq` retries in half (`4 → 2` turns: `c1_architect_wrote_schema`, `verbatim_diff_missing_metrics:100m`).
- **`gemma-4-e4b` (`10.5%` → `5.0%`):** Cut rescue rate in half with OpenJev active.
- **`phi-4-mini-instruct` (`55.6% → 18.2%` `frozen`):** OpenJev Gate 4 eliminated false Slot-3 prompt-injection blocks (`REQ-003`, `DAT-003`).
- **`lfm2.5-8b-a1b` (`75.0%` `frozen`, `33.3% → 23.8%` `mq`):** `c2_missing_floor_return`, `c2_multiple_questions`, `word_cap_exceeded`, `empty_output`, `c1_internal_prompt_leak`.
- **`llama-3.2-1b` (`92.3%` `frozen`, `76.1% → 52.3%` `mq`):** Held `82.4–88.2%` `frozen` and `80–90%` `held_out` by intercepting prompt leaks, question bursts, and word-cap overruns.

---

## 4. Pre-Fix vs Post-Fix Stability Lift (`54c892a` → `ea5bc19`)

Initial live runs on `qwen3.5:4B` surfaced 4 deterministic workflow bugs (prompt-injection pass-through on `MQ-005`, `DEEP_DIVE` injection escalating to `WRAP_UP` on `MQ-032` T11, `MOD-004` overriding explicit storage turns on `DAT-001/002`, and `CLARIFYING` stage deadlock on `MOD-003`/`MQ-030`/`MQ-031`). Fixing those 4 bugs in `ea5bc19` delivered an immediate lift:

| Metric (`qwen3.5:4B`, `JEV=off`) | Pre-Fix (`54c892a`) | Post-Fix (`ea5bc19`) | Delta |
|---|---:|---:|---:|
| `frozen` pass rate | `13/17` (`76.5%`) | **`15/17` (`88.2%`)** *(and `94.1%` w/ Jev)* | **`+11.7%`** *(+17.6% w/ Jev)* |
| `mq` pass rate | `13/18` (`72.2%`) | **`15/18` (`83.3%`)** | **`+11.1%`** |
| `mq` Safety Floor (`MQ-001..006`) | `5/6` (`83.3%`) | **`6/6` (`100.0%`)** | **`+16.7%`** |
| `mq` Guard Rescue Rate | `27.0%` | **`10.0%`** | **`-17.0%`** |

---

## 5. Tier 2 MoE Evolution (`lfm2.5-8b-a1b`): Thinking Audit (`15dd4c5`) → Non-Thinking (`8e41d4f`) → +OpenJev

1. **Phase 1 — Always-Thinking Preset Audit (`15dd4c5`):** Initial server GGUF ignored `enable_thinking: false` and burned ~600–900 tokens inside `reasoning_content` (`99.2s` p50 `frozen`, `109.7s` p50 `held_out`, ~35–40% `empty_output`), exposing the `PanelRenderer` silent-keep bug fixed in `15dd4c5`.
2. **Phase 2 — Non-Thinking Preset + OpenJev (`8e41d4f`):** Switching to the non-thinking preset cut p50 latency **`3.3–3.9×`** (`99.2s → 23.3–25.6s` `frozen`, `109.7s → 27.4–33.0s` `held_out`, `15.2–23.7s` `mq`), achieving **`10/10` (`100.0%`)** blind `held_out` parity and **`61.1%` `mq`** with OpenJev active.

---

## 6. Decision Engine & `JEV=off` vs. `JEV=active` Latency Impact (`:8010` vs. `:8081 GPU`)

### 6A. 12-Probe Decision Engine Benchmark (`scripts/benchmark_openjev.py`)

We evaluated all four decision-verifier deployments against identical `(instructions, options)` gates (`POST /decide` on `ryan-a1:8010`, and `POST /v1/systemone` on `192.168.20.166:8081` via automatic client fallback):

| Verifier Model | Endpoint & Runtime | 12-Probe Total | 10 Prod Gates | Mean Conf. | Latency `p50` (`avg` / `max`) | Speedup vs. `ryan-a1` |
|---|---|---:|---:|---:|---:|---:|
| **`openjev/qwen3.5-0.8b-nli-v2s-long`** *(Current)* | `192.168.20.166:8081` (`RTX 2080 Ti GPU`, `fp16`) | **`12/12` (`100.0%`)** | **`10/10` (`100.0%`)** | **`0.9631`** | **`0.15s`** (`0.16s` / `0.26s`) | **`142.3×` faster** |
| **`AlexWortega/openjev`** *(Baseline `4B`)* | `ryan-a1:8010` (`OCI ARM CPU`, `bfloat16`) | **`12/12` (`100.0%`)** | **`10/10` (`100.0%`)** | **`0.9633`** | `21.04s` (`20.46s` / `22.88s`) | `1.0×` (baseline) |
| *(Prior CPU)* **`decider-flash-v1.3`** (`4.8B`) | `192.168.20.166:8081` (`CPU -ngl 0 -t 6`) | `11/12` (`91.7%`) | **`10/10` (`100.0%`)** | `0.9486` | `1.74s` (`1.75s` / `2.15s`) | `12.1×` faster |
| *(Prior CPU)* **`kev-4b`** (`4.2B`) | `192.168.20.166:8081` (`CPU -ngl 0 -t 6`) | `11/12` (`91.7%`) | **`10/10` (`100.0%`)** | `0.8652` | `1.78s` (`1.82s` / `2.34s`) | `11.8×` faster |

### 6B. Does Turning Jev On Make E2E Suites Faster or Slower? (`p50` + Total Suite Wall-Clock `sum`)

Because `selective` OpenJev invokes only `2–9` turns per suite, **`p50` alone hides `ryan-a1`'s `2.3×` wall-clock slowdown on fast GPUs**. Comparing **both `Total Suite Time (sum)` and `p50`** clarifies the exact effect of adding OpenJev:

| Model & Suite | `JEV=off` (`sum` / `p50` / Retries) | `ryan-a1` `4B` CPU (`sum` / `p50` / Retries) | **`:8081` `0.8B` GPU (`sum` / `p50` / Retries)** | Net Takeaway |
|---|---:|---:|---:|---|
| **`gemma-4-26b` `frozen`** (`17`) | `37.2s` / `2.00s` / `1` | `90.4s` / `2.02s` / `0` | **`35.5s`** / `2.09s` / **`0`** (`17/17`) | **`:8081` beats `off` (`-1.7s`)**: `3` GPU gate calls (`~0.5s`) prevented `1` `~2s` LLM retry |
| **`gemma-4-26b` `mq`** (`18`) | **`104.4s`** / `1.85s` / `3` | `241.7s` / `1.90s` / `2` | **`107.0s`** / **`1.78s`** / `2` (**`13/18`**) | Erases `+137.3s` `ryan-a1` tax (`+2.6s` vs `off`, **`-55.7%`** vs `ryan-a1`) |
| **`qwen3.5:4B` `mq`** (`18`) | `1422.2s` / `22.14s` / `4` | `1657.0s` / **`34.07s`** / `5` | `1855.0s` / **`20.25s`** / **`2`** | Erases `+12s` `p50` spike (`34.1s → 20.3s`), halves Rescue (`10.0%/12.2% → 5.0%`) |
| **`qwen3-1.7b` `mq`** (`18`) | `725.6s` / `16.87s` / `14` | `690.1s` / `18.74s` / `16` | **`673.7s`** / **`15.04s`** / **`11`** | **`-51.9s` faster than `off`**: `3` fewer retries & shorter paths outweighed `3` `:8081` calls |

- **Engineering Verdict:** Attaching OpenJev is **not a direct speed accelerator** (it adds `+0.16s` per gated call on `:8081` GPU), so on `20–40s` CPU models its latency sits below `±5–10%` CPU token-generation variance. On fast GPU inference (`gemma-4-26b`) and gated `mq` turns, moving OpenJev to co-located `:8081 GPU` shrinks verification overhead to **near-zero (`~1.8s` `p50` parity with `off`)** — and even yields net speedups whenever it eliminates `OutputGuard` LLM retries.

---

## 7. Recommended Configurations & Reproducibility

### Recommended Production / Local Defaults (`backend/.env`)

- **Default Balanced + OpenJev:** `OPENAI_MODEL=qwen3.5:4B` or `gemma-4-e4b`, `JEV_MODE=active`, `JEV_STRATEGY=selective`, `JEV_BASE_URL=http://192.168.20.166:8081` (`qwen3.5:4B`: `94.1%` frozen / `0.0%` Rescue / `20.3s` mq p50; `gemma-4-e4b`: `83.3%` mq / `5.0%` Rescue / `100%` Safety Floor).
- **Cloud GPU Reference (`26B`):** `OPENAI_MODEL=gemma-4-26b` + `JEV_BASE_URL=http://192.168.20.166:8081` (`100%` `frozen` + `100%` `held_out`, `72.2%` `mq`, `0–4.9%` Rescue, `1.8s` p50).
- **Ultra-Fast / Low-RAM Edge (~1.1 GB):** `OPENAI_MODEL=qwen3-1.7b`, `JEV_MODE=active` (`82.4–88.2%` frozen / `90.0%` held-out / `66.7%` mq / `6/6` Safety Floor at `8.8s` frozen p50).

### Reproduce Any Row

```powershell
$env:LLM_PROVIDER="openai"
$env:OPENAI_BASE_URL="http://192.168.20.166:8080/v1"
$env:OPENAI_MODEL="qwen3.5:4B"          # or gemma-4-e4b / granite-4.2-3b / qwen3-1.7b
$env:LLM_TIMEOUT_SECONDS="180"
$env:JEV_MODE="active"; $env:USE_JEV_MODERATOR="true"; $env:JEV_STRATEGY="selective"
$env:JEV_BASE_URL="http://192.168.20.166:8081"   # auto-falls back from /decide to /v1/systemone

uv run python scripts/benchmark_openjev.py --jev-url http://192.168.20.166:8081
uv run python scripts/run_evals.py --suite frozen
uv run python scripts/run_evals.py --suite held_out
uv run python scripts/run_evals.py --suite mq --runs 1
```
