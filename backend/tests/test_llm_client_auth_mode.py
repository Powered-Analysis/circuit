"""
Anthropic client auth-mode precedence (`app/llm_client.py`) — falsifying
tests written from spec, independent of the implementation.

This backlog item is tracked at the SDET level via issue #43 (test-debt
backlog), flagged during the advtest/2026-09-13 (PR #202) sweep: "the
module's own docstring states a precise, falsifiable invariant -- a static
`ANTHROPIC_API_KEY` must always outrank Workload Identity Federation, and
passing `api_key=` (even `""`) to the SDK client would silently shadow WIF,
so `build_anthropic_client()` must omit `api_key=` entirely when WIF is
configured rather than passing an empty string." No governing feature PR/
issue closes this directly -- `llm_client.py` predates the SDET loop's
per-PR cadence; expected behavior is derived from the module's own docstring
plus the governing spec below.

Governing spec: refs/circuit-prds/v1/technical_architecture_spec.md (line
456): "A set `ANTHROPIC_API_KEY` -- even an empty string -- outranks
federation in the SDK's credential precedence, so it must be left unset in
WIF mode." and (line 457): WIF is "[c]onfigured via the four federation env
vars the SDK auto-detects -- `ANTHROPIC_FEDERATION_RULE_ID`,
`ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`,
`ANTHROPIC_IDENTITY_TOKEN_FILE`". Same rules restated operationally in
`docs/engineering/deploy-runbook.md` § 2a ("Do NOT set `ANTHROPIC_API_KEY`
in this mode... even an empty string... outranks federation").

Public interfaces exercised: `app.llm_client.wif_configured()` (bool) and
`app.llm_client.build_anthropic_client()` (constructs `anthropic.AsyncAnthropic`).

`anthropic.AsyncAnthropic()` itself reads `os.environ["ANTHROPIC_API_KEY"]`
directly when no `api_key=` kwarg is passed -- a real-SDK-construction test
would be at the mercy of whatever happens to be in the ambient environment,
not this codebase's decision logic. So `anthropic.AsyncAnthropic` is mocked
at construction (one level earlier than the `messages.create` boundary the
critique/context reviewer tests use, but the same principle: verify what
*this code* decides to pass, not the SDK's own subsequent behavior).
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app import llm_client


@pytest.fixture(autouse=True)
def clean_wif_env(monkeypatch):
    """Isolate every test from whatever WIF env vars happen to be ambient."""
    for name in llm_client._WIF_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def _set_wif_env(monkeypatch, present=llm_client._WIF_ENV_VARS, missing=()):
    for name in present:
        monkeypatch.setenv(name, f"fake-{name.lower()}")
    for name in missing:
        monkeypatch.delenv(name, raising=False)


# ── wif_configured() ─────────────────────────────────────────────────────────


def test_wif_configured_true_when_static_key_empty_and_all_four_vars_present(monkeypatch):
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch)
    assert llm_client.wif_configured() is True


def test_wif_configured_false_when_static_key_set_even_with_all_vars_present(monkeypatch):
    """Tech spec line 456: a set ANTHROPIC_API_KEY always outranks federation."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "sk-ant-static-key")
    _set_wif_env(monkeypatch)
    assert llm_client.wif_configured() is False


def test_wif_configured_false_when_no_static_key_and_no_wif_env(monkeypatch):
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    assert llm_client.wif_configured() is False


@pytest.mark.parametrize("missing_var", llm_client._WIF_ENV_VARS)
def test_wif_configured_false_when_any_single_env_var_missing(monkeypatch, missing_var):
    """All four federation vars are required -- falsifies a possible `any()`-
    for-`all()` mix-up by dropping exactly one var at a time."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch, missing=(missing_var,))
    assert llm_client.wif_configured() is False


def test_wif_configured_false_when_env_var_present_but_empty_string(monkeypatch):
    """An env var set to `""` must count as absent, not present -- the same
    falsy-string trap the module's own docstring warns about for the static
    key, applied to the federation vars themselves."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_IDENTITY_TOKEN_FILE", "")
    assert llm_client.wif_configured() is False


# ── build_anthropic_client() ─────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _fresh_client_cache():
    """build_anthropic_client() memoises one client per process (circuit#252);
    each test here starts from an empty cache so the constructor assertions
    below see exactly the call their auth-mode setup provokes."""
    llm_client.reset_anthropic_client()
    yield
    llm_client.reset_anthropic_client()


def test_build_anthropic_client_returns_one_shared_instance_per_process(monkeypatch):
    """circuit#252: in WIF mode the SDK's federation token cache lives on the
    client instance and Anthropic rejects a re-presented Fly identity token,
    so a client per reviewer per request meant seven of every eight token
    exchanges failed with 401. Repeat calls must hand back the same client so
    the process exchanges once per token window."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch)

    with patch.object(llm_client.anthropic, "AsyncAnthropic", MagicMock()) as mock_ctor:
        first = llm_client.build_anthropic_client()
        second = llm_client.build_anthropic_client()

    assert first is second
    mock_ctor.assert_called_once_with()


def test_build_anthropic_client_omits_api_key_kwarg_entirely_when_wif_configured(monkeypatch):
    """The exact hazard the docstring names: passing api_key= at all -- even
    None or "" -- would outrank/shadow WIF in the SDK's own precedence, so
    the WIF branch must call the constructor with zero arguments."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch)

    with patch.object(llm_client.anthropic, "AsyncAnthropic", MagicMock()) as mock_ctor:
        llm_client.build_anthropic_client()

    mock_ctor.assert_called_once_with()
    assert mock_ctor.call_args.kwargs == {}
    assert "api_key" not in mock_ctor.call_args.kwargs


