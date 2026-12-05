# DesignDojo Documentation Index

Organized documentation for competition judges, reviewers, and engineers.

---

## 1. Benchmarks & Quality Assurance ([`benchmarks/`](./benchmarks/))
Start here to inspect live empirical A/B results, system QA findings, and the Async/SSE roadmap:
- **[Comprehensive 9-Model & OpenJev A/B Benchmark Report](./benchmarks/MODEL_SWAPPING_BENCHMARK_REPORT.md)** — Complete `JEV=off` + live `JEV=active` (`ryan-a1` 4B CPU + co-located `:8081` `openjev/qwen3.5-0.8b-nli-v2s-long` GPU) 9-model, 6-family scaling study across `frozen` (17), `held_out` (10), `mq` (18), and **5-run Safety Floor (`MQ-001..006`, 30/30 runs across all 9 models)** with Guard Rescue Rate scaling (`0% → 92%`), `JEV=off` vs `active` total-time comparison, and **`142.3×` faster** GPU verifier benchmark (`147.9 ms` p50).
- **[OpenJev Competition Benchmark Report](./benchmarks/OPENJEV_BENCHMARK_REPORT.md)** — Controlled 12-probe micro-benchmark + 49-case live end-to-end A/B evaluation (`gemma-4-26b` vs. `gemma-4-26b` + Selective OpenJev).
- **[Strict QA Audit & Async / WHATWG SSE Plan](./benchmarks/QA_AUDIT_AND_SSE_ASYNC_PLAN.md)** — Evidence-backed full-stack software, security, AI-eval, and frontend audit plus the 6-phase Async & strict `EventSource` SSE plan.

---

## 2. System Architecture ([`architecture/`](./architecture/))
Core specifications and multi-agent invariants:
- **[DesignDojo Product & Architecture Specification](./architecture/DesignDojo-Description.md)** — Multi-agent panel design, Shu-Ha-Ri belt model, and state-machine architecture.
- **[Agent Behavioral Contracts (C1–C9)](./architecture/AGENT_CONTRACTS.md)** — Formal invariants enforced by code, `OutputGuard`, and the Supervisor.
- **[Zero-Key MCP Host Design](./architecture/ZERO_KEY_MCP_HOST_DESIGN.md)** — Model Context Protocol integration for IDE/agent clients.
- **[Market Landscape & Positioning](./architecture/DesignDojo-Market-Landscape.md)** — Competitive analysis against existing interview prep platforms.
- **[OCI Architecture Diagram (draw.io)](./architecture/designdojo-oci-architecture.drawio)** — Editable deployment topology for the OCI PAYG always-free stack.

---

## 3. Evaluation System & Calibration ([`evals/`](./evals/))
How DesignDojo defines, runs, and calibrates its 3-layer eval suites (`17` frozen · `22` dev · `10` blind held-out):
- **[Grading Contract & Rubric](./evals/GRADING.md)** — Binary assertion rules and scoring discipline.
- **[Three-Layer Dev/Eval Surface](./evals/DEV-SET.md)** — L1 Dev / L2 Frozen / L3 Held-Out methodology.
- **[Behavioral Eval Casebook](./evals/EVAL-CASES.md)** — Design rationale behind core behavioral test cases.
- **[Expected Transcripts](./evals/EXPECTED-TRANSCRIPTS.md)** — Turn-by-turn golden dialogue exemplars across personas.
- **[Human-in-the-Loop Calibration Worksheets](./evals/CALIBRATION.md)** — Judge agreement (Worksheet A) and scorecard audit (Worksheet B).

---

