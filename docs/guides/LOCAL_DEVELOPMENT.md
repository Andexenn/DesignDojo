# Local Development

How to run DesignDojo on a developer machine, in either split dev mode (FastAPI + Next.js) or packaged single-port mode, plus the exact verification gates to run before you commit.

- The interview engine is `backend/src/designdojo/` (FastAPI + LangGraph).
- The UI is `frontend/` (Next.js static export), built into the backend for serving.

---

## 1. Prerequisites

| Tool | Version | Notes |
| :--- | :--- | :--- |
| Python | 3.11+ (`requires-python = ">=3.11"`) | CI and the production image use 3.12. |
| `uv` | Latest | Creates the `.venv` and installs locked deps from `uv.lock`. |
| Node.js | 20+ | Matches the `node:20-alpine` frontend build stage and the CI `node-version: "20"` setup. |
| `npm` | Bundled with Node | `npm ci` / `npm test` / `npm run build`. |

The repository keeps one `pyproject.toml` at the root that points setuptools at `backend/src`, so a single `uv sync` installs the engine, the CLI (`designdojo`), and the dev/test extras.

---

## 2. Create the environment

```bash
# From the repository root
uv sync --extra dev
```

`--extra dev` adds `ruff`, `pytest`, and `pytest-asyncio`. This produces `.venv/` at the repo root (`.venv\Scripts\python.exe` on Windows, `.venv/bin/python` on Linux/macOS).

```bash
# Frontend dependencies
cd frontend
npm ci
```

---

## 3. Run in offline mock mode (no API keys, no network)

Every deterministic gate and every non-`mq` eval suite runs against the mock provider. Set an explicit mock provider so no live model is called.

