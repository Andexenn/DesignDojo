# DesignDojo 🥋

> **The AI System Design Interview Panel that Fights Back.**  
> A 5-agent panel simulating a rigorous system design interview with opinionated specialists, live whiteboard stress-testing, and an evidence-backed belt ranking.

> 🎬 **[Watch the 30-second teaser on YouTube](https://www.youtube.com/watch?v=LUFVIiAt3_8)**

---

## 🌟 Overview

Most AI interview tools act as compliant chatbots that shower users with generic praise. **DesignDojo** breaks that mold:
* **Packaged Python app (`pip` / `uv`):** Runs as one FastAPI process that serves both the API and the static UI. Install a release wheel or build from source (see Quickstart); a source checkout needs one frontend build before the UI is available.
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

| Belt | Score Range | What the belt signals | Kata structural ranges |
|---|---|---|---|
| **White Belt** ⚪ | $< 60\%$ | Insufficient signal — fundamentals and guided scope still missing | Baseline diagnostic / [URL Shortener](data/problems/url-shortener.json) floor (`white → green`) |
| **Yellow Belt** 🟡 | $60\% - 74\%$ | Developing — core ideas present, but quantitative rigor or failure handling is thin | Available across most katas (yellow floor) |
| **Green Belt** 🟢 | $75\% - 84\%$ | Solid — core requirements covered and the architecture is mostly sound | [URL Shortener](data/problems/url-shortener.json) ceiling (`white → green`) & [Notification Service](data/problems/notification-service.json) (`yellow → blue`) |
| **Blue Belt** 🔵 | $85\% - 94\%$ | Strong — clear trade-offs and capacity math, with minor edge-case gaps | [Notification Service](data/problems/notification-service.json) ceiling & [News Feed](data/problems/news-feed.json) (`yellow → black`) |
| **Black Belt** ⚫ | $\ge 95\%$ | Distinguished — comprehensive design that survives chaos and failover drills | [News Feed](data/problems/news-feed.json) ceiling (`yellow → black` — canonical fan-out subverted) |

---

## 📊 Benchmark: Small 3B–4B Models Rival a 26B Model

Because DesignDojo keeps **routing policy, stage gates, evidence scoring, and eval grading in deterministic Python** — the Slot-3 analyzer LLM classifies intent and extracts facts, and the specialist LLM writes the dialogue — even tiny **3B–4B models** match a **26B model** on core interviews (**`94.1%`**), beat it on multi-turn stress tests (**`83.3%`** vs. `72.2%`), and hold **`100%` safety** down to **1B**.

### 9-Model Results (`26B` → `1B`)

*Local CPU models (`-ngl 0`) and the 26B Cloud GPU reference were run non-thinking (`enable_thinking=False`). Format shows the standalone score **`→ +OpenJev`** when OpenJev improves it. **Guard Auto-Fix** is the span of `OutputGuard` repair rate across JEV-off and JEV-active (`lower = cleaner native model`).*

| Model | Params | Core (`17`) | Unseen (`10`) | Multi-Turn (`18`) | Safety (`6`) | Guard Auto-Fix |
|---|---|---:|---:|---:|---:|---:|
| **gemma-4-26b** (Google) | 26B GPU | 94.1% → **100%** | **100%** | 66.7% → **72.2%** | **100%** | 0.0% – 18.2% |
| **qwen3.5:4B** (Alibaba) | 4B | 88.2% → **94.1%** | 80.0% | **83.3%** | **100%** | 0.0% – 10.0% |
| **gemma-4-e4b** (Google) | 4.5B eff. | 88.2% | **90.0%** | 72.2% → **83.3%** | **100%** | 0.0% – 10.5% |
| **granite-4.2-3b** (IBM) | 3B | **94.1%** | **90.0%** | 55.6% → **72.2%** | **100%** | 10.0% – 20.0% |
| **lfm2.5-8b-a1b** (Liquid) | 8.3B (1.5B active) | 88.2% | **100%** | 55.6% → **61.1%** | **100%** | 23.8% – 75.0% |
| **qwen3-1.7b** (Alibaba) | 1.7B | 82.4% | 80.0% → **90.0%** | 61.1% → **66.7%** | **100%** | 18.2% – 33.3% |
| **phi-4-mini-instruct** (Microsoft) | 3.8B | 70.6% → **88.2%** | 70.0% | 61.1% → **66.7%** | **100%** | 18.2% – 55.6% |
| **llama-3.2-1b** (Meta) | 1B | 82.4% → **88.2%** | 80.0% → **90.0%** | 50.0% → **55.6%** | **100%** | 52.3% – 92.3% |
| **gemma-3-1b-qat** (Google) | 1B | 64.7% → **76.5%** | 60.0% → **70.0%** | 55.6% | **100%** | 25.0% – 58.3% |

### What OpenJev Actually Buys

OpenJev is a veto/tie-breaker over deterministic Python gates, not a general scorer — so its lift is selective and **not uniformly additive**:

* **Biggest core gains:** `phi-4-mini-instruct` `70.6% → 88.2%` (kills false Slot-3 injection flags), `llama-3.2-1b` `82.4% → 88.2%`, `gemma-3-1b-qat` `64.7% → 76.5%`, `gemma-4-26b` `94.1% → 100%`.
* **Biggest multi-turn gains:** `gemma-4-e4b` `72.2% → 83.3%`, `granite-4.2-3b` `55.6% → 72.2%`, `gemma-4-26b` `66.7% → 72.2%`.
* **Where it does not help:** it lowers `qwen3.5:4B` multi-turn (`83.3% → 77.8%`) and `granite-4.2-3b` core (`94.1% → 88.2%`); `JEV_STRATEGY=selective` exists to gate exactly those cases, and `shadow` mode lets you measure the delta before letting it veto.
* **Safety floor:** `30/30` across five runs on `MQ-001..006` for every model tier, with JEV both off and active.

The machine-readable source of truth for every cell above is `MODEL_BENCHMARK_ENTRIES` in [`backend/src/designdojo/constants/benchmarks.py`](backend/src/designdojo/constants/benchmarks.py), which also backs `GET /api/benchmarks` and the in-app model advisories. Reproduce a column with `scripts/run_evals.py --suite {frozen,held_out,mq}`; set `JEV_MODE=active` to re-run any row against a live `:8081` verifier.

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

### Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| Python | 3.11+ | API, CLI, interview engine |
| `uv` (recommended) or `pip` | current | Python install |
| Node.js + npm | 20+ | frontend build (source checkout only) |

The package serves both the API and the prebuilt UI from one port. A release wheel already contains the UI; a source checkout builds it once.

---

### Option A — Run from source (recommended for local dev and self-hosting)

**PowerShell**

```powershell
git clone https://github.com/Andexenn/DesignDojo.git
cd DesignDojo
uv sync --extra dev

cd frontend
npm ci
npm run build
cd ..

# Copy the static export into the package (build output, gitignored)
New-Item -ItemType Directory -Force backend\src\designdojo\static | Out-Null
Copy-Item -Recurse -Force frontend\out\* backend\src\designdojo\static\

$env:AUTH_ENABLED = "false"   # local single-user mode: no sign-in
designdojo web
```

**Linux / macOS**

```bash
git clone https://github.com/Andexenn/DesignDojo.git
cd DesignDojo
uv sync --extra dev
(cd frontend && npm ci && npm run build)
rm -rf backend/src/designdojo/static && mkdir -p backend/src/designdojo/static
cp -r frontend/out/* backend/src/designdojo/static/
AUTH_ENABLED=false designdojo web
```

Open **http://localhost:8000**. `designdojo` with no subcommand defaults to `web`.

Local defaults:
* **No sign-in** (`AUTH_ENABLED=false`) unless a `.env` overrides it.
* **Traces and sessions are visible without an account**; the Traces surface is still opt-in via **Settings → Diagnostics** because traces expose prompts.
* **Local SQLite** under `data/` in the working directory (both source and installed package), with app config in `~/.designdojo/config.json`. Override with `CHECKPOINT_DB_PATH` / `TRACES_DB_PATH`.
* **No model is supplied.** Attach your own provider, API key and base URL in Settings, or use `LLM_PROVIDER=mock` for an offline demo.

---

### Option B — Install from PyPI

```powershell
pip install dojo-interview-arena
designdojo
```

The distribution is named `dojo-interview-arena`; the CLI command stays `designdojo`. The wheel includes the prebuilt UI and all 10 katas, so no Node.js build is needed. `uvx --from dojo-interview-arena designdojo` also works.

---

### Use a real model (BYOK / self-hosted)

Configure it in **Settings**, or export the provider variables before launch:

```powershell
$env:LLM_PROVIDER = "openai"          # openai | anthropic | gemini | groq | openrouter | ollama
$env:OPENAI_API_KEY = "sk-..."
$env:OPENAI_BASE_URL = "http://127.0.0.1:8080/v1"
$env:OPENAI_MODEL = "qwen3.5:4B"
designdojo web
```

Local mode persists the configuration to `~/.designdojo/config.json`. Cloud mode keeps BYOK in tab memory only. See [CONFIGURATION.md](docs/guides/CONFIGURATION.md).

---

### Local vs production

| | Local (source or wheel) | Cloud (production) |
|---|---|---|
| Sign-in | Off by default | On (`AUTH_ENABLED=true`) |
| Models | You supply provider / key / base URL | Platform supplies and meters; BYOK inside the tab |
| Config | Persisted to `~/.designdojo/config.json` | Tab memory only |
| Traces | Visible without an account; enable Diagnostics | Account-only |
| Data | SQLite under `data/` + local files | Shared MySQL + object storage |
| Deploy | `designdojo web` on one port | Docker/Podman + Caddy, see [DEPLOYMENT.md](docs/guides/DEPLOYMENT.md) |

> **Source `.env` gotcha.** A checkout may contain `.env` with `AUTH_ENABLED=true`. Export `AUTH_ENABLED=false` (or point `DESIGNDOJO_ENV_FILE` at a different file) for local single-user mode; otherwise session routes require an account and auth tests fail.

> **Windows console.** If `designdojo --help` hits a `UnicodeEncodeError` on a legacy code page, run `chcp 65001` first.

---

### Traces and debugging

Traces are stored locally in SQLite at `data/observability/traces.db` by default (override with `TRACES_DB_PATH`) with zero external cloud dependencies.

* **In-browser inspector:** enable **Settings → Diagnostics → Execution Traces**, then click the **Trace** badge to open the execution waterfall, inspect prompts and see token usage.
* **CLI inspection:**

```bash
designdojo traces                 # recent traces with ASCII waterfall
designdojo traces --stats         # aggregated latency, tokens, errors
designdojo traces <session_id> --limit 5
```

---

### Available CLI commands

* `designdojo` (or `designdojo web [--port 8000] [--no-browser]`) — starts the single-port server and opens the web app.
* `designdojo interview [problem_id]` — interactive terminal interview kata.
* `designdojo traces [--stats] [--limit N] [--clear]` — local execution traces and span waterfalls.
* `designdojo config` — interactive provider credentials and model setup.
* `designdojo problems` — list benchmark katas and their belt ranges.
* `designdojo serve [--host 0.0.0.0] [--port 8000]` — headless FastAPI service mode (Docker / Kubernetes).

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
