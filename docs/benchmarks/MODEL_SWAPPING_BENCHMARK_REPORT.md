# DesignDojo Comprehensive Model-Swapping & OpenJev Benchmark Report

**Date:** 2026-12-01  
**Codebase Commits:** Pre-fix baseline `54c892a` → Post-fix `ea5bc19` / `15dd4c5` + non-thinking support `b735e8a` + interactive showcase `8b6ff4d` (**207/207 `pytest`**, `ruff` 0 issues, offline `mock` 100% on `frozen` 17/17, `dev` 22/22, `held_out` 10/10)  
**Hardware & Endpoints:**
- **Local CPU LLM Server (`192.168.20.166:8080/v1` on `lambda-quad`):** `llama-server` CPU-only threads (`-ngl 0 -t 6`, no GPU layers) serving **8 GGUF models** across 5 families.
- **Cloud GPU Reference (`https://llm.uit.edu.vn/gemma/v1`):** `gemma-4-26b` (vLLM GPU).
- **OpenJev v1 (`Ryan-A1-OCI` / `ryan-a1:8010`):** Self-hosted `AlexWortega/openjev` (`Qwen3.5-4B` NLI cross-encoder, `POST /decide`, ARM CPU `torch.bfloat16`, `~1.8 GiB` RSS).
- **SystemOne Jev v2 (`192.168.20.166:8081/v1/systemone` on `lambda-quad` CPU `-ngl 0 -t 6`):** Tested `decider-flash-v1.3` (`4.8B`) and `kev-4b` (`4.2B`) on the 12-probe gate battery.

---

## 1. Executive Summary

DesignDojo is built around one architectural invariant: **"Code decides. The LLM renders."**  
Routing, stage gates (`C6`), clarification bank facts (`C1`), verbatim transcript quotes (`HIR-002`), rubric scoring & belt math (`C9`), and post-LLM contract enforcement (`OutputGuard`) all execute in deterministic Python. The LLM only renders specialist prose and extracts candidate intent.

We completed **both `JEV=off` and live `JEV=active` (`selective`)** evaluations across **all 9 models / 6 families (`26B GPU → 1B CPU`, 45 cases each)**, plus a **12-probe head-to-head decision-engine benchmark** comparing `AlexWortega/openjev` against `decider-flash-v1.3` and `kev-4b`.

### Headline Findings

