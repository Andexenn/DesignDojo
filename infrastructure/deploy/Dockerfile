# Multi-stage production build for DesignDojo (Unified Next.js static export + FastAPI)
# Build from repository root:
#   podman build --ignorefile infrastructure/deploy/Dockerfile.dockerignore -f infrastructure/deploy/Dockerfile -t localhost/designdojo:latest .

# ------------------------------------------------------------------------------
# Stage 1: Build static Next.js export (`frontend/out`)
# ------------------------------------------------------------------------------
FROM docker.io/library/node:20-alpine AS frontend-builder

WORKDIR /build/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./

# Keep empty by default so browser hits same-origin `/interview/*` & `/api/*` via Caddy
ARG NEXT_PUBLIC_API_BASE=""
ARG NEXT_PUBLIC_SITE_URL=""
ENV NEXT_PUBLIC_API_BASE=${NEXT_PUBLIC_API_BASE} \
    NEXT_PUBLIC_SITE_URL=${NEXT_PUBLIC_SITE_URL} \
    NEXT_TELEMETRY_DISABLED=1

RUN npm run build

# ------------------------------------------------------------------------------
# Stage 2: Python 3.12 + FastAPI + LangGraph runtime serving static bundle
# ------------------------------------------------------------------------------
FROM docker.io/library/python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app/backend/src" \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    sqlite3 \
    tini \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.7 /uv /usr/local/bin/uv

WORKDIR /app

# 1) Locked runtime dependency layer (cached unless pyproject/uv.lock change)
COPY pyproject.toml uv.lock README.md ./
COPY backend/pyproject.toml backend/pyproject.toml
RUN uv sync --frozen --no-dev --no-install-project

# 2) Application code, immutable problem bank, and static Next.js bundle
COPY backend/src backend/src
COPY data/problems data/problems
COPY --from=frontend-builder /build/frontend/out backend/src/designdojo/static
RUN uv sync --frozen --no-dev

# 3) Non-root execution user & isolated SQLite runtime directory
RUN groupadd --system --gid 10001 designdojo \
    && useradd --system --uid 10001 --gid designdojo --home-dir /var/lib/designdojo --create-home designdojo \
    && mkdir -p /var/lib/designdojo/checkpoints /var/lib/designdojo/observability \
    && chown -R designdojo:designdojo /var/lib/designdojo

USER designdojo

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

ENTRYPOINT ["/usr/bin/tini", "--"]

# Single worker mandatory while SQLite WAL + in-memory rate limits run in-process
CMD ["uvicorn", "designdojo.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips=127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"]
