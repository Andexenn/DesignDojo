# ------------------------------------------------------------------------------
# Stage 1: Build dependencies in an isolated builder environment
# ------------------------------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ------------------------------------------------------------------------------
# Stage 2: Minimal runtime image without compilers or build artifacts
# ------------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/install/bin:$PATH" \
    PYTHONPATH="/install/lib/python3.11/site-packages:$PYTHONPATH"

# Install curl strictly for container health check probes and create non-root user
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 appuser

# Copy installed Python packages from builder stage
COPY --from=builder /install /install

# Copy backend application and shared problem dataset
COPY --chown=appuser:appuser backend/src/designdojo/ ./designdojo/
COPY --chown=appuser:appuser data/ ./data/

# Ensure runtime directories exist and /app is owned by appuser
RUN mkdir -p /app/data/checkpoints && chown -R appuser:appuser /app

# Switch to non-root user for security hardening
USER appuser

ENV PORT=8000
EXPOSE 8000

# Use shell form of CMD so $PORT evaluates dynamically
CMD uvicorn designdojo.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1