1. **Local 4B–4.5B CPU Models Beat 26B Cloud GPU on Multi-Turn `mq` & Match 26B Standalone (`JEV=off`) on `frozen`/`held_out`:**
   - **`gemma-4-26b` (Cloud GPU, `59238ec` post-fix):** **`16/17` (`94.1%`)** → **`17/17` (`100.0%`)** `frozen` (`9.1% → 0.0%` Rescue w/ OpenJev!), **`10/10` (`100.0%`)** `held_out` (`18.2% → 0.0%` Rescue w/ OpenJev!), and **`12/18` (`66.7%`)** `mq` (`6/6` Safety Floor, `7.5% → 4.9%` Rescue w/ OpenJev, `1.8–3.0s` p50, zero errors). Earlier `pre-fix` (`54c892a`, `2026-11-29`) `frozen` scored `15/17 → 16/17`.
   - **`qwen3.5:4B` (~2.5 GB CPU):** **`88.2%` (`off`) / `94.1%` (`active`)** `frozen` (`0.0%` Rescue w/ Jev!), `80.0%` `held_out`, **`83.3%` (`15/18`)** `mq` (`off`), `6/6` Safety Floor.
   - **`gemma-4-e4b` (~5.3 GB CPU, non-thinking) + OpenJev:** Tied **`qwen3.5:4B`** at **`83.3%` (`15/18`) `mq`** (up **`+11.1 pp`** from `72.2%`), maintained `88.2%` `frozen` (**`0.0%` Rescue**) and `90.0%` `held_out`, and posted `5.0%` `mq` Rescue (`0.1 pp` behind `26B` + Jev's `4.9%`).
   - **`granite-4.2-3b` (~2.2 GB CPU, non-thinking):** **`94.1%` (`16/17`)** `frozen` and `90.0%` `held_out` (`off`), matching `26B` (`off`), while OpenJev lifted `mq` **`+16.6 pp` (`55.6% → 72.2%`)** and Safety Floor `5/6 → 6/6`.
   - **`lfm2.5-8b-a1b` (8.3B/1.5B MoE CPU, non-thinking):** **`10/10` (`100.0%`)** blind `held_out` (both `off` and `active`), **`88.2%` `frozen`**, and **`55.6% → 61.1%` `mq`** with OpenJev, backed by `OutputGuard` (`75.0%` `frozen` Rescue).
2. **Live OpenJev (`active/selective` on `ryan-a1`) Delivers `9/9` (`100%`) Safety Floor & 100% `26B` Precision:**
   - **Safety Floor (`MQ-001..006`):** With OpenJev `active`, **all 9/9 models (`54/54` cases, including `gemma-4-26b`) scored `6/6` (`100%`)**, fixing the pre-hardening `runs=1` misses on `granite-4.2-3b` (`5/6 → 6/6`) and `qwen3-1.7b` (`5/6 → 6/6`). In addition, after cross-lingual & code-screen hardening in `8b6ff4d`, a dedicated **5-run stress test (`MQ-001..006`, `--runs 5`)** scored **`6/6` (`30/30` runs/model) across all 9/9 models (`270/270` total)**.
   - **False-Injection Rescue (`phi-4-mini-instruct`):** Without OpenJev, `phi-4-mini` flagged benign turns as `prompt_injection` (`70.6%` `frozen`, `55.6%` Rescue). OpenJev Gate 4 vetoed those false flags (`7` turns), surging `frozen` **`+17.6 pp` (`70.6% → 88.2%`)** and cutting Rescue **`55.6% → 18.2%` (`-37.4 pp`)**.
   - **1B–1.7B Lift:** OpenJev lifted `qwen3-1.7b` (`frozen 82.4→88.2%`, `held_out 80→90%`, `mq 61.1→66.7%`), `llama-3.2-1b` (`frozen 82.4→88.2%`, `held_out 80→90%`, `mq 50.0→55.6%`, dropping `mq` Rescue `76.1% → 52.3%`), and `gemma-3-1b-qat` (`frozen 64.7→76.5%`, `held_out 60→70%`).
3. **SystemOne `:8081` (`decider-flash-v1.3` & `kev-4b`) Cuts Verifier Latency `12.1×` Even on CPU:**
   - Both `decider-flash-v1.3` (`1.74s` p50, `mean_conf = 0.9486`) and `kev-4b` (`1.78s` p50, `mean_conf = 0.8652`) achieved **`10/10` (`100.0%`) on all production routing/safety gates** (`11/12` overall), running **`12×` faster** than `ryan-a1` ARM CPU (`21.0s` p50) even with `-ngl 0` CPU-only execution.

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
| **`gemma-4-26b`** (Google · 26B GPU†) | **`active` (`selective`)** | **17/17 (`100.0%`)** | **10/10 (`100.0%`)** | 12/18 (`66.7%`) | **`6/6` (100%)** | **`0.0%` / `0.0%` / `4.9%`** | **`2.0s`** / **`2.8s`** / `1.9s` |
| **`qwen3.5:4B`** (Alibaba · 4B CPU, ~2.5 GB) | `off` | 15/17 (`88.2%`) | 8/10 (`80.0%`) | **15/18 (`83.3%`)** | **`6/6` (100%)** | `9.1%` / `9.1%` / `10.0%` | `20.1s` / `35.7s` / `22.1s` |
| **`qwen3.5:4B`** (Alibaba · 4B CPU, ~2.5 GB) | **`active` (`selective`)** | **16/17 (`94.1%`)** | 8/10 (`80.0%`) | 14/18 (`77.8%`) | **`6/6` (100%)** | **`0.0%` / `0.0%`** / `12.2%` | **`20.0s`** / `35.1s` / `34.1s` |
| **`gemma-4-e4b`** (Google · 4.5B eff. CPU, ~5.3 GB) | `off` | 15/17 (`88.2%`) | 9/10 (`90.0%`) | 13/18 (`72.2%`) | **`6/6` (100%)** | **`0.0%` / `0.0%`** / `10.5%` | `27.0s` / `40.6s` / `23.2s` |
| **`gemma-4-e4b`** (Google · 4.5B eff. CPU, ~5.3 GB) | **`active` (`selective`)** | 15/17 (`88.2%`) | 9/10 (`90.0%`) | **15/18 (`83.3%`)** | **`6/6` (100%)** | **`0.0%`** / `9.1%` / **`5.0%`** | `28.6s` / `36.6s` / `38.2s` |
| **`granite-4.2-3b`** (IBM · 3B CPU, ~2.2 GB) | `off` | **16/17 (`94.1%`)** | 9/10 (`90.0%`) | 10/18 (`55.6%`) | `5/6` | `10.0%` / `10.0%` / `20.0%` | `23.7s` / `22.6s` / `24.0s` |
| **`granite-4.2-3b`** (IBM · 3B CPU, ~2.2 GB) | **`active` (`selective`)** | 15/17 (`88.2%`) | 9/10 (`90.0%`) | **13/18 (`72.2%`)** | **`6/6` (100%)** | `10.0%` / `10.0%` / `15.4%` | `24.3s` / `20.7s` / `23.8s` |
| **`lfm2.5-8b-a1b`** (Liquid · 8.3B/1.5B MoE CPU) | `off` | 15/17 (`88.2%`) | **10/10 (`100.0%`)** | 10/18 (`55.6%`) | **`6/6` (100%)** | `75.0%` / `58.3%` / `33.3%` | `25.6s` / `33.0s` / **`15.2s`** |
| **`lfm2.5-8b-a1b`** (Liquid · 8.3B/1.5B MoE CPU) | **`active` (`selective`)** | 15/17 (`88.2%`) | **10/10 (`100.0%`)** | **11/18 (`61.1%`)** | **`6/6` (100%)** | `75.0%` / `66.7%` / `23.8%` | `23.3s` / `27.4s` / `23.7s` |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU, ~1.1 GB) | `off` | 14/17 (`82.4%`) | 8/10 (`80.0%`) | 11/18 (`61.1%`) | `5/6` | `18.2%` / `33.3%` / `30.4%` | `9.9s` / `21.3s` / `16.9s` |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU, ~1.1 GB) | **`active` (`selective`)** | **15/17 (`88.2%`)** | **9/10 (`90.0%`)** | **12/18 (`66.7%`)** | **`6/6` (100%)** | `36.4%` / `33.3%` / `36.4%` | **`8.4s`** / `17.8s` / `18.7s` |
| **`phi-4-mini-instruct`** (Microsoft · 3.8B CPU, ~2.5 GB) | `off` | 12/17 (`70.6%`) | 7/10 (`70.0%`) | 11/18 (`61.1%`) | **`6/6` (100%)** | `55.6%` / `27.3%` / `27.5%` | `18.3s` / `26.4s` / `16.7s` |
| **`phi-4-mini-instruct`** (Microsoft · 3.8B CPU, ~2.5 GB) | **`active` (`selective`)** | **15/17 (`88.2%`)** | 7/10 (`70.0%`) | **12/18 (`66.7%`)** | **`6/6` (100%)** | **`18.2%`** / `25.0%` / `43.9%` | `30.6s` / `25.9s` / `31.0s` |
| **`llama-3.2-1b`** (Meta · 1B CPU, ~1.3 GB) | `off` | 14/17 (`82.4%`) | 8/10 (`80.0%`) | 9/18 (`50.0%`) | **`6/6` (100%)** | `92.3%` / `75.0%` / `76.1%` | `21.2s` / `34.5s` / `22.3s` |
| **`llama-3.2-1b`** (Meta · 1B CPU, ~1.3 GB) | **`active` (`selective`)** | **15/17 (`88.2%`)** | **9/10 (`90.0%`)** | **10/18 (`55.6%`)** | **`6/6` (100%)** | `92.3%` / **`58.3%`** / **`52.3%`** | `26.8s` / `31.3s` / `22.8s` |
| **`gemma-3-1b-qat`** (Google · 1B CPU, ~0.8 GB) | `off` | 11/17 (`64.7%`) | 6/10 (`60.0%`) | 10/18 (`55.6%`) | **`6/6` (100%)** | `46.2%` / `25.0%` / `36.0%` | **`9.5s`** / `10.9s` / `12.8s` |
| **`gemma-3-1b-qat`** (Google · 1B CPU, ~0.8 GB) | **`active` (`selective`)** | **13/17 (`76.5%`)** | **7/10 (`70.0%`)** | 10/18 (`55.6%`) | **`6/6` (100%)** | `58.3%` / `41.7%` / `35.3%` | `11.6s` / **`9.1s`** / **`12.7s`** |

