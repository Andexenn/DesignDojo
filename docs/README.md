# DesignDojo Documentation

Master index for everything under `docs/`. The documentation is organized into three areas:

- **[Product](./product/OVERVIEW.md)** — what DesignDojo is and how candidates use it.
- **[Architecture](./architecture/SYSTEM_ARCHITECTURE.md)** — how the engine, agents, API, data, and security are built.
- **[Guides](./guides/LOCAL_DEVELOPMENT.md)** — how to run, test, configure, and deploy it.

> New to the project? Read the [Product Overview](./product/OVERVIEW.md), then [Local Development](./guides/LOCAL_DEVELOPMENT.md) to get a running app.

---

## Product

- **[Product Overview](./product/OVERVIEW.md)** — the problem DesignDojo solves, the multi-agent interview panel, and the Shu–Ha–Ri belt model.
- **[User Guide](./product/USER_GUIDE.md)** — walking a session: guest play, saving progress, the panel, and the scorecard.

## Architecture

- **[System Architecture](./architecture/SYSTEM_ARCHITECTURE.md)** — end-to-end topology: FastAPI + LangGraph engine, Next.js UI, SSE streaming, persistence.
- **[Agent Contracts](./architecture/AGENT_CONTRACTS.md)** — the behavioural invariants (C1–C9) enforced by code, `OutputGuard`, and the supervisor. Read before changing moderator routing, stage gates, or evidence scoring.
- **[API & Streaming](./architecture/API_AND_STREAMING.md)** — REST endpoints, the turn/SSE streaming contract, and event framing.
- **[Data & Storage](./architecture/DATA_AND_STORAGE.md)** — problem bank and fixtures, checkpoints, traces, MySQL HeatWave, and object storage.
- **[Security & Quotas](./architecture/SECURITY_AND_QUOTAS.md)** — auth, BYOK isolation (C-03), SSRF guards, Free Tier budgets, and GCRA pacers.
- **[MCP Server](./architecture/MCP_SERVER.md)** — the Model Context Protocol STDIO server for Claude Desktop, Cursor, and Antigravity.
- **[OCI Architecture Diagram](./architecture/designdojo-oci-architecture.drawio)** — editable draw.io topology of the deployment.

## Guides

- **[Local Development](./guides/LOCAL_DEVELOPMENT.md)** — prerequisites, dev vs packaged mode, offline mock mode, and pre-commit verification.
- **[Testing & Evals](./guides/TESTING_AND_EVALS.md)** — the `pytest` and Vitest suites, dataset/docs checks, and the four deterministic eval suites (`frozen`, `dev`, `held_out`, `mq`).
- **[Configuration](./guides/CONFIGURATION.md)** — settings precedence, model supply and per-aspect routing, and every environment variable with its default.
- **[Deployment](./guides/DEPLOYMENT.md)** — the single-VM OCI Always Free deployment, container build, Terraform, OCI Vault/Object Storage, automated CD, and split-tunnel VPN.

---

## Quick links

| I want to… | Go to |
| :--- | :--- |
| Understand the product | [Product Overview](./product/OVERVIEW.md) |
| Run the app locally | [Local Development](./guides/LOCAL_DEVELOPMENT.md) |
| Run the tests and eval suites | [Testing & Evals](./guides/TESTING_AND_EVALS.md) |
| Set an API key or model | [Configuration](./guides/CONFIGURATION.md) |
| Deploy to a cloud VM | [Deployment](./guides/DEPLOYMENT.md) |
| Change panel behaviour safely | [Agent Contracts](./architecture/AGENT_CONTRACTS.md) |

Repository-wide notes for coding agents live in the root `AGENTS.md`; the domain glossary is `GLOSSARY.md` and architecture decisions are recorded in `docs/adr/`.
