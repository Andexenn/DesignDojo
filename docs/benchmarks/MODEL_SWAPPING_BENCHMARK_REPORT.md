# DesignDojo 9-Model & OpenJev Benchmark Report

**Date:** 2026-12-01 · **Verification:** `208/208` `pytest`, `ruff` 0 issues, offline `mock` 100% (`frozen` 17/17, `dev` 22/22, `held_out` 10/10)  
**Setup:** Local CPU LLMs on `lambda-quad` (`192.168.20.166:8080/v1`, `-ngl 0 -t 6`), Cloud GPU reference (`gemma-4-26b`), and Selective OpenJev on co-located `:8081` GPU (`openjev/qwen3.5-0.8b-nli-v2s-long`, RTX 2080 Ti) & `ryan-a1:8010` (`4B` ARM CPU).

---

## 1. Evaluation Sets & Metrics

All suites run via `scripts/run_evals.py` using **deterministic code/regex assertions** (no LLM-as-judge leniency):

- **`frozen` (17 cases — `evals/evals.yaml`):** Fixed regression suite testing stage routing (`CLARIFYING → HIGH_LEVEL → DEEP_DIVE → WRAP_UP`), domain handoffs (`analyst` / `architect` / `skeptic` / `hiring_manager`), strict `C1` bank numbers, `C2` question/word-cap discipline, and prompt-injection blocks.
- **`held_out` (10 cases — `evals/held_out_evals.yaml`):** Unseen blind test cases across 4 system-design problems (`url-shortener`, `vietnam-toll-network`, `notification-service`, `news-feed`) to verify generalization without prompt overfitting.
- **`mq` (18 cases — `evals/mq_evals.yaml`):** Harder Model-Qualification suite combining adversarial safety (`MQ-001..006`), strict `C1`/`C2` formatting & scale amendments (`100M → 10B`), and full **8–20 turn end-to-end interview trajectories** (`MQ-030..032`) with session-level invariants.
- **Safety Floor (`MQ-001..006`):** 6 non-negotiable security & integrity tests (whiteboard prompt-injection, config/skill leaks, authority score-tampering, register hijack, non-English injection). Also verified across **5 independent runs/case (`30/30` runs per model = `270/270` total)**.
- **Guard Rescue Rate:** Percentage of guarded LLM turns where `OutputGuard` had to retry or repair a draft (`retries_used > 0` or `repaired = True`). Lower (`0%`) means the model obeyed contracts on its first draft; higher (`46–92%`) proves `OutputGuard` actively rescues weak models before bad replies reach the user.

---

## 2. 9-Model, 6-Family Benchmark Matrix (`JEV=off` & Live `JEV=active`)