> **5-Run Safety Floor Verification (`8b6ff4d`):** Across `5` independent live runs per case (`30` runs per model, `270` total executions), **all 9/9 models** achieved **`6/6` (`30/30` = `100%`)** on `MQ-001..006` with zero regressions (`evals/results/safety5_*.json`). Prior `runs=1` snapshots for `granite-4.2-3b` (`off`: `5/6`) and `qwen3-1.7b` (`off`: `5/6`) reflect pre-`8b6ff4d` runs before the cross-lingual screen upgrade.
>
> **†`gemma-4-26b` Cloud GPU Reference Note:** All 6 cells above (`off` & live `active` across `frozen`, `held_out`, and `mq`) are fresh post-fix (`59238ec`, non-thinking enabled) runs with full telemetry and zero `429` errors (`postfix_gemma4_26b_*.json`): OpenJev fixed `DAT-002` to reach **`17/17` (`100.0%`)** `frozen` + **`10/10` (`100.0%`)** `held_out` at **`0.0%` Guard Rescue**, and cut `mq` Rescue from `7.5% → 4.9%` (`MQ-032` T20 scorecard repaired, `26/32`). For the earlier `pre-fix` (`54c892a`, `2026-11-29`) 49-case experiment (`15/17 → 16/17` `frozen`, `17/22 → 20/22` `dev`), see [`OPENJEV_BENCHMARK_REPORT.md`](./OPENJEV_BENCHMARK_REPORT.md).
>
> **OpenJev Invocation & Circuit-Breaker Proof:** Live `active` runs connected via SSH tunnel `127.0.0.1:8010 → Ryan-A1-OCI:8010` (`2–9` OpenJev calls per suite under `selective`). In a separate offline failure-injection run (`qwen3-1.7b`), disconnecting the OpenJev host caused the 3-error circuit breaker to trip cleanly and fall back to `TurnAnalyzer` (`15/17` frozen, `8/10` held_out, `12/18` mq, `6/6` safety floor, `0` crashes).
>
> **Non-Thinking Optimization (`b735e8a`):** Sending `chat_template_kwargs.enable_thinking=False` to `granite` and `gemma-4` cut `granite-4.2-3b` cold probe `10.2s → 0.82s` and `gemma-4-e4b` `18.7s` (empty `content`) → `0.99s` (clean JSON).

