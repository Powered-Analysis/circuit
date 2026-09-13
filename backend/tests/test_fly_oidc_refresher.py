"""
`app/fly_oidc.py` -- the in-app Fly OIDC identity-token refresher for
Anthropic Workload Identity Federation -- falsifying tests written from
spec, independent of the implementation.

This backlog item is tracked at the SDET level via issue #43 (test-debt
backlog), flagged during the advtest/2026-09-13 (PR #208) sweep note ("Next
run without a new merge should continue re-sweeping backend/app/ for a
fresh gap"). No governing feature PR/issue closes this module directly --
like `llm_client.py` and `storage.py` before it, `fly_oidc.py` predates the
SDET loop's per-PR cadence. `test_app_info_log_startup.py` only exercises
the module's "WIF not configured" no-op branch, reached incidentally
through `app.main.lifespan`; every other branch and helper here (the Fly-
socket-absent guard, the successful/failed initial mint, the write-then-
schedule contract, and the refresh loop's own retry-without-crashing
behavior) has zero direct coverage anywhere in the suite before this file.

Governing spec: refs/circuit-prds/v1/technical_architecture_spec.md (line
457): "the app mints short-lived Fly OIDC JWTs at runtime (in-app
refresher, `app/fly_oidc.py`, over the Machine's `/.fly/api` socket) and
the Anthropic SDK exchanges them for minutes-long API tokens." Restated
operationally in `docs/engineering/deploy-runbook.md` (lines 143-146): "the
app keeps the Fly OIDC token file fresh from an in-app background task
(`app/fly_oidc.py`) that mints a new JWT every few minutes over the
Machine's `/.fly/api` socket -- WIF treats each identity token as
single-use, so it must always be a fresh one." Startup logs are named
explicitly (deploy-runbook.md:250-252): "whether the Fly OIDC refresher
started (`Minted initial Fly OIDC identity token...`) or no-op'd
(`Anthropic WIF not configured...` / `Fly socket ... absent`)" -- the three
`start()` branches this file exercises directly.

The module's own docstring states two further falsifiable invariants this
file pins: the refresher runs "only in WIF mode on Fly; ... any host
without the Fly socket, it is a no-op", and `_write_token` "must always
hold a freshly minted JWT" written atomically "so the SDK never reads a
half-written file" -- hence the temp-file-then-`os.replace` pattern and the
0o600 permission.

Public interfaces exercised: `app.fly_oidc.start()` (the only symbol any
caller outside this module uses -- `app/main.py`'s lifespan), plus the
private helpers `_mint`, `_write_token`, `_refresh_loop` it composes,
consistent with this suite's existing convention of testing a module's
private helpers directly when they carry the actual falsifiable logic
(e.g. `storage.py::_delete_object`, `storage.py::_safe_filename`).

Mocked at the `httpx.AsyncClient` boundary for `_mint` (the same convention
`test_storage_supabase_uploads.py` and `test_auth_access_control.py`
established), and at the `_mint`/`_write_token`/`_refresh_loop` boundary for
`start()` itself, so each test isolates the one behavior it names rather
than re-deriving the others.
"""
from __future__ import annotations

import asyncio
import logging
import os
import stat

import pytest

from app import fly_oidc as fly_oidc_mod


class _StopLoop(Exception):
    """Sentinel used to escape `_refresh_loop`'s `while True` after a fixed
    number of iterations -- raised from the mocked `asyncio.sleep`, which sits
    outside the loop's own try/except, so it always propagates rather than
    being swallowed as a mint/write failure would be."""


# ── start(): the WIF-not-configured no-op branch ────────────────────────────


async def test_start_returns_none_when_wif_not_configured(monkeypatch):
    monkeypatch.setattr(fly_oidc_mod, "wif_configured", lambda: False)
    socket_checks: list[str] = []
    monkeypatch.setattr(
        fly_oidc_mod.os.path, "exists", lambda p: socket_checks.append(p) or False
    )

    result = await fly_oidc_mod.start()

    assert result is None
    assert socket_checks == [], "the socket check must never run before the WIF gate"


# ── start(): the Fly-socket-absent no-op branch ─────────────────────────────


