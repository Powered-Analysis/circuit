"""Resolves the git SHA of the running code, once per process, for `submissions.app_version`.

Prefers the GIT_SHA env var — set at deploy time (e.g. by the Fly.io build step or CI) — since a
production container typically doesn't ship a .git directory. Falls back to `git rev-parse HEAD` for
local dev, where the working tree is present.

TODO(Phase 3 deploy): nothing sets GIT_SHA yet — Dockerfile/fly.toml don't exist. Until they do,
APP_VERSION resolves to None in any environment without a .git dir (silently — no crash). Wire this up
when writing the Dockerfile: either `fly deploy --env GIT_SHA=$(git rev-parse HEAD)` (set on your machine,
where .git exists) or bake it in at image build time via `ARG GIT_SHA` / `ENV GIT_SHA=$GIT_SHA`.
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