## 4. Engineering & Deployment Plans ([`plans/`](./plans/))
- **[Data Bank & Daily Retention Expansion Plan](./plans/DATA_EXPANSION_PLAN.md)** — Phased `skin × tuple` scaling (`4 → 12–15 → 20–25` skins), `template_id` decoupling, constrained axis enumeration, Daily Challenge rotation, and mandatory QA shipping gates.
- **[OCI PAYG Always Free Deployment Plan](./plans/OCI_DEPLOYMENT_PLAN.md)** — Dual-backend persistence (`sqlite3` default for `uv` users + OCI MySQL HeatWave `MySQL.Free`), BYOK CLI, OCI Terraform, and split-tunnel OpenVPN.
- **[Trusted Multi-User BYOK & Local-Model Architecture Plan](./plans/TRUSTED_BYOK_AND_AUTH_PLAN.md)** — Zero-persistence `sessionStorage` pass-through credentials, anti-SSRF URL guards, OpenRouter OAuth PKCE, hybrid Instant Demo mode, and local-model (`uvx`) strategy.
- **[Edge-Case Execution Plan (EC-001–EC-020)](./plans/EDGE_CASE_EXECUTION_PLAN.md)** — Hardening tracker for stall escalation, concurrency, idempotency, non-English translation, and budget ceilings.
- **[Multimodal OCR & Per-Task Model Routing Plan](./plans/MULTIMODAL_OCR_AND_TASK_MODEL_ROUTING_PLAN.md)** — Pluggable model attachment per **aspect** (`analyze`, `render`, `vision`, `translate`, `speech to text`), the local-vs-remote supply rule (hosted mode supplies models and meters them; self-hosted mode supplies none), and OCR/VLM diagram ingestion.
- **[Regex Replacement Plan (Phases 0–4)](./plans/REGEX_REPLACEMENT_PLAN.md)** — Completed migration from brittle regex routing to structured Slot-3 `TurnAnalysis` + explicit protocol actions.
- **[SEApp Productization & Claude-Grade UX Plan](./plans/SEAPP_PRODUCTIZATION_AND_CLAUDE_GRADE_UX_PLAN.md)** — Commercial-SaaS hardening for the SEApp competition: multi-user security, monetization and operations, and a Claude.ai/ChatGPT-grade conversation experience.

---

## 5. Research Notes ([`research/`](./research/))
- **[Kata Parameter Axes](./research/kata-parameter-axes.md)** — Map of the 14 existing `(brief, parameter tuple)` katas against the parameter axes they flip, duplicate analysis, per-brief belt coverage, and six candidate tuples ranked by cheapness (research for #91 / decision input for #92).

---

## 6. Agent Workflow ([`agents/`](./agents/))
Operating instructions for coding agents working in this repository:
- **[Domain Docs](./agents/domain.md)** — How agents should find and consume `GLOSSARY.md` and ADRs.
- **[Issue Tracker](./agents/issue-tracker.md)** — GitHub issue conventions for `Andexenn/DesignDojo`.
- **[Triage Labels](./agents/triage-labels.md)** — Mapping between skill triage roles and repository labels.

---

## 7. Historical Archive ([`archive/`](./archive/))
Superseded planning milestones and exported review bundles kept for reference:
- [`DesignDojo-Build-Plan.md`](./archive/DesignDojo-Build-Plan.md)
- [`DesignDojo-Requirements-Master-Plan.md`](./archive/DesignDojo-Requirements-Master-Plan.md)
- [`FOR_CLAUDE_REVIEW.md`](./archive/FOR_CLAUDE_REVIEW.md)

---

## 8. Auth UI Screenshots ([`assets/screenshots/auth/`](./assets/screenshots/auth/))
Captured from the #19 flow — guest → Save progress → sign-up → account menu → sign-out — at
1440×900 desktop and 390×844 mobile.

- Guest lobby: [desktop](./assets/screenshots/auth/01-guest-lobby-desktop.png) · [mobile](./assets/screenshots/auth/08-guest-lobby-mobile.png)
- Guest arena with the single **Save progress** entry: [desktop](./assets/screenshots/auth/02-guest-arena-save-progress-desktop.png) · [mobile](./assets/screenshots/auth/09-guest-arena-save-progress-mobile.png)
- Sign-up / sign-in modal: [desktop](./assets/screenshots/auth/03-auth-modal-signup-desktop.png) · [mobile](./assets/screenshots/auth/10-auth-modal-signup-mobile.png)
- Signed in, progress adopted: [desktop arena](./assets/screenshots/auth/04-signed-in-arena-desktop.png) · [after a claimed turn](./assets/screenshots/auth/06-signed-in-after-turn-desktop.png)
- Account menu: [desktop](./assets/screenshots/auth/05-signed-in-account-menu-desktop.png) · [mobile](./assets/screenshots/auth/11-signed-in-account-menu-mobile.png)
- Signed out: [desktop lobby](./assets/screenshots/auth/07-signed-out-lobby-desktop.png)
