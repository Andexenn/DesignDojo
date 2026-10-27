FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy backend requirements and install
COPY backend/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend application and shared data directory
COPY backend/app/ ./app/
COPY data/ ./data/

# Default port (Render overrides PORT at runtime)
ENV PORT=8000
EXPOSE 8000

# Use shell form of CMD so $PORT evaluates dynamically
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1