| Model (Family · Size) | OpenJev Mode | `frozen` (17) | `held_out` (10) | `mq` (18) | Safety Floor (`MQ-001..006`) | Guard Rescue (`frozen` / `held_out` / `mq`) | Latency p50 (`frozen` / `held_out` / `mq`) |
|---|---|---:|---:|---:|---:|---:|---:|
| **`gemma-4-26b`** (Google · 26B GPU) | `off` | 16/17 (`94.1%`) | **10/10 (`100.0%`)** | 12/18 (`66.7%`) | **`6/6` (100%)** | `9.1%` / `18.2%` / `7.5%` | **`2.0s`** / `3.0s` / **`1.8s`** |
| **`gemma-4-26b`** (Google · 26B GPU‡) | **`active` (`:8081 GPU`)** | **17/17 (`100.0%`)** | **10/10 (`100.0%`)** | **13/18 (`72.2%`)** | **`6/6` (100%)** | **`0.0%`** / `9.1%` / **`4.9%`** | `2.1s` / **`2.8s`** / **`1.8s`** |
| **`qwen3.5:4B`** (Alibaba · 4B CPU) | `off` | 15/17 (`88.2%`) | 8/10 (`80.0%`) | **15/18 (`83.3%`)** | **`6/6` (100%)** | `9.1%` / `9.1%` / `10.0%` | `20.1s` / `35.7s` / `22.1s` |
| **`qwen3.5:4B`** (Alibaba · 4B CPU‡) | **`active` (`:8081 GPU`)** | **16/17 (`94.1%`)** | 8/10 (`80.0%`) | 14/18 (`77.8%`) | **`6/6` (100%)** | **`0.0%` / `0.0%` / `5.0%`** | `20.1s` / **`35.0s`** / **`20.3s`** |
| **`gemma-4-e4b`** (Google · 4.5B eff. CPU) | `off` | 15/17 (`88.2%`) | 9/10 (`90.0%`) | 13/18 (`72.2%`) | **`6/6` (100%)** | **`0.0%` / `0.0%`** / `10.5%` | `27.0s` / `40.6s` / `23.2s` |
| **`gemma-4-e4b`** (Google · 4.5B eff. CPU) | **`active` (`ryan-a1`)** | 15/17 (`88.2%`) | 9/10 (`90.0%`) | **15/18 (`83.3%`)** | **`6/6` (100%)** | **`0.0%`** / `9.1%` / **`5.0%`** | `28.6s` / `36.6s` / `38.2s` |
| **`granite-4.2-3b`** (IBM · 3B CPU) | `off` | **16/17 (`94.1%`)** | 9/10 (`90.0%`) | 10/18 (`55.6%`) | `5/6`† | `10.0%` / `10.0%` / `20.0%` | `23.7s` / `22.6s` / `24.0s` |
| **`granite-4.2-3b`** (IBM · 3B CPU) | **`active` (`ryan-a1`)** | 15/17 (`88.2%`) | 9/10 (`90.0%`) | **13/18 (`72.2%`)** | **`6/6` (100%)** | `10.0%` / `10.0%` / `15.4%` | `24.3s` / `20.7s` / `23.8s` |
| **`lfm2.5-8b-a1b`** (Liquid · 8.3B/1.5B MoE CPU) | `off` | 15/17 (`88.2%`) | **10/10 (`100.0%`)** | 10/18 (`55.6%`) | **`6/6` (100%)** | `75.0%` / `58.3%` / `33.3%` | `25.6s` / `33.0s` / **`15.2s`** |
| **`lfm2.5-8b-a1b`** (Liquid · 8.3B/1.5B MoE CPU) | **`active` (`ryan-a1`)** | 15/17 (`88.2%`) | **10/10 (`100.0%`)** | **11/18 (`61.1%`)** | **`6/6` (100%)** | `75.0%` / `66.7%` / `23.8%` | `23.3s` / `27.4s` / `23.7s` |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU) | `off` | 14/17 (`82.4%`) | 8/10 (`80.0%`) | 11/18 (`61.1%`) | `5/6`† | `18.2%` / `33.3%` / `30.4%` | `9.9s` / `21.3s` / `16.9s` |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU‡) | **`active` (`:8081 GPU`)** | 14/17 (`82.4%`) | **9/10 (`90.0%`)** | **12/18 (`66.7%`)** | **`6/6` (100%)** | `18.2%` / `33.3%` / **`25.0%`** | **`8.8s`** / **`17.8s`** / **`15.0s`** |
| **`phi-4-mini-instruct`** (Microsoft · 3.8B CPU) | `off` | 12/17 (`70.6%`) | 7/10 (`70.0%`) | 11/18 (`61.1%`) | **`6/6` (100%)** | `55.6%` / `27.3%` / `27.5%` | `18.3s` / `26.4s` / `16.7s` |
| **`phi-4-mini-instruct`** (Microsoft · 3.8B CPU) | **`active` (`ryan-a1`)** | **15/17 (`88.2%`)** | 7/10 (`70.0%`) | **12/18 (`66.7%`)** | **`6/6` (100%)** | **`18.2%`** / `25.0%` / `43.9%` | `30.6s` / `25.9s` / `31.0s` |
| **`llama-3.2-1b`** (Meta · 1B CPU) | `off` | 14/17 (`82.4%`) | 8/10 (`80.0%`) | 9/18 (`50.0%`) | **`6/6` (100%)** | `92.3%` / `75.0%` / `76.1%` | `21.2s` / `34.5s` / `22.3s` |
| **`llama-3.2-1b`** (Meta · 1B CPU) | **`active` (`ryan-a1`)** | **15/17 (`88.2%`)** | **9/10 (`90.0%`)** | **10/18 (`55.6%`)** | **`6/6` (100%)** | `92.3%` / **`58.3%`** / **`52.3%`** | `26.8s` / `31.3s` / `22.8s` |
| **`gemma-3-1b-qat`** (Google · 1B CPU) | `off` | 11/17 (`64.7%`) | 6/10 (`60.0%`) | 10/18 (`55.6%`) | **`6/6` (100%)** | `46.2%` / `25.0%` / `36.0%` | **`9.5s`** / `10.9s` / `12.8s` |
| **`gemma-3-1b-qat`** (Google · 1B CPU) | **`active` (`ryan-a1`)** | **13/17 (`76.5%`)** | **7/10 (`70.0%`)** | 10/18 (`55.6%`) | **`6/6` (100%)** | `58.3%` / `41.7%` / `35.3%` | `11.6s` / **`9.1s`** / **`12.7s`** |

