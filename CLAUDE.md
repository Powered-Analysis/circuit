# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What Circuit is

A **skeptical reviewer for AI-generated analysis** aimed at non-technical business leaders. Circuit does not *do* analysis — it critiques analysis (usually AI-produced) that the user submits, maps issues to error categories with severity and plain-English evidence, and hands the user a copy-pasteable next step to take back to their own analytics tool. The structured critique report *is* the product. See `README.md` for the full product framing and design principles (critic not analyst; poses questions rather than answering them; GUI-only, users never write code).

## Repo layout

- `backend/` — the entire application: a FastAPI + async Python service (Python 3.12+, managed with `uv`). This is where nearly all work happens.
- `frontend/` — a Vite + React + TypeScript SPA (see `frontend/README.md`), served by the FastAPI backend in production. Also holds `test_harness.html`, a single-file local dev harness that drives the SSE endpoints by hand without needing the full SPA running.
- `refs/circuit-prds/` — read-only PRD submodule (see below). The `PRD N` references throughout the backend code point at specs in here.

## Backend commands

All commands run from `backend/`. Dependencies are managed by `uv` (`pyproject.toml` + `uv.lock`).

```bash
./run.sh                              # dev server: uvicorn on :8080 with --reload (needs local Postgres + uv)
uv sync                              # install/refresh dependencies
psql $DATABASE_URL -f app/db/schema.sql   # create/upgrade the DB schema (idempotent, safe to re-run)
uv run pytest                        # run tests (asyncio_mode=auto; ~57 test files in backend/tests/)
uv run pytest path/to/test_x.py::test_name   # run a single test
```

Config comes from `backend/.env` (copy from `.env.example`). Key vars: `DATABASE_URL`, `ANTHROPIC_API_KEY`. Model choices and timeouts live in `app/config.py` (`reviewer_model`, `chat_model`, `reviewer_timeout_seconds`).

Manual end-to-end testing: start the backend, then run `npm run dev` in `frontend/` (see `frontend/README.md`) for the full SPA against it. `frontend/test_harness.html` still works as a lightweight fallback that drives the SSE endpoints directly against `http://localhost:8080` without needing the SPA running.

## Architecture

The backend implements a **three-phase review lifecycle**, orchestrated by `app/dispatcher/dispatcher.py`. The two API surfaces are both **SSE streams**:

- **Stream A** — `POST /api/submissions` (`app/api/submissions.py`) runs a review and streams progress + the final report.
- **Stream B** — `GET /api/sessions/{id}/stream` + `POST /api/sessions/{id}/messages` (`app/api/sessions.py`) is the post-report chat.

**Phase 1 — Gate + context review.** `_gate1_validate` does cheap structural validation (size/count/MIME limits from `app/models/input.py`). Then the `ContextReviewer` (`app/reviewers/context_reviewer.py`) is an LLM gate that decides whether the submission is a reviewable quantitative analysis (rejecting raw data, prompts, non-analytical text, etc.) and, on accept, extracts structured context (domain, type, research question, methods…) used to steer the critique reviewers.

**Phase 2 — parallel critique fan-out.** Seven critique reviewers run concurrently (`asyncio.as_completed`), each mapped to a `ReviewerCategory`: measurement, dgp, causality, size_and_variance, missing_data, outliers, data_visualization. They are wired in `app/reviewers/__init__.py::build_reviewer_registry`. All share `BaseCritiqueReviewer` (`_critique_base.py`), which calls Anthropic with a JSON-schema structured output and a per-reviewer system prompt. Each reviewer file (e.g. `measurement.py`, `size_and_variance.py`) is *just* a category + a system prompt string; the base handles the API call, parsing, retries, and error typing. One shared prompt preamble and two shared footers matter:
  - `common_preamble(reviewer_name)` — prepended to all seven (PRD 5 §Technical Considerations asks for a shared header, PRD 6 reuses it). Frames the whole Circuit system, lists the seven-reviewer roster with a "stay in your lane" instruction, and carries the General Analysis Principles / General Review Principles. The roster names must match each reviewer's self-name and its `## Out of Scope` cross-references.
  - `_COMMON_STYLE_FOOTER` — appended to all seven (non-technical tone; recall over precision on *whether* to raise a finding, precision retained for severity/`not_fixable` per PRD 5 §Confidence Calibration; and the per-field length budget that keeps a finding card notification-sized, ~80 words across `remediation_outlook`/`evidence`/`explanation`/`next_step`, so the report can lay cards out two abreast).
  - `_LIMITATION_AWARE_FOOTER` — appended only to the four PRD 6 "computation-native" reviewers (size_and_variance, missing_data, outliers, data_visualization) that can't see the raw dataset. The three PRD 5 "prose-native" reviewers (measurement, dgp, causality) omit it.
  - `data_visualization` is the only `multimodal = True` reviewer — it receives the uploaded figure as an image block.

