# ARCHON AI API container (multi-stage, non-root, uv locked workspace)
FROM ghcr.io/astral-sh/uv:0.12.0 AS uv_bin

FROM python:3.12-slim AS builder
COPY --from=uv_bin /uv /uvx /usr/local/bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Copy workspace manifests first for dependency layer caching
COPY pyproject.toml uv.lock ./
COPY packages/cbm/pyproject.toml packages/cbm/pyproject.toml
COPY apps/api/pyproject.toml apps/api/pyproject.toml

RUN uv sync --frozen --no-dev --no-install-workspace

# Copy source and install workspace packages
COPY packages/cbm/src packages/cbm/src
COPY packages/cbm/schema packages/cbm/schema
COPY apps/api/src apps/api/src
COPY apps/api/alembic.ini apps/api/alembic.ini
COPY apps/api/alembic apps/api/alembic

RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS runtime
RUN groupadd --gid 10001 archon && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin archon

WORKDIR /app
COPY --from=builder --chown=archon:archon /app /app

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER archon
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]

CMD ["uvicorn", "archon_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
