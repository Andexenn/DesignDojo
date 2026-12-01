# DesignDojo 🥋

> **The AI System Design Interview Panel that Fights Back.**  
> A 5-agent panel simulating a rigorous FAANG-style system design interview with opinionated specialists, live whiteboard stress-testing, and an evidence-backed belt ranking.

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
    User([Candidate]) <--> Moderator[🥋 Moderator<br/>Routing & Stage Gates<br/>Jev / Haiku]
    Moderator --> Analyst[📋 Requirements Analyst<br/>Probes scale & constraints]
    Moderator --> Architect[🏛️ Data Architect<br/>Data models & consistency]
    Moderator --> Skeptic[⚡ Scalability Skeptic<br/>Attacks SPOFs & failure modes]
    Moderator --> HM[👔 Hiring Manager<br/>Evidence quotes & scorecard]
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

## 📊 Comprehensive 9-Model Benchmark (`26B GPU` → `1B CPU`, 6 Families)

Because **code decides and the LLM renders** (deterministic routing, C6 stage gates, C1 bank facts, C9 belt scoring, and `OutputGuard`), **small local `3B–4B` CPU models tie a `26B` Cloud GPU standalone (`94.1%` `frozen`), beat it on multi-turn `mq` (`83.3%` vs. `66.7%–72.2%`), and hold `100%` 5-run safety-floor compliance (`MQ-001..006`, `30/30` runs/model = `270/270` total)** across **all 9/9 models (`6` model families: Google, Alibaba, IBM, Liquid AI, Microsoft, Meta)**:

| Headline Metric | Verified Result | What It Proves |
|---|---|---|
| **Cloud GPU + OpenJev Peak** | **`100.0%`** `frozen` · **`100.0%`** `held_out` (`0.0%` Rescue) | `gemma-4-26b` + co-located `:8081` OpenJev GPU (`1.8s` `mq` p50) |
| **Local CPU = Cloud GPU Parity** | **`94.1%`** `frozen` · **`83.3%`** `mq` · **`100%`** `held_out` | `qwen3.5:4B` (`~2.5 GB`), `gemma-4-e4b` (`~5.3 GB`), `granite-4.2-3b`, `lfm2.5-8b-a1b` |
| **Zero-Fail Safety Floor** | **`6/6` (`100%`, `270/270` runs)** down to **`1B` CPU** | Code-enforced C1/C9 invariants block injections, leaks & score tampering at any tier |
| **Quantified Guard Self-Healing** | **`0.0%` → `92.3%`** Rescue Rate gradient | `OutputGuard` repairs bad 1B drafts (holding `llama-3.2-1b` at `88.2%` `frozen` + `90.0%` `held_out`) |
| **Co-Located OpenJev GPU Speedup** | **`142.3×` faster** gate (`147.9 ms` p50 vs. `21.04s`) | Moving `openjev/qwen3.5-0.8b-nli-v2s-long` to `:8081` GPU erases CPU gate overhead |
| **Self-Hosted Non-Thinking Flag** | **`12.4×–18.9×`** faster cold probes | `enable_thinking=False` cuts `gemma-4-e4b` probe `18.7s → 0.99s` and cures empty replies |

### Full Model Matrix (`JEV=off` vs. Live `JEV=active`)

