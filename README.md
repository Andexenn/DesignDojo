# DesignDojo 🥋

> **The AI System Design Interview Panel that Fights Back.**  
> A 5-agent panel simulating a rigorous system design interview with opinionated specialists, live whiteboard stress-testing, and an evidence-backed belt ranking.

---

## 🌟 Overview

Most AI interview tools act as compliant chatbots that shower users with generic praise. **DesignDojo** breaks that mold:
* **Packaged CLI & SDK (`pip` / `uv`):** Shipped as an installable Python package. Zero clone friction: launch terminal sparring katas or local web servers instantly via `uv tool run designdojo` or `pip install designdojo`.
* **Multi-Provider & Self-Hosted Engine:** Candidates choose their LLM provider independently — **Anthropic**, **OpenAI** (including **llama.cpp / vLLM / LAN / VPN** OpenAI-compatible servers with live `/models` discovery and one-click model ID switching), **Google Gemini**, **Groq**, **OpenRouter**, or **Ollama** (100% private local execution).
* **Opinionated Multi-Agent Panel:** Five personas (Moderator, Requirements Analyst, Data Architect, Scalability Skeptic, and Hiring Manager) collaborate and disagree in a shared interview state.
* **Stage-Gated State Machine:** Enforces interview milestones (`CLARIFYING` → `HIGH_LEVEL` → `DEEP_DIVE` → `WRAP_UP`). Candidates cannot bypass requirements into databases without meeting explicit exit criteria.
* **System One Decision Engine:** Integrates **OpenJev** (sub-200ms GPU NLI decision verifier at `:8081` or remote ARM CPU) to validate high-stakes routing, stage gates, and guardrail decisions while falling back seamlessly when disabled.
* **Living Interactive Whiteboard (Draw ↔ Text):** Two-way React Flow canvas lets candidates draw architecture nodes/edges visually or edit text arrows (`Client -> LB -> API -> Redis -> DB`) in real time while specialists inspect the topology and flash failure modes.
* **Voice Dictation & Live Telemetry:** Browser-native Web Speech API dictation, `@mentions`, live per-message decode throughput (`tok/s` & latency), and session context window tracking.
* **Countable Eval Discipline & Code Fence:** 4 deterministic evaluation suites (`17` frozen, `22` dev, `10` regression held-out, `18` model-qualification cases — **100% Python checkers, zero LLM-as-a-judge**) backed by a comprehensive `pytest` test suite and a post-LLM `OutputGuard` fence with tracked **Guard Rescue Rate** across model tiers `1B` to `26B`.

---

## 🏗️ The Agent Panel

```mermaid
graph TD
    User([Candidate]) <--> Moderator[🥋 Moderator]
    Moderator --> Analyst[📋 Requirements Analyst]
    Moderator --> Architect[🏛️ Data Architect]
    Moderator --> Skeptic[⚡ Scalability Skeptic]
    Moderator --> HM[👔 Hiring Manager]
```

| Agent | Role | Style & Personality |
|---|---|---|
| **Moderator** | Floor controller & gatekeeper | Firm, neutral referee. Enforces the one-agent-per-turn rule, handles `@mentions`, and triggers stage promotions. |
| **Requirements Analyst** | Clarifying stage lead | Socratic, numeric, stubborn. Rejects hand-wavy assumptions and insists on concrete numbers (QPS, storage, latency). |
| **Data Architect** | High-level & deep dive | Pragmatic, opinionated. Challenges candidates on storage engines, partition keys, caching, and trade-offs. |
| **Scalability Skeptic** | Stress-tester & adversary | Sharp, direct. Simulates catastrophic failures (e.g., kills US-East, injects 100x traffic burst, forces split-brain). |
| **Hiring Manager** | Rubric evaluator | Objective, calibrating. Collects verbatim quotes across turns and issues a scorecard with a belt rank. |

---

## 🥋 Belt Progression System

The panel awards five belt rankings based on composite scores across four weighted rubric dimensions: **Requirements Gathering (20%)**, **Data Modeling (25%)**, **Scalability Reasoning (30%)**, and **Trade-Off Articulation (25%)**. Belts attach to **parameterized sessions** bounded by each brief's structural `[floor → ceiling]` range — never to static brief names alone:

| Belt | Score Range | Seniority Benchmark | Brief Structural Ranges |
|---|---|---|---|
| **White Belt** ⚪ (白帯) | $< 60\%$ | Intern / Foundation | Baseline Diagnostic / [URL Shortener](file:///data/problems/url-shortener.json) floor (`white → green`) |
| **Yellow Belt** 🟡 (黄帯) | $60\% - 74\%$ | Junior Engineer (L3) | Overlap tier across all 3 briefs |
| **Green Belt** 🟢 (緑帯) | $75\% - 84\%$ | Mid-Level Engineer (L4) | [URL Shortener](file:///data/problems/url-shortener.json) ceiling (`white → green`) & [Notification Service](file:///data/problems/notification-service.json) (`yellow → blue`) |
| **Blue Belt** 🔵 (青帯) | $85\% - 94\%$ | Senior / Staff (L5) | [Notification Service](file:///data/problems/notification-service.json) ceiling & [News Feed](file:///data/problems/news-feed.json) (`yellow → black`) |
| **Black Belt** ⚫ (黒帯) | $\ge 95\%$ | Principal / Master (L6+) | [News Feed](file:///data/problems/news-feed.json) ceiling (`yellow → black` — canonical fan-out subverted) |

---

## 📊 Benchmark: Small 1B–4B Models Rival a 26B Model

Because DesignDojo keeps **routing, stage gates, facts, and grading in deterministic Python** (the LLM only writes natural dialogue), even tiny **3B–4B models** match a **26B model** on core interviews (**`94.1%`**), beat it on multi-turn stress tests (**`83.3%`** vs. `72.2%`), and hold **`100%` safety** down to **1B**.

### 9-Model Results (`26B` → `1B`)

*Format shows standalone score **`→ +OpenJev`** when OpenJev improves the score. **Guard Auto-Fix** shows how often `OutputGuard` had to repair a draft (`lower = cleaner native model`).*

| Model | Params | Core (`17`) | Unseen (`10`) | Multi-Turn (`18`) | Safety (`6`) | Guard Auto-Fix |
|---|---|---:|---:|---:|---:|---:|
| **gemma-4-26b** (Google) | 26B | 94.1% → **100%** | **100%** | 66.7% → **72.2%** | **100%** | 0.0% – 4.9% |
| **qwen3.5:4B** (Alibaba) | 4B | 88.2% → **94.1%** | 80.0% | **83.3%** | **100%** | 0.0% – 5.0% |
| **gemma-4-e4b** (Google) | 4.5B eff. | 88.2% | **90.0%** | 72.2% → **83.3%** | **100%** | 0.0% – 5.0% |
| **granite-4.2-3b** (IBM) | 3B | **94.1%** | **90.0%** | 55.6% → **72.2%** | **100%** | 10.0% – 15.4% |
| **lfm2.5-8b-a1b** (Liquid) | 8.3B (1.5B active) | 88.2% | **100%** | 55.6% → **61.1%** | **100%** | 23.8% – 75.0% |
| **qwen3-1.7b** (Alibaba) | 1.7B | 82.4% | 80.0% → **90.0%** | 61.1% → **66.7%** | **100%** | 18.2% – 25.0% |
| **phi-4-mini-instruct** (Microsoft) | 3.8B | 70.6% → **88.2%** | 70.0% | 61.1% → **66.7%** | **100%** | 18.2% – 43.9% |
| **llama-3.2-1b** (Meta) | 1B | 82.4% → **88.2%** | 80.0% → **90.0%** | 50.0% → **55.6%** | **100%** | 52.3% – 92.3% |
| **gemma-3-1b-qat** (Google) | 1B | 64.7% → **76.5%** | 60.0% → **70.0%** | 55.6% | **100%** | 35.3% – 58.3% |

<details>
<summary><strong>Deep-Dive Telemetry: OpenJev GPU Speedup (142×) &amp; Non-Thinking Proofs</strong> (click to expand)</summary>

<br/>

**OpenJev Decision Engine (`System One` Gate)**

| Decision Model | Hardware | Probes (`12`) | Prod Gates (`10`) | Median Latency | Speedup |
|---|---|---:|---:|---:|---:|
| **`openjev/qwen3.5-0.8b-nli-v2s-long`** | RTX 2080 Ti GPU (`:8081`, `fp16`) | **12/12** | **10/10** | **0.15s** | **142.3× faster** |
| `AlexWortega/openjev` | OCI ARM CPU (`:8010`, `bf16`) | 12/12 | 10/10 | 21.04s | 1.0× baseline |
| `decider-flash-v1.3` | Local CPU (`:8081`, prior) | 11/12 | 10/10 | 1.74s | 12.1× faster |
| `kev-4b` | Local CPU (`:8081`, prior) | 11/12 | 10/10 | 1.78s | 11.8× faster |

**Self-Hosted Non-Thinking Flag (`enable_thinking=False`)**

| Model | Without Flag | With Flag | Measured Gain |
|---|---|---|---|
| **granite-4.2-3b** | `10.2s` cold probe | `0.82s` clean JSON | **12.4× faster** |
| **gemma-4-e4b** | `18.7s` (empty reply) | `0.99s` (`0%` Rescue) | **18.9× faster + cured empty output** |
| **lfm2.5-8b-a1b** | `99.2s` core / `109.7s` unseen | `23.3s` core / `27.4s` unseen | **3.3–3.9× faster + 100% unseen** |

Full per-case methodology &amp; `JEV=off` / `+Jev` snapshots: **[`docs/benchmarks/MODEL_SWAPPING_BENCHMARK_REPORT.md`](docs/benchmarks/MODEL_SWAPPING_BENCHMARK_REPORT.md)**.

</details>

---

## 🚀 Quickstart

### 1. Install & Launch (Web Browser Experience)
DesignDojo is packaged as a standalone Python distribution. When installed via `pip` or `uv`, running `designdojo` launches the local server and **automatically opens your web browser** into the interactive Tatami sparring arena:

```bash
# Run directly without cloning or Node.js:
uv tool run designdojo

# Or install globally:
pip install designdojo
# Then simply run:
designdojo
```

🌐 **Your browser opens automatically at `http://localhost:8000`** — featuring:
* **Interactive Multi-Agent Arena:** Real-time chat with the Requirements Analyst, Moderator, Data Architect, Scalability Skeptic, and Hiring Manager.
* **Kata Switcher:** Jump between White/Yellow, Green, and Blue Belt katas with one click.
* **Live Whiteboard Scratchpad:** Draft ASCII architecture diagrams, API contracts, and schema designs that agents inspect during answers.
* **BYOK Settings & Live Model Switcher:** Open the Settings drawer to configure credentials, sync available models directly from `llama.cpp`, Ollama, OpenRouter, OpenAI, Gemini, or Anthropic (`/models`), or save custom model IDs for one-click switching.
* **Local Observability & Debug Waterfall:** Inspect per-turn execution latency, exact prompts, token counts, and routing decisions in the built-in Trace Inspector.

---

### 2. Choose Provider & Configure Key (BYOK)
Users can configure their AI provider directly via the web UI Settings modal, or through the CLI:
```bash
designdojo config
# Select provider:
# [1] OpenRouter (Default — Unified multi-model wallet)
# [2] Anthropic (Claude 3.5 Sonnet / Haiku)
# [3] OpenAI (GPT-4o / GPT-4o-mini)
# [4] Google Gemini (1.5 Pro / Flash)
# [5] Groq (LPU Ultra-fast Llama 3.3)
# [6] Ollama (100% Free & Local — e.g. Qwen 2.5 7B, Llama 3.1 8B)
```

---

### 3. Local Observability & Debugging
Traces are automatically stored locally in SQLite (`data/observability/traces.db` or `~/.designdojo/traces.db`) with zero external cloud dependencies.

* **In-Browser Inspector:** Click the **Trace** badge in the top bar to open the execution waterfall, inspect hierarchical spans, review the exact system & user prompts sent to the LLM, and see token usage breakdowns.
* **CLI Debug Inspection:**
  ```bash
  # View recent traces with ASCII waterfall:
  designdojo traces

  # View aggregated metrics (latency, token consumption, error rate):
  designdojo traces --stats

  # Filter by interview session:
  designdojo traces <session_id> --limit 5
  ```

---

### 4. Available CLI Commands
* `designdojo` (or `designdojo web [--port 8000] [--no-browser]`) — Starts the single-port server and automatically opens the interactive web app in your browser (default).
* `designdojo interview [problem_id]` — Starts an interactive terminal interview kata with the AI panel.
* `designdojo traces [--stats] [--limit N] [--clear]` — Inspects local execution traces and span waterfalls for debugging.
* `designdojo config` — Interactively configures LLM provider credentials and model choices.
* `designdojo problems` — Lists canonical benchmark problem katas and their belt levels.
* `designdojo serve [--host 0.0.0.0] [--port 8000]` — Runs the FastAPI backend in headless service mode (e.g., Docker / Kubernetes).