**Phase 3 — aggregation + chat.** `app/dispatcher/aggregator.py::assemble_report` collects findings and derives the `Verdict` (walk_away / needs_revision / usable — see `derive_verdict` for the exact rule). The finished `SessionState` is stashed in an in-memory `session_store` (`app/dispatcher/session_store.py`, a process-local singleton) so the chat agent (`app/chat/agent.py`, runs on `chat_model`) can answer follow-ups grounded solely in the report context. **Sessions are in-memory only and evicted when the SSE connection closes** — chat does not survive a server restart or a dropped Stream B connection.

### Reliability & observability conventions

- **Retries:** `dispatcher._run_reviewer_with_timeout` retries once on `api_error`/`schema_error`, and **timeout is retried once too** (PRD 4) — worst case is 2x `reviewer_timeout_seconds` per category, which is fine since reviewers run in parallel and the critical path is the slowest category, not the sum. The retry after a *timeout* runs at `settings.reviewer_fallback_effort` (default `low`) via `reviewer.review(inp, effort=...)`, because repeating an identical call that just timed out almost always times out again; a success on that path is stamped `<model>-fallback-<effort>` on `reviewer_backend` and noted in `error_detail`. Normal calls use `settings.reviewer_effort` (critique reviewers) and `settings.context_reviewer_effort` (the gate), both default `medium`. A category that fails both attempts becomes an `UnavailableCategory` in the report rather than failing the whole review; the review only fails if *all* reviewers fail.
- **Reviewer contract:** the dispatcher only sees the `Protocol`s in `app/reviewers/interface.py`. Reviewers never raise for expected failures — they return a `ReviewerResult` with a `ReviewerStatus`. Tests exercise this contract by constructing `ReviewerResult` objects directly rather than through a stub reviewer implementation.
- **prompt_hash:** every LLM call records `sha256(system_prompt)[:12]` (`_prompt_version.py`). This pins the *exact* prompt behind any logged result — a shared-footer edit changes all seven hashes without touching their files, which a git SHA alone wouldn't localize. Preserve this when editing prompts.
- **Persistence:** each phase writes to Postgres via thin repos in `app/db/repos/` (`submissions`, `context_log`, `critique_log`, `reviewer_log`, `chat_log`). The schema is the single source of truth in `app/db/schema.sql` — additive migrations go at the bottom as `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`. Use `mcp__plugin_woz_code__Sql` to introspect a live DB rather than reading the `.sql` by hand.
- **app_version:** `app/version.py` resolves the running git SHA (prefers `GIT_SHA` env, falls back to `git rev-parse`) and stamps it on every submission.

### Working in this codebase

- Models are Pydantic and centralized: `app/models/input.py` (submission/attachment + Gate 1 limits) and `app/models/output.py` (findings, reviewer results, enums, assembled report). Enum values here must stay in sync with the enum types in `schema.sql`.
- To add or change a reviewer's behavior, you almost always only touch its system prompt (scope, severity calibration, not-fixable rule) — the plumbing lives in the base class.
- The code is heavily annotated with `PRD N` markers; consult the matching spec in `refs/circuit-prds/` before changing gating rules, severity/verdict logic, or reviewer scope.
- `scripts/team/*.sh` are invoked directly (e.g. `scripts/team/post-issue-output.sh`) by `eng-cycle.yml` and `adv-tests.yml`, so they must be committed with the executable bit set (mode `100755`). This has broken the engineer-cycle GHA more than once when a script got re-added/edited and lost its exec bit — if a workflow fails with "Permission denied" on one of these scripts, check `git ls-files -s scripts/team/<script>.sh` and fix with `git update-index --chmod=+x scripts/team/<script>.sh` before digging further.

## PRD reference (`refs/circuit-prds`)

`refs/circuit-prds` is a **git submodule** of [`Powered-Analysis/circuit-prds`](https://github.com/Powered-Analysis/circuit-prds) — the documentation-only repo holding this app's PRDs and specs (see its own `CLAUDE.md` for its structure). Treat it as **read-only reference context**, not a place to make edits from this repo:

- If it's empty after a fresh clone, run `git submodule update --init --recursive`.
- Its SHA is kept current automatically — whenever `circuit-prds/main` moves, its `notify-circuit.yml` pings `.github/workflows/sync-prds-submodule.yml` in this repo, which bumps the pin and commits to `main`. Don't hand-edit `refs/circuit-prds`'s pinned commit; let the workflow (or `git submodule update --remote refs/circuit-prds`) do it.
- When a PRD needs changing, make that change in the `circuit-prds` repo itself, not here.
