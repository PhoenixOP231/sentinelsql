# syntax=docker/dockerfile:1.7

# ---- Stage 1: Dependency builder ----
FROM python:3.13-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY pyproject.toml requirements.txt* ./
COPY app ./app
RUN pip install --upgrade pip \
    && if [ -f requirements.txt ]; then \
         pip install -r requirements.txt; \
       else \
         pip install ".[redis]"; \
       fi

# ---- Stage 2: Minimal non-root runtime ----
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    APP_HOST=0.0.0.0 \
    APP_PORT=8000 \
    STATE_DB_PATH=/app/data/sentinelsql_state.db \
    DEMO_DB_PATH=/app/data/sentinelsql_demo.db

WORKDIR /app

RUN groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --home-dir /app --no-create-home --shell /usr/sbin/nologin appuser

COPY --from=builder /opt/venv /opt/venv
# Application source stays root-owned (read-only to appuser); only /app/data is writable.
COPY . .

RUN mkdir -p /app/data \
    && chown -R appuser:appuser /app/data \
    && chmod 0750 /app/data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
