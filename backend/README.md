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
* **Living Architecture Graph & Attack Flash:** Auto-generates a dynamic component diagram that visibly flashes when the Skeptic attacks failure modes.
* **Voice Dictation & Text Input:** Browser-native Web Speech API allows hands-free speech-to-text dictation directly into the chat input, seamlessly integrated alongside `@mentions` and keyboard input.
* **Countable Eval Discipline:** 4 deterministic evaluation suites (`17` frozen, `22` dev, `10` regression held-out, `18` model-qualification cases — **100% Python checkers, zero LLM-as-a-judge**), backed by an isolated dev layer and human calibration.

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

The panel awards five belt rankings based on composite scores across four weighted rubric dimensions: **Requirements Gathering (20%)**, **Data Modeling (25%)**, **Scalability Reasoning (30%)**, and **Trade-Off Articulation (25%)**:

| Belt | Score Range | Seniority Benchmark | Benchmark Arena / Kata |
|---|---|---|---|
| **White Belt** ⚪ (白帯) | $< 60\%$ | Intern / Foundation | Baseline Diagnostic (Needs guided scope & fundamentals) |
| **Yellow Belt** 🟡 (黄帯) | $60\% - 74\%$ | Junior Engineer (L3) | [Design a URL Shortener](../data/problems/url-shortener.json) (White Belt Kata) |
| **Green Belt** 🟢 (緑帯) | $75\% - 84\%$ | Mid-Level Engineer (L4) | [Design a Notification Service](../data/problems/notification-service.json) (Green Belt Kata) |
| **Blue Belt** 🔵 (青帯) | $85\% - 94\%$ | Senior / Staff (L5) | [Design a Twitter-Scale News Feed](../data/problems/news-feed.json) (Blue Belt Kata) |
| **Black Belt** ⚫ (黒帯) | $\ge 95\%$ | Principal / Master (L6+) | Full Sparring Run (Survives multi-region failover & chaos drills) |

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
│   │   ├── url-shortener.json      # White → green belt problem definition
│   │   ├── notification-service.json # Yellow → blue belt problem definition
│   │   ├── news-feed.json          # Yellow → black belt problem definition
│   │   └── vietnam-toll-network.json # Yellow → black belt problem definition
│   └── fixtures/                   # Pre-seeded InterviewState snapshots
│       └── states.json             # Snapshots for testing mid-flight interview states
│
├── evals/                          # Evaluation suites & playtest calibration
│   ├── evals.yaml                  # Frozen 17-case behavioral regression suite (L2)
│   ├── dev_evals.yaml              # 22-case scratch dev suite for prompt tuning (L1)
│   ├── held_out_evals.yaml         # 10-case blind held-out validation suite (L3)
│   ├── mq_evals.yaml               # 18-case model-qualification battery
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
    Loaded 17 fixtures: ['state_fresh_start', 'state_mid_clarifying', 'state_requirements_complete', 'state_deep_dive', 'state_wrap_ready', 'state_fresh_passive', 'state_playtest_a_turn2', 'state_scale_only', 'state_deep_dive_arch_heavy', 'state_whiteboard_only', 'state_deep_dive_dynamo', 'state_outage_in_progress', 'state_short_session', 'state_stuck_clarifying', 'state_high_level_empty', 'state_vietnam_toll_deep_dive', 'state_white_belt_parameterized']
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
Problem files located in [`data/problems/`](../data/problems/) include comprehensive domain knowledge:
* `seed_requirements`: Initial scale, latency, durability, and functional requirements.
* `scale_facts`: Real-world numerical anchors (e.g., Hello Interview 2026 numbers, Discord Cassandra lessons).
* `expected_components` & `common_pitfalls`: Core architectural criteria for each challenge.
* `question_bank`: Specific probing questions for the Analyst, Architect, and Skeptic personas.

---

## 🎯 The Three-Layer Calibration Strategy

To prevent overfitting prompts to the test suite, DesignDojo implements a 3-layer data partition:
1. **L1 — Dev Layer (`evals/dev_evals.yaml` & `evals/transcripts/`):** Scratch cases and annotated playtest logs used to iterate prompts and guardrails.
2. **L2 — Frozen Suite (`evals/evals.yaml`):** The 17-case regression suite locked for benchmark reporting.
3. **L3 — Held-Out Set (`docs/evals/DEV-SET.md` Layer 3):** 10 blind cases written independently to verify true generalization before final submission.

---

## 📜 Build Plan & Descope Ladder

Designed for sustainable execution across 6 weeks with a formal **descope ladder** to guarantee an on-time demo:
* **Rung 0:** Win Tier B (Spline 3D lobby, belt record wall) — *Saves ~15–17 hrs, zero damage*.
* **Rung 0.5:** Jev decision layer — Flip `use_jev_moderator` off; reverts to Haiku fallback — *Saves ~5 hrs, zero damage*.
* **Rung 1:** News-feed problem — Demo 2 problems (White & Green belts) — *Saves ~6–8 hrs*.
* **Rung 2:** Session resume demo — *Saves ~4 hrs*.
* **Rung 3:** Eval suite 17 → 12 cases — *Saves ~6–8 hrs*.
* **Never Cut:** 5 agents, eval suite existence, evidence-based scorecard, deployed URL, SSE streaming.
