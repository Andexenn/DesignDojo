# DesignDojo 🥋

> **The AI System Design Interview Panel that Fights Back.**  
> A 5-agent panel simulating a rigorous FAANG-style system design interview with opinionated specialists, live whiteboard stress-testing, and an evidence-backed belt ranking.

---

## 🌟 Overview

Most AI interview tools act as compliant chatbots that shower users with generic praise. **DesignDojo** breaks that mold:
* **Packaged CLI & SDK (`pip` / `uv`):** Shipped as an installable Python package. Zero clone friction: launch terminal sparring katas or local web servers instantly via `uv tool run designdojo` or `pip install designdojo`.
* **Multi-Provider BYOK Engine:** Candidates choose their LLM provider independently — **Anthropic** (Claude 3.5 Sonnet/Haiku), **OpenAI** (GPT-4o/mini), **Google Gemini** (1.5 Pro/Flash), **Groq** (LPU Llama 3.3), **OpenRouter**, or **Ollama** (100% private, free local execution on 10GB machines with Qwen 2.5 7B).
* **Opinionated Multi-Agent Panel:** Five personas (Moderator, Requirements Analyst, Data Architect, Scalability Skeptic, and Hiring Manager) collaborate and disagree in a shared interview state.
* **Stage-Gated State Machine:** Enforces interview milestones (`CLARIFYING` → `HIGH_LEVEL` → `DEEP_DIVE` → `WRAP_UP`). Candidates cannot bypass requirements into databases without meeting explicit exit criteria.
* **System One Decision Engine:** Integrates **Jev** (TypeSafe AI's sub-500ms, non-autoregressive decision model) to handle per-turn routing, gate exits, and guardrail enforcement, with Claude Haiku as a warmed fallback.
* **Living Interactive Whiteboard (Draw ↔ Text):** Two-way React Flow canvas lets candidates draw architecture nodes/edges visually or edit text arrows (`Client -> LB -> API -> Redis -> DB`) in real time while specialists inspect the topology and flash failure modes.
* **Voice Dictation & Text Input:** Browser-native Web Speech API allows hands-free speech-to-text dictation directly into the chat input, seamlessly integrated alongside `@mentions` and keyboard input.
* **Countable Eval Discipline & Code Fence:** 4 deterministic evaluation suites (`17` frozen, `22` dev, `10` regression held-out, `18` model-qualification cases — **100% Python checkers, zero LLM-as-a-judge**) backed by **207 `pytest` tests** and a post-LLM `OutputGuard` fence with tracked **Guard Rescue Rate** across local CPU model tiers.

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

Because **code decides and the LLM renders** (deterministic routing, C6 stage gates, C1 bank facts, C9 belt scoring, and `OutputGuard`), **local 4B CPU models tie a 26B cloud GPU model standalone (`94.1%` `frozen`), beat it on multi-turn `mq` (`83.3%` vs. `66.7%`–`72.2%`), and hit `100%` 5-run safety-floor compliance (`MQ-001..006`, `30/30` runs/model)** across **all 9/9 models** (`8b6ff4d`) plus complete `JEV=off` & live `JEV=active` (`ryan-a1` + co-located `:8081` GPU) sweeps:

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

* **Complete OpenJev A/B & `Guard Rescue Rate` Proof:** `OutputGuard` scales cleanly from **`0.0–7.5%` (`26B`) / `5–10%` (`4B`) → `46–92%` (`1B`)**, while live OpenJev lifts `26B` to **`100%` `frozen` + `72.2%` `mq`**, lifts `phi-4-mini` (`+17.6 pp` `frozen`, `-37.4 pp` Rescue), `granite-4.2-3b` (`+16.6 pp` `mq`), `gemma-4-e4b` (`+11.1 pp` `mq` to **83.3%**), and holds **`9/9` (`100%`)** Safety Floor.
* **Co-Located `:8081` OpenJev `0.8B` GPU vs. `ryan-a1` (`142.3×` Faster Gate):** Moving OpenJev (`openjev/qwen3.5-0.8b-nli-v2s-long`) onto `lambda-quad` GPU (`:8081/v1/systemone`) kept **`12/12` (`100%`)** probe accuracy at **`147.9 ms` (`0.15s`) p50** vs. `21.04s` on `ryan-a1` — cutting `26B` `mq` total suite time from `241.7s → 107.0s` (parity with `off` `104.4s`) and erasing `qwen3.5:4B` `mq`'s `+12s` `p50` tax (`34.1s → 20.3s`). Full report: **[`docs/benchmarks/MODEL_SWAPPING_BENCHMARK_REPORT.md`](docs/benchmarks/MODEL_SWAPPING_BENCHMARK_REPORT.md)**.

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
│   │   ├── url-shortener.json      # White belt problem definition
│   │   ├── notification-service.json # Green belt problem definition
│   │   └── news-feed.json          # Blue belt problem definition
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
* **BYOK Settings in Browser:** Configure your API key & LLM provider directly in the web UI.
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
