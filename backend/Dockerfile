# ── Build stage ──────────────────────────────────────────────────────────────
FROM python:3.13-slim AS builder

WORKDIR /app

# Install build deps needed by some Python packages (polars, etc.)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ curl \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency spec and install into a prefix we can copy to final image
COPY pyproject.toml .
RUN pip install --upgrade pip && \
    pip install --prefix=/install . --no-cache-dir

# ── Runtime stage ─────────────────────────────────────────────────────────────
FROM python:3.13-slim

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY . .

# App Runner expects the container to listen on 8080
ENV PORT=8080

# nflverse cache lives here at runtime; App Runner has an ephemeral filesystem
# so the cache rebuilds on cold start (parquet files are re-downloaded)
RUN mkdir -p /app/nflverse_cache

EXPOSE 8080

CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-8080}"]
