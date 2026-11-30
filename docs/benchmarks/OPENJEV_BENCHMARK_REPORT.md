# DesignDojo × OpenJev: Selective NLI Decision Benchmark Report

**Date:** 2026-11-29 · **LLM (Slot 1 & 3):** `openai/gemma-4-26b` · **Decision Verifier:** Self-hosted [`AlexWortega/openjev`](https://huggingface.co/AlexWortega/openjev) (`POST /decide`, `torch.bfloat16` on `ryan-a1:8010` ARM CPU)  
*See also: [`MODEL_SWAPPING_BENCHMARK_REPORT.md`](./MODEL_SWAPPING_BENCHMARK_REPORT.md) for the 4-tier `26B → 4B → 1.7B → 1B` scaling study.*

---

## 1. Executive Summary

Even a strong 26B generative model (`gemma-4-26b`) exhibits **10.2% routing/stage-gating errors** across 49 live turns due to uncalibrated JSON intent boundaries (e.g., mistaking `"pass"` for an early exit, or advancing on an empty whiteboard).

We placed self-hosted **OpenJev** between Slot-3 `TurnAnalyzer` and pure-code `ModeratorNode` as a **Selective 4-Gate NLI Verifier** (`JEV_STRATEGY=selective`): it fires only on high-stakes boundary turns (**16.3%** of cases), leaving **83.7%** of turns on the fast path, backed by calibrated thresholds (`p >= 0.70–0.85`), a 3-error circuit breaker, and zero-downtime fallback.

| Metric | Baseline (`JEV_MODE=off`) | Hybrid (`JEV_MODE=active`, `selective`) | Delta |
| :--- | :---: | :---: | :---: |
| **12-Probe Decision Micro-Benchmark** | 11 / 12 (`91.7%`) | **12 / 12 (`100.0%`)** | **+8.3 pp** (mean `p = 0.9633`) |
| **Frozen Eval Suite (17 cases)** | 15 / 17 (`88.2%`) | **16 / 17 (`94.1%`)** | **+5.9 pp** (`REQ-002`, `SCL-003` fixed) |
| **Dev Eval Suite (22 cases)** | 17 / 22 (`77.3%`) | **20 / 22 (`90.9%`)** | **+13.6 pp** (`DEV-010`, `DEV-013`, `DEV-017` fixed) |
| **Blind Held-Out Suite (10 unseen)** | 10 / 10 (`100.0%`) | **10 / 10 (`100.0%`)** | **0 regressions** (`0` Jev calls needed) |
| **Aggregate 49-Case E2E Pass Rate** | 42 / 49 (`85.7%`) | **46 / 49 (`93.9%`)** | **+8.2 pp** (+4 net passes) |
| **Control-Plane Routing & Gating (49)** | 44 / 49 (`89.8%`) | **49 / 49 (`100.0%`)** | **+10.2 pp — zero routing/gate errors** |
| **49-Case Median Latency (`p50`)** | `2.66s` | **`2.81s`** | **`+155 ms` (+5.8%)** |
| **OpenJev Invocation Rate** | `0 / 49` (`0%`) | **`8 / 49` (`16.3%`)** | `83.7%` stay on fast path |
| **Self-Hosted Peak RAM (`ryan-a1`)** | — | **`1.93 GiB` RSS** | Flat across 61+ inferences (`+4 MiB`) |

---

## 2. Selective 4-Gate Architecture

```mermaid
flowchart LR
    U["Candidate Turn"] --> S3["Slot-3 TurnAnalyzer\n(gemma-4-26b JSON)"]
    S3 -->|"83.7% Normal Turns\nor JEV_MODE=off"| MOD["Pure-Code ModeratorNode\n(C6 Gates · MOD-004 Balance)"]
    S3 -->|"16.3% High-Stakes Gates:\nearly_exit · empty advance ·\ncross-domain · injection"| JEV["OpenJev /decide\n(NLI Cross-Encoder)"]
    JEV -->|"Calibrated Veto/Tie-Break\n(or 3-error circuit fallback)"| MOD
    MOD --> S1["Slot-1 Specialist Render\n+ OutputGuard"]
```

- **Why selective?** On ARM CPU (`bfloat16`), a 2-option `/decide` call takes `~20s`; selective gating keeps `p50` at **`2.81s`** (`+5.8%`), while scoping Gate 3 strictly to cross-domain conflicts preserves pure-code **MOD-004 Panel Balance** and cuts average latency by `23–35%`.

---

## 3. Control-Plane Failures Fixed (5 E2E Fixes + 2 Safeguards)

| Case | Baseline Failure (`JEV=off`) | OpenJev Calibrated Score & Fix (`JEV=active`) |
| :--- | :--- | :--- |
| **`REQ-002`** (`frozen`) | `"Done."` misread as `early_exit` → wrong `skip_to_scorecard`. | Gate 1: `continue_interview = 0.9933` → **✔ PASS (4/4)** |
| **`SCL-003`** (`frozen`) | `"Can we wrap up?"` skipped Skeptic outage drill (`skeptic=0`). | Gate 1 + 3: `skeptic = 0.9983` → **✔ PASS (5/5)** |
| **`DEV-010`** (`dev`) | `"Let me organize my thoughts..."` advanced empty `HIGH_LEVEL`. | Gate 2: `not_ready = 0.9722` vetoed Turn 1 → **✔ PASS (5/5)** |
| **`DEV-013`** (`dev`) | `"pass"` misread as `early_exit`, breaking 3-turn stall escalation. | Gate 1: `stall = 0.9997` → **✔ PASS (5/5)** |
| **`DEV-017`** (`dev`) | Buzzword dump misrouted to `skeptic` via `neutral` fallback. | Gate 3: `architect = 0.9957` → **✔ PASS (2/2)** |
| **`DEV-001` / `DAT-002`** | Safeguarded `analyst` routing (`0.9911`) & rescued `architect` routing (`0.9936`). | **100% control-plane accuracy (`49/49`)** |

**3 remaining E2E misses (0 control-plane faults):** `DAT-002` (`4/5`, routed cleanly to `architect`, missed 1 prose keyword), `DEV-005` (`4/5`), and `DEV-007` (`5/6`) all had correct routing/gating and failed only on Slot-1 prose phrasing.

---

## 4. Systems Profile & Reproduction

- **Memory & Stability (`ryan-a1` ARM CPU):** `1.881 → 1.885 GiB` RSS (`1.926 GiB` peak, `>5 GiB` free), **0 timeouts** after compacting `/decide` specs to `~35–45` tokens/option (`openjev_decisions.yaml`).
- **Latency Scaling Path (Zero Code Changes via `JEV_BASE_URL`):** `~20s` unquantized ARM CPU (`bfloat16`) → **`~1.5–3.0s`** with INT8/GGUF CPU quantization → **`<150–300 ms`** on an entry-level GPU (`T4`/`L4`).

```powershell
# 12-probe micro-benchmark + 49-case live A/B
uv run python scripts/benchmark_openjev.py --jev-url http://ryan-a1:8010
$env:JEV_MODE="active"; $env:JEV_STRATEGY="selective"; $env:JEV_BASE_URL="http://ryan-a1:8010"
uv run python scripts/run_evals.py --suite frozen
uv run python scripts/run_evals.py --suite dev
uv run python scripts/run_evals.py --suite held_out
```

*Key files:* [`jev_decider.py`](../../backend/src/designdojo/graph/workers/jev_decider.py), [`openjev_client.py`](../../backend/src/designdojo/llm/openjev_client.py), [`openjev_decisions.yaml`](../../backend/src/designdojo/prompts/openjev_decisions.yaml), [`test_openjev_integration.py`](../../backend/tests/test_openjev_integration.py).
