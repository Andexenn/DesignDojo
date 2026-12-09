# ADR 0002 — Serve the static Next.js export from FastAPI

- **Status:** Accepted
- **Date:** 2026-12-07
- **Related:** [Deployment](../guides/DEPLOYMENT.md),
  [System Architecture](../architecture/SYSTEM_ARCHITECTURE.md)

## Context

The UI is a Next.js App Router application (`frontend/`) and the engine is a Python FastAPI service
(`backend/src/designdojo/`). Every screen the user needs — the lobby, the arena, `/share/?token=…`
— is a client component that talks to `/interview/*` and `/api/*` over `fetch`. There is no server
rendering, no per-request data, and no route handler.

Hosting that as two services would mean a Node process beside the Python one on the same 2 GB
container budget, two releases to keep in step, a second health check, and a reverse-proxy split
between page routes and API routes. It would also break the promise that a user can `pip install`
the project and get the whole product, because a packaged install has no Node toolchain.

## Decision

Build the frontend as a **fully static export** and serve it from the same FastAPI process.

- `frontend/next.config.mjs` sets `output: 'export'`, `trailingSlash: true` and
  `images: { unoptimized: true }`, so `npm run build` writes plain HTML/JS/CSS to `frontend/out`.
- `infrastructure/deploy/Dockerfile` is multi-stage: a `node:20-alpine` builder produces
  `frontend/out`, and the runtime stage copies it to `backend/src/designdojo/static`. Local
  development copies the same directory there, and it is git-ignored build output.
- `create_app()` (`main.py`) checks for `static/index.html`. When present it registers `GET /`
  (which rewrites the Open Graph `og:image`/`og:url` to the request's origin) and mounts
  `StaticFiles(directory=..., html=True)` at `/`. API routers are included first, so `/interview`
  and `/api` keep priority. When the bundle is absent — a plain backend checkout — `/` returns the
  JSON service banner instead.
- The container runs **exactly one worker**:
  `uvicorn designdojo.main:app --workers 1`. The process holds the checkpointer, the object-storage
  client and the rate-limiter state, so a second worker would double-count and fragment state.
- `designdojo web` (and bare `designdojo`) starts that same app with `uvicorn.run(...)`, picks the
  next free port when the requested one is busy, and opens the browser. The published wheel ships
  `static/**/*` and `data/**/*` via `[tool.setuptools.package-data]`.

## Consequences

**Positive**

- One container, one health check (`/health`), one release artifact; Caddy proxies a single upstream
  (`designdojo-app:8000`) for pages and API alike.
- `pip install dojo-interview-arena && designdojo` is a complete product with no Node runtime on the user's
  machine.
- Same-origin requests in production, so browser calls to `/interview/*` need no API base URL
  (`NEXT_PUBLIC_API_BASE` defaults to empty).
- The static bundle is trivially cacheable and cannot execute server-side code.

**Negative / costs**

- No server-side rendering, route handlers, middleware or ISR: anything that needs per-request
  HTML must be a client fetch (for example `/share/` loads `GET /interview/shared/{token}` in the
  browser).
- Images are unoptimized; Next's image optimizer is unavailable.
- The frontend must be rebuilt whenever UI code changes, and the `static/` directory must never be
  edited by hand.
- Single-worker means the design deliberately forgoes CPU parallelism at the process level; scale
  is vertical, and multi-worker would require moving all in-process state to the shared databases
  first.