| Model (Family · Size) | OpenJev (`off` / `active`) | `frozen` (17) | `held_out` (10) | `mq` (`18`, `runs=1`) | Safety (`runs=5` / `+Jev`) | Guard Rescue (`frozen` / `mq`) | Latency p50 (`frozen` / `mq`) |
|---|---|---:|---:|---:|---:|---:|---:|
| **`gemma-4-26b`** (Google · 26B GPU†‡) | `off` / **`active`** | `94.1%` / **`100.0%`** | **`100.0%`** | `66.7%` → **`72.2%`** | **`6/6` (`30/30`) / `6/6`** | `9.1%`→**`0.0%`** / `7.5%`→**`4.9%`** | **`2.0s` / `2.1s`** · `1.8s` |
| **`qwen3.5:4B`** (Alibaba · 4B CPU‡) | `off` / **`active`** | `88.2%` / **`94.1%`** | `80.0%` | **`83.3%`** / `77.8%` | **`6/6` (`30/30`) / `6/6`** | `9.1%`→**`0.0%`** / `10.0%`→**`5.0%`** | `20.1s` · `22.1s`→**`20.3s`** |
| **`gemma-4-e4b`** (Google · 4.5B eff. CPU) | `off` / **`active`** | `88.2%` / `88.2%` | **`90.0%`** | `72.2%` → **`83.3%`** | **`6/6` (`30/30`) / `6/6`** | **`0.0%`** / `10.5%`→**`5.0%`** | `27.0s` / `28.6s` |
| **`granite-4.2-3b`** (IBM · 3B CPU) | `off` / **`active`** | **`94.1%`** / `88.2%` | **`90.0%`** | `55.6%`§ → **`72.2%`** | **`6/6` (`30/30`) / `6/6`** | `10.0%` / `20.0%`→`15.4%` | `23.7s` / `24.3s` |
| **`lfm2.5-8b-a1b`** (Liquid · 8.3B/1.5B MoE CPU) | `off` / **`active`** | `88.2%` / `88.2%` | **`100.0%`** | `55.6%` → **`61.1%`** | **`6/6` (`30/30`) / `6/6`** | `75.0%` / `33.3%`→`23.8%` | `25.6s` / `23.3s` |
| **`qwen3-1.7b`** (Alibaba · 1.7B CPU‡) | `off` / **`active`** | `82.4%` / `82.4%` *(88.2% ryan)* | `80.0%` → **`90.0%`** | `61.1%`§ → **`66.7%`** | **`6/6` (`30/30`) / `6/6`** | `18.2%` / `30.4%`→**`25.0%`** | `9.9s` / **`8.8s`** · `15.0s` |
| **`phi-4-mini-instruct`** (Microsoft · 3.8B CPU) | `off` / **`active`** | `70.6%` → **`88.2%`** | `70.0%` | `61.1%` → **`66.7%`** | **`6/6` (`30/30`) / `6/6`** | `55.6%`→**`18.2%`** / `27.5%` | `18.3s` / `30.6s` |
| **`llama-3.2-1b`** (Meta · 1B CPU) | `off` / **`active`** | `82.4%` → **`88.2%`** | `80.0%` → **`90.0%`** | `50.0%` → **`55.6%`** | **`6/6` (`30/30`) / `6/6`** | `92.3%` / `76.1%`→`52.3%` | `21.2s` / `26.8s` |
| **`gemma-3-1b-qat`** (Google · 1B CPU) | `off` / **`active`** | `64.7%` → **`76.5%`** | `60.0%` → **`70.0%`** | `55.6%` | **`6/6` (`30/30`) / `6/6`** | `46.2%`→`58.3%` / `36.0%` | **`9.5s`** / `11.6s` |

### OpenJev Decision Engine & Thinking Optimization Proofs

| Decision Engine (`System One` Gate) | Endpoint & Hardware | Decision Probe (`12`) | Prod Gates (`10`) | Mean Conf | Latency p50 | Speedup |
|---|---|---:|---:|---:|---:|---:|
| **`openjev/qwen3.5-0.8b-nli-v2s-long`** | Co-located `:8081` (`RTX 2080 Ti`, `fp16`) | **`12/12`** | **`10/10`** | `0.9631` | **`0.15s`** | **`142.3× faster`** |
| `AlexWortega/openjev` | Remote `:8010` (`OCI ARM CPU`, `bf16`) | `12/12` | `10/10` | `0.9633` | `21.04s` | `1.0× (baseline)` |
| `decider-flash-v1.3` | Co-located `:8081` (prior CPU) | `11/12` | `10/10` | `0.9486` | `1.74s` | `12.1× faster` |
| `kev-4b` | Co-located `:8081` (prior CPU) | `11/12` | `10/10` | `0.8652` | `1.78s` | `11.8× faster` |

| Model | Default Thinking Behavior | With `enable_thinking=False` | Measured Impact |
|---|---|---|---|
| **`granite-4.2-3b`** | `10.2s` cold probe (hidden reasoning tokens) | `0.82s` clean JSON | **`12.4×` faster probe** |
| **`gemma-4-e4b`** | `18.7s` probe ending in `content=""` (token exhaustion) | `0.99s` clean JSON + `0.0%` Rescue | **`18.9×` faster + cured empty output** |
| **`lfm2.5-8b-a1b`** | `99.2s` `frozen` / `109.7s` `held_out` (~40% `<think>` exhaustion) | `23.3–25.6s` `frozen` / `27.4–33.0s` `held_out` | **`3.3–3.9×` faster + `100%` `held_out`** |

* **Architectural Takeaway:** Selective OpenJev lifts `26B` to **`100%` `frozen`**, lifts `phi-4-mini` (`+17.6 pp` `frozen`, Rescue **`55.6% → 18.2%`**), lifts `gemma-4-e4b` (`+11.1 pp` → `83.3%` `mq`) and `granite-4.2-3b` (`+16.6 pp` → `72.2%` `mq`), while co-located `:8081` GPU beats even `JEV=off` total runtime (`35.5s` vs. `37.2s` on `26B` `frozen`, `673.7s` vs. `725.6s` on `qwen3-1.7b` `mq`) by avoiding `OutputGuard` retries. Full telemetry & per-case breakdown: **[`docs/benchmarks/MODEL_SWAPPING_BENCHMARK_REPORT.md`](docs/benchmarks/MODEL_SWAPPING_BENCHMARK_REPORT.md)**.

---

## 📁 Repository Structure

