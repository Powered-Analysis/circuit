# Circuit backend — production image. Build context is the repo root; the
# app itself lives under backend/. See docs/engineering/deploy-runbook.md
# for the Fly.io provisioning steps that consume this image.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# Deps-first layer: only pyproject.toml + uv.lock, so a code-only change
# below doesn't invalidate this (slow) dependency-resolution layer.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/app ./app
RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:$PATH"

# Declared late: GIT_SHA is unique per build (every commit), so an ARG
# invalidates every layer from its declaration onward. Placing it after the
# expensive uv sync layers keeps those cached across deploys of unchanged code.
ARG GIT_SHA
ENV GIT_SHA=$GIT_SHA

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
