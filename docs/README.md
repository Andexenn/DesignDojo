# DesignDojo Documentation

Master index for everything under `docs/`. The documentation is organized into three areas, with a record of the decisions behind them:

- **[Product](./product/OVERVIEW.md)** — what DesignDojo is and how candidates use it.
- **[Architecture](./architecture/SYSTEM_ARCHITECTURE.md)** — how the engine, agents, API, data, and security are built.
- **[Guides](./guides/LOCAL_DEVELOPMENT.md)** — how to run, test, configure, and deploy it.
- **[Architecture Decision Records](./adr/)** — the *why* behind the load-bearing design choices.

> New to the project? Read the [Product Overview](./product/OVERVIEW.md), then [Local Development](./guides/LOCAL_DEVELOPMENT.md) to get a running app. The domain vocabulary shared by code and docs lives in the repo-root **[Glossary](../GLOSSARY.md)**.

---

## Product

- **[Product Overview](./product/OVERVIEW.md)** — the problem DesignDojo solves, the multi-agent interview panel, and the Shu–Ha–Ri belt model.
- **[User Guide](./product/USER_GUIDE.md)** — walking a session: guest play, saving progress, the panel, and the scorecard.
- **[Demo Walkthrough](./product/DEMO_WALKTHROUGH.md)** — a five-minute, step-by-step tour of a real session, from the lobby to the exported scorecard.

## Architecture

- **[System Architecture](./architecture/SYSTEM_ARCHITECTURE.md)** — end-to-end topology: FastAPI + LangGraph engine, Next.js UI, SSE streaming, persistence.
- **[Agent Contracts](./architecture/AGENT_CONTRACTS.md)** — the behavioural invariants (C1–C9) enforced by code, `OutputGuard`, and the supervisor. Read before changing moderator routing, stage gates, or evidence scoring.
- **[Prompts and Skills](./architecture/PROMPTS_AND_SKILLS.md)** — the prompt templates, skill playbooks, how a turn is composed, and the safe workflow for changing either.
- **[Frontend Architecture](./architecture/FRONTEND_ARCHITECTURE.md)** — the Next.js export, interview state lifecycle, workspace drawer and diagrams, credential transport, and the scorecard.
- **[Database Schema](./architecture/DATABASE_SCHEMA.md)** — the dual SQLite/MySQL backends, entity relationships, table reference, and retention/pruning.
- **[API & Streaming](./architecture/API_AND_STREAMING.md)** — REST endpoints, the turn/SSE streaming contract, and event framing.
- **[Data & Storage](./architecture/DATA_AND_STORAGE.md)** — problem bank and fixtures, checkpoints, traces, MySQL HeatWave, and object storage.
- **[Security & Quotas](./architecture/SECURITY_AND_QUOTAS.md)** — auth, BYOK isolation (C-03), SSRF guards, Free Tier budgets, and GCRA pacers.
- **[MCP Server](./architecture/MCP_SERVER.md)** — the Model Context Protocol STDIO server for Claude Desktop, Cursor, and Antigravity.
- **[OCI Architecture Diagram](./architecture/designdojo-oci-architecture.drawio)** — editable draw.io topology of the deployment.

## Guides

- **[Local Development](./guides/LOCAL_DEVELOPMENT.md)** — prerequisites, dev vs packaged mode, offline mock mode, and pre-commit verification.
- **[Testing & Evals](./guides/TESTING_AND_EVALS.md)** — the `pytest` and Vitest suites, dataset/docs checks, and the four deterministic eval suites (`frozen`, `dev`, `held_out`, `mq`).
- **[Authoring Problem Katas](./guides/AUTHORING_KATAS.md)** — the kata schema, `parameter_tuples`, anchors and signals, and the checklist for adding a kata.
- **[Configuration](./guides/CONFIGURATION.md)** — settings precedence, model supply and per-aspect routing, and every environment variable with its default.
- **[Deployment](./guides/DEPLOYMENT.md)** — the single-VM OCI Always Free deployment, container build, Terraform, OCI Vault/Object Storage, automated CD, and split-tunnel VPN.
- **[Troubleshooting](./guides/TROUBLESHOOTING.md)** — the failure modes seen in the wild: OCI diagram uploads, Vault secrets, `429`/`413`, cloud boot, and local auth.

## Architecture Decision Records (adr/)

Each ADR records the context, the decision, and its consequences. Read the matching record before reopening one of these choices.

- **[ADR 0001 — Code decides, the LLM renders](./adr/0001-code-decides-llm-renders.md)** — routing and stage gates are deterministic; the model only phrases output.
- **[ADR 0002 — Serve the static Next.js export from FastAPI](./adr/0002-static-nextjs-in-fastapi.md)** — one process and one origin, no Node runtime in production.
- **[ADR 0003 — Proxy diagram uploads through the backend to OCI Object Storage](./adr/0003-backend-proxied-oci-object-storage.md)** — credentials and validation stay server-side.
- **[ADR 0004 — Durable GCRA rate limiting with atomic hourly quotas](./adr/0004-durable-gcra-rate-limiting.md)** — per-user limits that survive restarts and multiple workers.
- **[ADR 0005 — Dual persistence: zero-config SQLite locally, MySQL HeatWave in cloud](./adr/0005-dual-sqlite-mysql-persistence.md)** — one persistence interface, two backends.

---

## Quick links

| I want to… | Go to |
| :--- | :--- |
| Understand the product | [Product Overview](./product/OVERVIEW.md) |
| See a session end to end | [Demo Walkthrough](./product/DEMO_WALKTHROUGH.md) |
| Look up a domain term | [Glossary](../GLOSSARY.md) |
| Run the app locally | [Local Development](./guides/LOCAL_DEVELOPMENT.md) |
| Run the tests and eval suites | [Testing & Evals](./guides/TESTING_AND_EVALS.md) |
| Add or edit a problem kata | [Authoring Problem Katas](./guides/AUTHORING_KATAS.md) |
| Set an API key or model | [Configuration](./guides/CONFIGURATION.md) |
| Deploy to a cloud VM | [Deployment](./guides/DEPLOYMENT.md) |
| Fix a broken run or upload | [Troubleshooting](./guides/TROUBLESHOOTING.md) |
| Change panel behaviour safely | [Agent Contracts](./architecture/AGENT_CONTRACTS.md) |
| Understand why a design choice was made | [ADRs](./adr/) |

Repository-wide notes for coding agents live in the root `AGENTS.md`; the domain glossary is [`GLOSSARY.md`](../GLOSSARY.md) and architecture decisions are recorded in [`docs/adr/`](./adr/).