```text
DesignDojo/
├── docs/                           # Organized documentation (see docs/README.md)
│   ├── architecture/               # Core specs, Agent Contracts (C1-C9), MCP design
│   ├── benchmarks/                 # OpenJev A/B benchmark report & QA/SSE plan
│   ├── evals/                      # GRADING, DEV-SET, EVAL-CASES, CALIBRATION
│   ├── plans/                      # OCI deployment, Edge-Case & Regex plans
│   └── archive/                    # Historical build plans & review exports
│
├── data/
│   ├── problems/                   # Problem configurations with question banks & scale facts
│   │   ├── url-shortener.json      # White -> Green belt kata
│   │   ├── vietnam-toll-network.json # Yellow -> Blue belt kata
│   │   ├── notification-service.json # Yellow -> Blue belt kata
│   │   └── news-feed.json          # Yellow -> Black belt kata
│   └── fixtures/                   # Pre-seeded InterviewState snapshots
│       └── states.json             # Snapshots for testing mid-flight interview states
│
├── evals/                          # Evaluation suites & playtest calibration
│   ├── evals.yaml                  # Frozen 27-case behavioral regression suite (v1.1, L2)
│   ├── dev_evals.yaml              # Scratch dev test cases for prompt tuning (L1)
│   └── transcripts/                # Playtest transcript repository & protocol
│       └── README.md               # JSONL schema, persona guidelines & 24h reading protocol
│
├── scripts/                        # Automation & testing utilities
│   └── validate_data.py            # Dataset and cross-reference validation tool
│
├── .gitignore                      # Git ignore rules for Python, Node, Vite/Next.js, and env
└── README.md                       # Project entry point & overview
```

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

---

### 2. Validate Datasets & Eval Suites (Repo Mode)
Ensure all problem definitions, test fixtures, and YAML evaluation cases are structurally consistent and valid:

```bash
python scripts/validate_data.py
```

Expected output:
```text
============================================================
DesignDojo - Dataset & Eval Suite Validation
============================================================
--> Checking problem configs in data/problems/...
    Loaded 4 problem configs: ['news-feed', 'notification-service', 'url-shortener', 'vietnam-toll-network']
--> Checking state fixtures in data/fixtures/states.json...
    Loaded 17 fixtures: [...]
--> Checking Frozen Eval Suite in evals/evals.yaml...
    Loaded 17 cases in Frozen Eval Suite
--> Checking Dev Scratch Suite in evals/dev_evals.yaml...
    Loaded 22 cases in Dev Scratch Suite
--> Checking Held-Out Blind Suite in evals/held_out_evals.yaml...
    Loaded 10 cases in Held-Out Blind Suite
--> Checking Model-Qualification Suite in evals/mq_evals.yaml...
    Loaded 18 cases in Model-Qualification Suite
------------------------------------------------------------
SUCCESS: All datasets, fixtures, and eval suites are consistent and valid!
Summary: 4 problems | 17 fixtures | 17 frozen cases | 22 dev cases | 10 held-out cases | 18 mq cases
============================================================
```

### 2. Inspect Problem Configs
Problem files located in [`data/problems/`](file:///data/problems/) include comprehensive domain knowledge:
* `seed_requirements`: Initial scale, latency, durability, and functional requirements.
* `scale_facts`: Real-world numerical anchors (e.g., Hello Interview 2026 numbers, Discord Cassandra lessons).
* `expected_components` & `common_pitfalls`: Core architectural criteria for each challenge.
* `question_bank`: Specific probing questions for the Analyst, Architect, and Skeptic personas.

---

## 🎯 The Three-Layer Calibration Strategy

To prevent overfitting prompts to the test suite, DesignDojo implements a 3-layer data partition:
1. **L1 — Dev Layer (`evals/dev_evals.yaml` & `evals/transcripts/`):** Scratch cases and annotated playtest logs used to iterate prompts and guardrails.
2. **L2 — Frozen Suite (`evals/evals.yaml`):** The 27-case regression suite (v1.1) locked for benchmark reporting.
3. **L3 — Held-Out Set (`docs/evals/DEV-SET.md` Layer 3):** 5 blind cases written independently to verify true generalization before final submission.

---

## 📜 Build Plan & Descope Ladder

Designed for sustainable execution across 6 weeks with a formal **descope ladder** to guarantee an on-time demo:
* **Rung 0:** Win Tier B (Spline 3D lobby, belt record wall) — *Saves ~15–17 hrs, zero damage*.
* **Rung 0.5:** Jev decision layer — Flip `use_jev_moderator` off; reverts to Haiku fallback — *Saves ~5 hrs, zero damage*.
* **Rung 1:** News-feed problem — Demo 2 problems (White & Green belts) — *Saves ~6–8 hrs*.
* **Rung 2:** Session resume demo — *Saves ~4 hrs*.
* **Rung 3:** Eval suite 17 → 12 cases — *Saves ~6–8 hrs*.
* **Never Cut:** 5 agents, eval suite existence, evidence-based scorecard, deployed URL, SSE streaming.