PowerShell (used by the repo's CI-parity commands):

```powershell
$env:LLM_PROVIDER = "mock"
$env:AUTH_ENABLED = "false"
```

Bash / zsh:

```bash
export LLM_PROVIDER=mock
export AUTH_ENABLED=false
```

- `LLM_PROVIDER=mock` forces every task aspect (`analyze`, `render`, `vision`) onto the deterministic mock, overriding any per-aspect override.
- `AUTH_ENABLED=false` forces the packaged/local app to skip login, even when a `.env` sets `AUTH_ENABLED=true`.

> **Local `.env` gotcha.** In a source checkout, `Settings` loads `<repo>/.env`. If that file sets `AUTH_ENABLED=true` without a matching `AUTH_JWT_SECRET`, the auth endpoints and every session-owned route reject unsigned requests (HTTP 403), which makes `pytest` fail on routes that expect an owner. Exporting `AUTH_ENABLED=false` (as above) overrides the file. To bypass the `.env` file entirely, point `DESIGNDOJO_ENV_FILE` at a nonexistent path, for example `DESIGNDOJO_ENV_FILE=./none.env`. See [CONFIGURATION.md](./CONFIGURATION.md) for the full precedence order.

---

## 4. Dev mode: split backend and frontend

Dev mode runs two processes: FastAPI for the API/SSE engine and `next dev` for the UI with hot reload.

### 4.1 Backend (FastAPI)

```bash
# Serve the API only (headless). Binds HOST:PORT (default 0.0.0.0:8000).
designdojo serve --port 8000 --reload
```

`designdojo serve` runs `uvicorn designdojo.main:app` and supports `--host`, `--port`, and `--reload`. If the requested port is busy, it automatically moves to the next free port and prints the change.

### 4.2 Frontend (Next.js dev server)

```bash
cd frontend
npm run dev
```

`next dev` serves the UI on `http://localhost:3000`. The app reads the API base from `NEXT_PUBLIC_API_BASE` (default: empty, meaning same-origin `/interview/*` and `/api/*`). For dev against a separate backend, set it explicitly:

```bash
NEXT_PUBLIC_API_BASE=http://localhost:8000 npm run dev
```

Server CORS must allow the dev origin. The default `CORS_ORIGINS` is `http://localhost:3000`, which matches `next dev`; `designdojo serve` uses that default and prints the bound port.

---

## 5. Packaged mode: single port, one process

Packaged mode builds the static export into the backend and serves everything (UI + API) from the single FastAPI process.

### 5.1 Build the static UI

```bash
cd frontend
npm run build    # next build -> frontend/out (output: 'export', trailingSlash: true)
```

`frontend/next.config.mjs` sets `output: 'export'`, so `next build` produces a static export in `frontend/out`.

### 5.2 Copy it into the backend and serve

The production image copies `frontend/out` into `backend/src/designdojo/static`, and `main.py` mounts that directory at `/` (with a rendered `index.html`) when present. You can reproduce that locally:

```powershell
# Copy the static export into the backend package (build output, gitignored)
Copy-Item -Recurse -Force frontend\out\* backend\src\designdojo\static\
```

```bash
# Then serve both UI and API on one port
designdojo web --port 8000
```

`designdojo web` is the browser-launching entry point (it opens the default browser after a short delay, disable with `--no-browser`). If `backend/src/designdojo/static/index.html` is absent, `GET /` returns a JSON service banner instead of the UI.

> **`backend/src/designdojo/static/` is build output.** It is gitignored (`backend/src/designdojo/static/` in `.gitignore`) and produced from `frontend/out`, normally by `infrastructure/deploy/Dockerfile` at image build time. Never edit files under `static/`; always edit `frontend/src` and rebuild.

### 5.3 CLI reference

| Command | Purpose |
| :--- | :--- |
| `designdojo web [--host H] [--port P] [--no-browser]` | Launch the in-browser arena on one port (default host `127.0.0.1`, port `8000`). |
| `designdojo serve [--host H] [--port P] [--reload]` | Headless FastAPI service (default host `0.0.0.0`, port `8000`). |
| `designdojo interview [problem_id]` | Terminal sparring loop (default problem `url-shortener`). |
| `designdojo problems` | List the available challenge katas and their belt ranges. |
| `designdojo config` | Interactive provider and API-key setup, saved to `~/.designdojo/config.json`. |
| `designdojo traces [session_id] [--limit N] [--stats] [--clear]` | Inspect local execution traces and the turn waterfall. |
| `designdojo mcp` | Run the MCP STDIO server for Claude Desktop, Cursor, or Antigravity. |

Running `designdojo` with no subcommand defaults to `web`.

### 5.4 Makefile targets are Podman-backed

The `Makefile` targets (`make test`, `make units`, `make evals`, `make serve`, ...) run inside a Podman container and assume a Linux shell (`:Z` volume flags, `find`-based `clean`). On Windows or any host without Podman they will not run. Invoke the commands in the next section directly instead.

---

## 6. Pre-commit verification

Run these from the repository root. They are the gates CI runs, and they pass offline against the mock provider.

```powershell
$env:LLM_PROVIDER = "mock"
$env:AUTH_ENABLED = "false"

.venv\Scripts\python.exe -m pytest backend/tests -q            # backend unit + integration suite
.venv\Scripts\python.exe -m ruff check --config backend/pyproject.toml backend scripts
.venv\Scripts\python.exe scripts\validate_data.py              # problems, fixtures, all 4 eval suites
.venv\Scripts\python.exe scripts\check_docs_claims.py          # doc links, eval claims, docs index

cd frontend
npm test                                                       # Vitest + Testing Library (src/**/*.test.{ts,tsx})
npm run build                                                  # type/build gate
```

The same commands with `uv run` (used verbatim in CI):

```bash
uv run ruff check --config backend/pyproject.toml backend scripts
uv run pytest backend/tests
uv run python scripts/validate_data.py
uv run python scripts/check_docs_claims.py
(cd frontend && npm test && npm run build)
```

- `pytest backend/tests` is the authoritative count of backend tests; do not hard-code a number in docs.
- `npm test` runs `vitest run`, which discovers `src/**/*.test.{ts,tsx}` (configured in `frontend/vitest.config.mts`, jsdom environment).
- Behaviour changes to the panel must also pass the eval suites: `scripts/run_evals.py --suite frozen`, `--suite dev`, and `--suite held_out`. See [TESTING_AND_EVALS.md](./TESTING_AND_EVALS.md).

---

## 7. Where things live

| Path | What it is |
| :--- | :--- |
| `backend/src/designdojo/` | Interview engine: API, graph, workers, LLM clients, config. |
| `backend/tests/` | Backend pytest suite. |
| `frontend/src/` | UI source. Edit here, never `static/`. |
| `frontend/out/` | Next.js static export (build output). |
| `backend/src/designdojo/static/` | Served copy of `frontend/out` (gitignored build output). |
| `data/problems/`, `data/fixtures/` | Problem bank and deterministic state fixtures. |
| `evals/` | The four eval suites and saved run artifacts (`evals/results/`). |
| `scripts/` | Validation, eval runner, MCP/benchmark helpers. |
| `infrastructure/` | Container build, ingress, Terraform, VPN. See [DEPLOYMENT.md](./DEPLOYMENT.md). |

For every configuration key and its default, see [CONFIGURATION.md](./CONFIGURATION.md).
