# Circuit backend — production image. Build context is the repo root; the
# app itself lives under backend/. See docs/engineering/deploy-runbook.md
# for the Fly.io provisioning steps that consume this image.

# Frontend SPA build (see frontend/README.md). Kept as its own stage so it
# doesn't depend on GIT_SHA below — a code-only change keeps this layer cached.
FROM node:22-bookworm-slim AS frontend

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./

# Inlined into the JS bundle by Vite at build time (import.meta.env) — not
# secrets, but must arrive as build args because Fly's runtime secrets
# (circuit-staging's SUPABASE_URL/SUPABASE_PUBLISHABLE_KEY) are only visible
# inside the running container, never to this build step. See
# docs/engineering/deploy-runbook.md § 2c.
ARG VITE_SUPABASE_URL
ARG VITE_SUPABASE_PUBLISHABLE_KEY
ENV VITE_SUPABASE_URL=$VITE_SUPABASE_URL \
    VITE_SUPABASE_PUBLISHABLE_KEY=$VITE_SUPABASE_PUBLISHABLE_KEY

RUN npm run build

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# libcairo2 is a runtime-only shared library cairosvg loads via cffi to
# rasterize SVG figures (issue #77) — pillow-heif's HEIC/HEIF decoding ships
# its own bundled libheif in the wheel, so it needs nothing added here.
RUN apt-get update && apt-get install -y --no-install-recommends libcairo2 \
    && rm -rf /var/lib/apt/lists/*

# Deps-first layer: only pyproject.toml + uv.lock, so a code-only change
# below doesn't invalidate this (slow) dependency-resolution layer.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/app ./app
RUN uv sync --frozen --no-dev

COPY --from=frontend /frontend/dist ./frontend/dist
ENV FRONTEND_DIST_DIR=/app/frontend/dist

ENV PATH="/app/.venv/bin:$PATH"

# Declared late: GIT_SHA is unique per build (every commit), so an ARG
# invalidates every layer from its declaration onward. Placing it after the
# expensive uv sync layers keeps those cached across deploys of unchanged code.
ARG GIT_SHA
ENV GIT_SHA=$GIT_SHA

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
