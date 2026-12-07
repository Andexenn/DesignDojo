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
* **Living Interactive Whiteboard (Draw ↔ Text):** A custom interactive whiteboard canvas lets candidates draw architecture nodes and arrows visually or edit text arrows (`Client -> LB -> API -> Redis -> DB`) in real time while specialists inspect the topology and flash failure modes.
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
| **White Belt** ⚪ (白帯) | $< 60\%$ | Intern / Foundation | Baseline Diagnostic / [URL Shortener](data/problems/url-shortener.json) floor (`white → green`) |
| **Yellow Belt** 🟡 (黄帯) | $60\% - 74\%$ | Junior Engineer (L3) | Overlap tier across all 3 briefs |
| **Green Belt** 🟢 (緑帯) | $75\% - 84\%$ | Mid-Level Engineer (L4) | [URL Shortener](data/problems/url-shortener.json) ceiling (`white → green`) & [Notification Service](data/problems/notification-service.json) (`yellow → blue`) |
| **Blue Belt** 🔵 (青帯) | $85\% - 94\%$ | Senior / Staff (L5) | [Notification Service](data/problems/notification-service.json) ceiling & [News Feed](data/problems/news-feed.json) (`yellow → black`) |
| **Black Belt** ⚫ (黒帯) | $\ge 95\%$ | Principal / Master (L6+) | [News Feed](data/problems/news-feed.json) ceiling (`yellow → black` — canonical fan-out subverted) |

---

## 📚 Documentation

The full documentation set lives in [`docs/README.md`](docs/README.md):

* **[Product Overview](docs/product/OVERVIEW.md)** — the problem DesignDojo solves, the multi-agent panel, and the belt model.
* **[User Guide](docs/product/USER_GUIDE.md)** — walking a session: guest play, saving progress, the whiteboard, and the scorecard.
* **[Demo Walkthrough](docs/product/DEMO_WALKTHROUGH.md)** — a five-minute, step-by-step tour of a real session, from the lobby to the exported scorecard.
* **[System Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md)** — the FastAPI + LangGraph engine, Next.js UI, SSE streaming, and persistence.
* **[Deployment](docs/guides/DEPLOYMENT.md)** — the single-VM OCI Always Free deployment, Terraform, automated CD, and split-tunnel VPN.
* **[Glossary](GLOSSARY.md)** — the domain vocabulary shared by the code and the docs: kata, belt, stage gate, parameter tuple, and the agent slots.
* **[Architecture Decision Records](docs/adr/)** — the *why* behind the load-bearing choices (code decides / LLM renders, static Next.js in FastAPI, backend-proxied object storage, durable GCRA quotas, dual SQLite/MySQL persistence).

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

## 📄 License

This project is licensed under the [MIT License](LICENSE).