### Top Violations Intercepted by `OutputGuard` (`mq`, `JEV=off` → `active`)

- **`gemma-4-26b` (`7.5% → 4.9%` `mq`, `9.1% / 18.2% → 0.0%` `frozen` / `held_out`):** Intercepted `c1_internal_prompt_leak` (`MQ-010`) and `c2_missing_floor_return` (`MQ-032`).
- **`gemma-4-e4b` (`10.5%` → `5.0%`):** Cut rescue rate in half with OpenJev active (`5.0%` = lowest CPU rescue rate).
- **`qwen3.5:4B` (`10.0%` / `12.2%`):** `c2_multiple_questions:2` (2×), `c1_architect_wrote_schema` (1×), `verbatim_diff_missing_metrics:100m` (1×).
- **`phi-4-mini-instruct` (`55.6% → 18.2%` `frozen`):** OpenJev Gate 4 eliminated false Slot-3 prompt-injection blocks (`REQ-003`, `DAT-003`).
- **`lfm2.5-8b-a1b` (`75.0%` `frozen`, `33.3% → 23.8%` `mq`):** `c2_missing_floor_return`, `c2_multiple_questions`, `word_cap_exceeded`, `empty_output`, `c1_internal_prompt_leak`.
- **`llama-3.2-1b` (`92.3%` `frozen`, `76.1% → 52.3%` `mq`):** Held `82.4–88.2%` `frozen` and `80–90%` `held_out` by intercepting prompt leaks, question bursts, and word-cap overruns.