async def test_start_returns_none_when_fly_socket_absent(monkeypatch):
    real_exists = os.path.exists
    monkeypatch.setattr(fly_oidc_mod, "wif_configured", lambda: True)
    monkeypatch.setattr(
        fly_oidc_mod.os.path,
        "exists",
        lambda p: False if p == fly_oidc_mod._SOCKET else real_exists(p),
    )

    async def _explode(aud):
        raise AssertionError("_mint must not run when the Fly socket is absent")

    monkeypatch.setattr(fly_oidc_mod, "_mint", _explode)

    result = await fly_oidc_mod.start()

    assert result is None


# ── start(): the successful mint-then-schedule path ─────────────────────────


async def test_start_writes_initial_token_and_schedules_refresh_task(monkeypatch, tmp_path):
    real_exists = os.path.exists
    monkeypatch.setattr(fly_oidc_mod, "wif_configured", lambda: True)
    monkeypatch.setattr(
        fly_oidc_mod.os.path,
        "exists",
        lambda p: True if p == fly_oidc_mod._SOCKET else real_exists(p),
    )
    token_file = tmp_path / "identity.jwt"
    monkeypatch.setenv("ANTHROPIC_IDENTITY_TOKEN_FILE", str(token_file))
    monkeypatch.setattr(fly_oidc_mod.settings, "fly_oidc_audience", "https://api.anthropic.com")

    mint_calls = []

    async def fake_mint(aud):
        mint_calls.append(aud)
        return "fresh-jwt-token"

    monkeypatch.setattr(fly_oidc_mod, "_mint", fake_mint)

    refresh_calls = []

    async def fake_refresh_loop(path, aud, interval):
        refresh_calls.append((path, aud, interval))

    monkeypatch.setattr(fly_oidc_mod, "_refresh_loop", fake_refresh_loop)

    task = await fly_oidc_mod.start()

    assert isinstance(task, asyncio.Task)
    await task

    assert mint_calls == ["https://api.anthropic.com"]
    assert token_file.read_text() == "fresh-jwt-token"
    assert refresh_calls == [
        (str(token_file), "https://api.anthropic.com", fly_oidc_mod._REFRESH_SECONDS)
    ]


async def test_start_still_schedules_refresh_task_when_initial_mint_fails(monkeypatch, tmp_path, caplog):
    """Per the module's own docstring: 'Mints an initial token synchronously
    ... then returns a background task' -- a failed *initial* mint (e.g. the
    Fly socket is momentarily unreachable) must not prevent the recurring
    refresher from being scheduled; the loop is what retries."""
    real_exists = os.path.exists
    monkeypatch.setattr(fly_oidc_mod, "wif_configured", lambda: True)
    monkeypatch.setattr(
        fly_oidc_mod.os.path,
        "exists",
        lambda p: True if p == fly_oidc_mod._SOCKET else real_exists(p),
    )
    token_file = tmp_path / "identity.jwt"
    monkeypatch.setenv("ANTHROPIC_IDENTITY_TOKEN_FILE", str(token_file))

    async def failing_mint(aud):
        raise RuntimeError("socket unreachable")

    monkeypatch.setattr(fly_oidc_mod, "_mint", failing_mint)

    refresh_calls = []

    async def fake_refresh_loop(path, aud, interval):
        refresh_calls.append((path, aud, interval))

    monkeypatch.setattr(fly_oidc_mod, "_refresh_loop", fake_refresh_loop)

    with caplog.at_level(logging.ERROR, logger="app.fly_oidc"):
        task = await fly_oidc_mod.start()

    assert isinstance(task, asyncio.Task)
    await task

    assert refresh_calls, "the refresh loop must still be scheduled after a failed initial mint"
    assert not token_file.exists(), "nothing should be written when the mint itself failed"
    assert any(
        "Initial Fly OIDC mint failed" in r.message and r.levelname == "ERROR"
        for r in caplog.records
    )


# ── _write_token: atomic write + permissions ────────────────────────────────


def test_write_token_writes_content_and_restricts_permissions(tmp_path):
    path = tmp_path / "identity.jwt"

    fly_oidc_mod._write_token(str(path), "the-jwt-value")

    assert path.read_text() == "the-jwt-value"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not (tmp_path / "identity.jwt.tmp").exists()


def test_write_token_overwrites_stale_content_atomically(tmp_path):
    path = tmp_path / "identity.jwt"
    path.write_text("stale-token")

    fly_oidc_mod._write_token(str(path), "new-token")

    assert path.read_text() == "new-token"


