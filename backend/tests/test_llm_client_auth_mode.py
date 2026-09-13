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


def test_build_anthropic_client_falls_through_to_static_key_branch_when_wif_incomplete(monkeypatch):
    """Regression pin for current fallback behavior (not one of the two named
    modes): with no static key and an incomplete WIF env, wif_configured() is
    False, so build_anthropic_client() still takes the static-key branch --
    explicitly passing the empty string rather than raising or guessing."""
    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    _set_wif_env(monkeypatch, missing=("ANTHROPIC_ORGANIZATION_ID",))

    with patch.object(llm_client.anthropic, "AsyncAnthropic", MagicMock()) as mock_ctor:
        llm_client.build_anthropic_client()

    mock_ctor.assert_called_once_with(api_key="")