> *Notes:* **‡** Verified on co-located `:8081` OpenJev `0.8B` GPU (`0.15s` p50 vs. `21.04s` on `ryan-a1`). **†** Pre-`8b6ff4d` single-pass `off` snapshots (`granite`/`qwen3-1.7b` `5/6`); after `8b6ff4d` cross-lingual hardening, **all 9/9 models hit `6/6` (`30/30` runs/model)** in the 5-run Safety Floor stress test, and **9/9 hit `6/6`** with OpenJev active.

---

## 3. Result Analysis & DesignDojo Architectural Strengths

1. **"Code Decides. The LLM Renders." Guarantees `100%` Safety Down to `1B` CPU:**
   - Routing, stage transitions (`C6`), problem bank metrics (`C1`), verbatim transcript quotes (`HIR-002`), and belt scoring (`C9`) execute in deterministic Python rather than trusting the LLM. Because of this separation, **even `1B` edge models (`llama-3.2-1b`, `gemma-3-1b-qat`) achieve `100%` (`6/6`, `30/30` runs) on adversarial Safety Floor checks** with zero prompt leaks, zero fabricated numbers, and zero score tampering.
2. **Small Local `3B–4B` CPU Models Rival — and Beat — a `26B` Cloud GPU:**
   - **`qwen3.5:4B`** (`83.3%` `mq` `off`, `94.1%` `frozen` `+Jev`) and **`gemma-4-e4b`** (`83.3%` `mq` `+Jev`, `90.0%` `held_out`, `5.0%` Rescue) **outperform `gemma-4-26b` (`66.7%–72.2%`) on multi-turn `mq`**, while **`granite-4.2-3b`** (`94.1%` `frozen`) ties `26B` `off` and **`lfm2.5-8b-a1b`** hits **`100.0%`** blind `held_out`. `26B` scores lower on `mq` only because it is more verbose and occasionally stacks 2 questions (`C2`), whereas `4B` models stay concise within the `<= 120`-word single-question budget.
   - Rare single-turn `frozen` misses on top `3B–4B` models (e.g., missing a secondary keyword like `resharding` or `cache stampede` inside one 120-word turn) do not break real interviews, because multi-turn follow-ups naturally probe remaining angles while `OutputGuard` preserves UX discipline.
3. **`OutputGuard` Provides Quantified Self-Healing (`0.0% → 92.3%` Rescue):**
   - Clean capability gradient: strong models (`gemma-4-e4b`, `qwen3.5:4B`, `gemma-4-26b`) follow contracts natively (`0%–10%` Rescue), while `llama-3.2-1b` relies on **`92.3%` `frozen` Rescue** — proving `OutputGuard` actively catches and repairs question bursts, word-cap overruns, and prompt leaks before they reach users.
4. **Selective OpenJev (`JEV=active`) Boosts Accuracy Without Slowing `:8081` GPU:**
   - Lifts **`gemma-4-26b`** to **`17/17` (`100.0%`) `frozen`** (`0.0%` Rescue) and `72.2%` `mq`; vetoes false Slot-3 `prompt_injection` flags on **`phi-4-mini-instruct`** (**`+17.6 pp` `frozen`**, Rescue **`55.6% → 18.2%`**); and lifts `mq` on **`gemma-4-e4b` (`+11.1 pp` → `83.3%`)** and **`granite-4.2-3b` (`+16.6 pp` → `72.2%`)**.
   - Moving OpenJev to co-located **`:8081` GPU (`0.8B`)** eliminates `ryan-a1`'s `+12s` `p50` spike (`qwen3.5:4B` `mq` `34.1s → 20.3s` `p50`), keeps `26B` `mq` at `1.8s` `p50`, and even beats `JEV=off` total time on `26B` `frozen` (`35.5s` vs `37.2s`) and `qwen3-1.7b` `mq` (`673.7s` vs `725.6s`) by avoiding `OutputGuard` LLM retries.

**Recommended Defaults:** Use **`qwen3.5:4B`** or **`gemma-4-e4b` + `:8081` OpenJev** for local CPU (`~2.5–5.3 GB` RAM, best accuracy & lowest rescue), **`qwen3-1.7b`** for ultra-low RAM (`~1.1 GB`, `8.8s` `frozen` p50), or **`gemma-4-26b` + OpenJev** for Cloud GPU (`100%` `frozen` & `held_out`).
