# `backend/tests` — conventions

The suite is written **spec-first**: tests derive their expectations from the PRDs in
`refs/circuit-prds/` and the governing issue, independently of the implementation, and
falsify (assert what would break if the requirement were violated). See
`docs/team/sdet.md` for the authoring loop.

## Running

```bash
uv run pytest                 # full suite (config in pyproject.toml [tool.pytest.ini_options])
uv run pytest -m discrepancy  # the OPEN spec-vs-code register (all xfail today)
uv run pytest -m "not db"     # skip the real-Postgres tests (fast, no DB needed)
uv run pytest --cov=app --cov-report=term-missing   # coverage (published by CI)
```

`addopts` carries `-ra` (every non-pass outcome prints its reason), `--strict-markers`
and `--strict-config` (an unregistered marker or typo'd ini key is an error, not a
silent no-op), a 60s per-test `timeout`, and `filterwarnings=error` (a new warning fails
the suite; the one allowed exception is Starlette's `TestClient`/httpx deprecation).

## Markers

- **`db`** — needs a real Postgres. `conftest.pool_or_skip()` **fails** (not skips) when
  `DATABASE_URL` is set, so the `circuit-ci`-backed gate (`backend-tests.yml`, issue #70)
  can't go green by skipping; with no `DATABASE_URL` (local dev) these skip. The
  schema-migration guards instead need a local superuser Postgres via `sudo` and can't
  run against managed `circuit-ci`.
- **`discrepancy`** — pins an OPEN spec-vs-code divergence (see below).
- **`tooling`** — exercises operator/CLI tooling, not a product surface; a single smoke
  check only.

## The discrepancy protocol (mechanical form)

When the code diverges from the spec and the SDET can't weaken the test to match, the
divergence is pinned as a **self-clearing** test rather than left in an issue:

```python
@pytest.mark.discrepancy
@pytest.mark.xfail(strict=True, reason="OPEN (<spec> + <issue/PR/CPO decision>): <what & why>. "
                                        "Engineer: <the fix>. Then this xpasses.")
def test_asserts_the_DESIRED_behavior():
    ...
```

It asserts the **resolved/desired** behavior, so it fails today and, because `strict=True`,
**turns red the moment the engineer's fix lands** (xpass under strict = failure) — which
forces whoever lands the fix to delete the pin (and, where useful, replace it with a plain
passing test). `pytest -m discrepancy -ra` is the live register; `tests/test_open_discrepancies.py`
collects the divergences that have no other natural home. This is deliberately visible in
CI, unlike a divergence recorded only in a GitHub issue.

## Style

- **Async:** `asyncio_mode=auto`, so a bare `async def test_...` is enough — the
  `@pytest.mark.asyncio` decorator is redundant. Prefer the bare form for new tests.
- **Mocking boundary:** mock at the call boundary the dispatcher/reviewer actually crosses
  (`messages.create`, a repo function), not deeper. Prefer `patch.object(module, "name", ...)`
  for a module-level seam and `monkeypatch.setenv` for env; avoid patching private (`_name`)
  internals where a public seam exists — file for an injection seam instead.
- **Naming:** every test reads as a behavior claim, ideally naming the falsified
  alternative (`test_..._does_not_...`, `test_..._still_...`).
- **Assert behavior, not copy/position:** pin user-facing strings to the PRD literal (not
  the implementation's own constant), parse SSE/JSON by key (not substring), and bind DB
  writes by column name (not positional `params[8]`).
- **Living-document rule:** a governing-spec quote in a module docstring is valuable and
  stays (keep it short). Run-by-run provenance — "originally filed as #N, resolved by PR
  #M, this test was revised" — belongs in the PR body, not the file.