# ── _mint: request shape + response handling ────────────────────────────────


class _FakeMintResponse:
    def __init__(self, text: str = "", raise_exc: Exception | None = None):
        self.text = text
        self._raise_exc = raise_exc

    def raise_for_status(self):
        if self._raise_exc is not None:
            raise self._raise_exc


class _FakeMintClient:
    def __init__(self, response=None, recorder=None):
        self._response = response
        self._recorder = recorder

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def post(self, url, **kwargs):
        if self._recorder is not None:
            self._recorder.append((url, kwargs))
        return self._response


def _install_fake_mint_client(monkeypatch, *, response=None, recorder=None):
    monkeypatch.setattr(
        fly_oidc_mod.httpx,
        "AsyncClient",
        lambda transport=None: _FakeMintClient(response=response, recorder=recorder),
    )


async def test_mint_posts_audience_to_token_url_and_strips_response(monkeypatch):
    recorder: list = []
    _install_fake_mint_client(
        monkeypatch, response=_FakeMintResponse(text="  raw-jwt-value\n"), recorder=recorder
    )

    token = await fly_oidc_mod._mint("https://api.anthropic.com")

    assert token == "raw-jwt-value"
    assert len(recorder) == 1
    url, kwargs = recorder[0]
    assert url == fly_oidc_mod._TOKEN_URL
    assert kwargs["json"] == {"aud": "https://api.anthropic.com"}
    assert kwargs["timeout"] == 10.0


async def test_mint_propagates_raise_for_status_failure(monkeypatch):
    _install_fake_mint_client(
        monkeypatch, response=_FakeMintResponse(raise_exc=RuntimeError("token endpoint 500"))
    )

    with pytest.raises(RuntimeError, match="token endpoint 500"):
        await fly_oidc_mod._mint("https://api.anthropic.com")


# ── _refresh_loop: sleeps first, never lets a failure kill the loop ─────────


async def test_refresh_loop_sleeps_before_each_mint_and_writes_result(monkeypatch):
    sleep_calls = []

    async def fake_sleep(seconds):
        sleep_calls.append(seconds)
        if len(sleep_calls) > 1:
            raise _StopLoop()

    monkeypatch.setattr(fly_oidc_mod.asyncio, "sleep", fake_sleep)

    mint_calls = []

    async def fake_mint(aud):
        mint_calls.append(aud)
        return "token-1"

    monkeypatch.setattr(fly_oidc_mod, "_mint", fake_mint)

    write_calls = []
    monkeypatch.setattr(
        fly_oidc_mod, "_write_token", lambda path, token: write_calls.append((path, token))
    )

    with pytest.raises(_StopLoop):
        await fly_oidc_mod._refresh_loop("/tmp/identity.jwt", "aud-value", 300)

    assert sleep_calls == [300, 300]
    assert mint_calls == ["aud-value"]
    assert write_calls == [("/tmp/identity.jwt", "token-1")]


async def test_refresh_loop_swallows_a_failed_mint_and_keeps_looping(monkeypatch):
    """The module's own comment on `_REFRESH_SECONDS` states the contract
    directly: 'a single failed mint still leaves the previously written
    token valid until the next attempt' -- i.e. one bad mint must not crash
    the background task."""
    sleep_calls = []

    async def fake_sleep(seconds):
        sleep_calls.append(seconds)
        if len(sleep_calls) > 2:
            raise _StopLoop()

    monkeypatch.setattr(fly_oidc_mod.asyncio, "sleep", fake_sleep)

    call_count = 0

    async def flaky_mint(aud):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("transient socket failure")
        return "token-2"

    monkeypatch.setattr(fly_oidc_mod, "_mint", flaky_mint)

    write_calls = []
    monkeypatch.setattr(
        fly_oidc_mod, "_write_token", lambda path, token: write_calls.append((path, token))
    )

    with pytest.raises(_StopLoop):
        await fly_oidc_mod._refresh_loop("/tmp/identity.jwt", "aud-value", 300)

    assert len(sleep_calls) == 3, "the loop must survive the first mint failure and reach a 3rd sleep"
    assert write_calls == [("/tmp/identity.jwt", "token-2")], (
        "only the successful second mint should ever reach _write_token"
    )