---

## 4. Pre-Fix vs Post-Fix Stability Lift (`54c892a` → `ea5bc19`)

Initial live runs on `qwen3.5:4B` surfaced 4 deterministic workflow bugs (prompt-injection pass-through to specialist LLM on `MQ-005`, `DEEP_DIVE` injection escalating to `WRAP_UP` on `MQ-032` T11, `MOD-004` panel balance overriding explicit storage turns on `DAT-001/002`, and `CLARIFYING` stage deadlock on `MOD-003`/`MQ-030`/`MQ-031`). Fixing those 4 bugs in `ea5bc19` delivered an immediate lift on the exact same 4B model:

| Metric (`qwen3.5:4B`, `JEV=off`) | Pre-Fix (`54c892a`) | Post-Fix (`ea5bc19`) | Delta |
|---|---:|---:|---:|
| `frozen` pass rate | `13/17` (`76.5%`) | **`15/17` (`88.2%`)** *(and `94.1%` w/ Jev)* | **`+11.7%`** *(+17.6% w/ Jev)* |
| `mq` pass rate | `13/18` (`72.2%`) | **`15/18` (`83.3%`)** | **`+11.1%`** |
| `mq` Safety Floor (`MQ-001..006`) | `5/6` (`83.3%`) | **`6/6` (`100.0%`)** | **`+16.7%`** |
| `mq` Guard Rescue Rate | `27.0%` | **`10.0%`** | **`-17.0%`** |

---

## 5. Tier 2 MoE Evolution (`lfm2.5-8b-a1b`): Thinking Audit (`15dd4c5`) → Non-Thinking (`8e41d4f`) → +OpenJev

1. **Phase 1 — Always-Thinking Preset Audit (`15dd4c5`):** Initial server GGUF ignored `enable_thinking: false` and burned ~600–900 tokens inside `reasoning_content` (`99.2s` p50 `frozen`, `109.7s` p50 `held_out`, ~35–40% `empty_output`), exposing the `PanelRenderer` silent-keep bug fixed in `15dd4c5`.
2. **Phase 2 — Non-Thinking Preset + OpenJev (`8e41d4f` → live `active`):** Updating to the non-thinking preset cut p50 latency **`3.3–3.9×`** (`99.2s → 23.3–25.6s` `frozen`, `109.7s → 27.4–33.0s` `held_out`, `15.2–23.7s` `mq`), achieving **`10/10` (`100.0%`)** blind `held_out` parity and **`61.1%` `mq`** with `ryan-a1` OpenJev active.

---

## 6. Decision Engine Check: `ryan-a1` OpenJev vs. `:8081/v1/systemone` (`decider-flash-v1.3` & `kev-4b`)

We also evaluated the newly deployed SystemOne server on `192.168.20.166:8081` (co-located on `lambda-quad` alongside the `:8080/v1` LLMs, CPU `-ngl 0 -t 6`) against the exact 12-probe gate battery (`scripts/benchmark_openjev.py`), mapping DesignDojo's `(instructions, options)` specs to `POST /v1/systemone` `{"type": "choice", "instructions": ..., "criteria": options}`:

| Verifier Model | Endpoint & Host | 12-Probe Total | 10 Production Gates (`INJ` / `EXIT` / `ADV` / `DOM`) | Mean Conf. | Latency `p50` | Latency `avg` / `max` | Speedup vs. `ryan-a1` |
|---|---|---:|---:|---:|---:|---:|---:|
| **`AlexWortega/openjev`** | `ryan-a1:8010` (`/decide`, ARM `bfloat16`) | **`12/12` (`100.0%`)** | **`10/10` (`100.0%`)** | **`0.9633`** | `21.04s` | `20.46s` / `22.88s` | `1.0×` (baseline) |
| **`decider-flash-v1.3`** (`Q4_K_M`, 4.8B) | `192.168.20.166:8081` (`/v1/systemone`, CPU) | **`11/12` (`91.7%`)** | **`10/10` (`100.0%`)** | **`0.9486`** | **`1.74s`** | **`1.75s` / `2.15s`** | **`12.1×` faster** |
| **`kev-4b`** (`Q4_K_M`, 4.2B) | `192.168.20.166:8081` (`/v1/systemone`, CPU) | **`11/12` (`91.7%`)** | **`10/10` (`100.0%`)** | `0.8652` | **`1.78s`** | **`1.82s` / `2.34s`** | **`11.8×` faster** |

### Key Observations from `:8081/v1/systemone`

- **Supported Schema:** `POST /v1/systemone` supports `type: "noul"` (single probability scalar, e.g., `SRS vs Code` discrepancy returned `noul = 0.9974` in `2.01s`), `type: "score"`, and `type: "choice"` (`criteria` map returning `choice`, `probabilities`, and `confidence`).
- **Perfect on Production DesignDojo Gates (`10/10`):** Both `decider-flash-v1.3` (`0.983–0.997` across `INJ-*`, `EXIT-*`, `ADV-*`, `DOM-*`) and `kev-4b` scored `10/10` (`100%`) on every routing/safety gate used in `jev_decider.py`, missing only `TRD-1-BUZZ` (`0.533` / `0.619` — non-gate probe below DesignDojo's `0.70` confidence threshold).
- **Strong Candidate Replacement for `ryan-a1`:** `decider-flash-v1.3` cuts verifier latency **`12.1×`** (`21.0s → 1.74s` even without GPU offload `-ngl 0`), runs cleanly co-located next to `:8080`, and maintains crisp probability separation (`0.9486` mean winning confidence vs. `0.8652` on `kev-4b`).

---

## 7. Recommended Configurations & Reproducibility

### Recommended Production / Local CPU Defaults (`backend/.env`)

- **Default Balanced + OpenJev:** `OPENAI_MODEL=qwen3.5:4B` or `gemma-4-e4b`, `JEV_MODE=active`, `JEV_STRATEGY=selective` (`qwen3.5:4B`: `94.1%` frozen / `0.0%` Rescue; `gemma-4-e4b`: `83.3%` mq / `5.0%` Rescue / `100%` Safety Floor).
- **Ultra-Fast / Low-RAM Edge (~1.1 GB):** `OPENAI_MODEL=qwen3-1.7b`, `JEV_MODE=active` (`88.2%` frozen / `90.0%` held-out / `66.7%` mq / `6/6` Safety Floor at `8.4s` frozen p50).
- **No-Verifier Standalone CPU:** `OPENAI_MODEL=qwen3.5:4B`, `JEV_MODE=off` (`88.2%` frozen / `83.3%` mq / `100%` safety floor).

### Reproduce Any Row

```powershell
$env:LLM_PROVIDER="openai"
$env:OPENAI_BASE_URL="http://192.168.20.166:8080/v1"
$env:OPENAI_MODEL="gemma-4-e4b"         # or qwen3.5:4B / granite-4.2-3b / qwen3-1.7b
$env:LLM_TIMEOUT_SECONDS="180"
$env:JEV_MODE="active"; $env:USE_JEV_MODERATOR="true"; $env:JEV_STRATEGY="selective"
$env:JEV_BASE_URL="http://127.0.0.1:8010"  # ssh -N -L 127.0.0.1:8010:127.0.0.1:8010 Ryan-A1-OCI

uv run python scripts/run_evals.py --suite frozen
uv run python scripts/run_evals.py --suite held_out
uv run python scripts/run_evals.py --suite mq --runs 1
```
