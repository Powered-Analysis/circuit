#!/usr/bin/env bash
# Local dev server. Requires uv and a running local Postgres.
# Usage: ./run.sh
set -e
cd "$(dirname "$0")"
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"
uv run uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