def test_build_anthropic_client_passes_static_key_when_wif_not_configured(monkeypatch):
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "sk-ant-static-key")
    _set_wif_env(monkeypatch)

    with patch.object(llm_client.anthropic, "AsyncAnthropic", MagicMock()) as mock_ctor:
        llm_client.build_anthropic_client()

    mock_ctor.assert_called_once_with(api_key="sk-ant-static-key")


# ── check_auth_config() ──────────────────────────────────────────────────────
#
# Issue #220, decided by Nicky (CPO, 2026-09-13, Option A): "Incomplete/partial
# WIF configuration must raise at startup (or at client-build) with a clear
# auth-misconfiguration message, rather than silently returning a client with
# `api_key=''` that then fails every reviewer call at runtime looking like a
# generic `api_error`." Implemented in PR #232 as `WifConfigError` +
# `check_auth_config()`. This supersedes the pre-decision test that pinned the
# old silent-fallthrough (Option B) behavior, deleted in PR #228 pending the
# decision above.


@pytest.mark.parametrize("present_count", [1, 2, 3])
def test_check_auth_config_raises_when_wif_env_is_partially_set(monkeypatch, present_count):
    """1-of-4, 2-of-4, and 3-of-4 federation vars present (no static key) is
    neither complete WIF mode nor static-key mode -- the third, unintended
    state issue #220 exists to catch."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    present = llm_client._WIF_ENV_VARS[:present_count]
    missing = llm_client._WIF_ENV_VARS[present_count:]
    _set_wif_env(monkeypatch, present=present, missing=missing)

    with pytest.raises(llm_client.WifConfigError):
        llm_client.check_auth_config()


@pytest.mark.parametrize("missing_var", llm_client._WIF_ENV_VARS)
def test_check_auth_config_error_names_the_missing_var(monkeypatch, missing_var):
    """The raised message must name the actual missing var(s) so a config typo
    is diagnosable from the error alone, per issue #220's decision comment."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    present = tuple(v for v in llm_client._WIF_ENV_VARS if v != missing_var)
    _set_wif_env(monkeypatch, present=present, missing=(missing_var,))

    with pytest.raises(llm_client.WifConfigError, match=missing_var):
        llm_client.check_auth_config()


def test_check_auth_config_does_not_raise_when_no_wif_env_and_no_static_key(monkeypatch):
    """0-of-4 is plain "neither mode configured yet" (e.g. a fresh local
    checkout), not a partial/typo'd config -- must not raise."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    llm_client.check_auth_config()


def test_check_auth_config_does_not_raise_when_all_four_wif_vars_present(monkeypatch):
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch)
    llm_client.check_auth_config()


def test_check_auth_config_does_not_raise_when_static_key_set_despite_partial_wif_env(monkeypatch):
    """A static key always outranks WIF (test_wif_configured_false_when_static_key_set_...
    above), so leftover partial federation env from a half-migrated deploy is
    harmless whenever a static key is also configured -- check_auth_config's
    own short-circuit on `settings.anthropic_api_key`."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "sk-ant-static-key")
    _set_wif_env(monkeypatch, present=llm_client._WIF_ENV_VARS[:2], missing=llm_client._WIF_ENV_VARS[2:])
    llm_client.check_auth_config()


def test_build_anthropic_client_raises_before_constructing_client_when_wif_incomplete(monkeypatch):
    """check_auth_config() must run before the SDK constructor -- a partial
    config must never reach `AsyncAnthropic(api_key="")` and boot into the
    silently-broken runtime mode issue #220 exists to prevent."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch, present=llm_client._WIF_ENV_VARS[:2], missing=llm_client._WIF_ENV_VARS[2:])

    with patch.object(llm_client.anthropic, "AsyncAnthropic", MagicMock()) as mock_ctor:
        with pytest.raises(llm_client.WifConfigError):
            llm_client.build_anthropic_client()

    mock_ctor.assert_not_called()


# ── app.main lifespan fail-fast integration ─────────────────────────────────


@pytest.mark.asyncio
async def test_lifespan_raises_before_warming_db_pool_when_wif_incomplete(monkeypatch):
    """Issue #220 / PR #232: `main.py`'s lifespan must fail at process startup,
    before any other startup work, so a misconfigured deploy never serves a
    single request. Confirmed by asserting the DB pool is never warmed when
    the fail-fast fires -- mocking `get_pool`/`close_pool` at the boundary
    `test_app_info_log_startup.py` already establishes for this same
    `lifespan` context manager."""
    from unittest.mock import AsyncMock

    from app import main as main_mod

    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch, present=llm_client._WIF_ENV_VARS[:1], missing=llm_client._WIF_ENV_VARS[1:])

    with patch.object(main_mod, "get_pool", AsyncMock()) as mock_get_pool, \
         patch.object(main_mod, "close_pool", AsyncMock()):
        with pytest.raises(llm_client.WifConfigError):
            async with main_mod.lifespan(main_mod.app):
                pass

    mock_get_pool.assert_not_called()


