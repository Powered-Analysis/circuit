"""Resolves the git SHA of the running code, once per process, for `submissions.app_version`.

Prefers the GIT_SHA env var — set at deploy time (e.g. by the Fly.io build step or CI) — since a
production container typically doesn't ship a .git directory. Falls back to `git rev-parse HEAD` for
local dev, where the working tree is present.

The root Dockerfile threads GIT_SHA in at build time via `ARG GIT_SHA` / `ENV GIT_SHA=$GIT_SHA`;
`.github/workflows/deploy.yml` supplies it with `flyctl deploy --build-arg GIT_SHA=${{ github.sha }}`.
Any environment that builds the image without passing `--build-arg GIT_SHA=...` (or without a .git dir
present) still resolves APP_VERSION to None — silently, no crash.
"""
from __future__ import annotations

import os
import subprocess


def _resolve_git_sha() -> str | None:
    env_sha = os.environ.get("GIT_SHA")
    if env_sha:
        return env_sha
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
            cwd=os.path.dirname(__file__),
        )
        return result.stdout.strip() or None
    except (subprocess.SubprocessError, OSError):
        return None


APP_VERSION: str | None = _resolve_git_sha()
