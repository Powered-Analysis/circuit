"""Anthropic client construction — one place that decides the auth mode.

Two supported modes (see docs/engineering/deploy-runbook.md):

* Static key — local dev, and any deploy that sets ANTHROPIC_API_KEY. The key is
  passed explicitly, exactly as every call site did before this module existed.
* Workload Identity Federation (WIF) — no static key, plus the four federation
  env vars the SDK auto-detects. The client is built with NO arguments so the SDK
  picks up federation. Passing api_key= here — even an empty string — would
  outrank and silently shadow WIF, so we must not.
"""
from __future__ import annotations

import os

import anthropic

from app.config import settings

# The env vars the Anthropic SDK requires to auto-detect Workload Identity
# Federation. All four must be present for the SDK to select the WIF credential.
_WIF_ENV_VARS = (
    "ANTHROPIC_FEDERATION_RULE_ID",
    "ANTHROPIC_ORGANIZATION_ID",
    "ANTHROPIC_SERVICE_ACCOUNT_ID",
    "ANTHROPIC_IDENTITY_TOKEN_FILE",
)


class WifConfigError(RuntimeError):
    """Raised when the WIF federation env vars are partially set — neither a
    complete WIF config nor plain static-key mode. See `check_auth_config`."""


def _wif_env_present() -> tuple[str, ...]:
    """Federation env vars that are currently set (non-empty)."""
    return tuple(name for name in _WIF_ENV_VARS if os.environ.get(name))


def wif_configured() -> bool:
    """True when WIF is the active auth mode: no static key set, and all four
    federation env vars present. ANTHROPIC_API_KEY outranks WIF in the SDK's
    credential precedence, so a static key always wins when both are present."""
    return not settings.anthropic_api_key and len(_wif_env_present()) == len(_WIF_ENV_VARS)


def check_auth_config() -> None:
    """Fail fast on a partial WIF config: neither of the two supported modes
    (see docs/engineering/deploy-runbook.md § 2a).

    A static ANTHROPIC_API_KEY always outranks WIF, so a partial federation
    config is harmless — and ignored here — whenever a static key is also
    set. But with no static key, *some* federation vars present and others
    missing is not "static-key mode" (there's no key) and not "WIF mode"
    (the SDK won't auto-detect an incomplete federation config); left
    unchecked, this used to fall through to a static-key client built with
    `api_key=""`, which boots fine and then fails every Anthropic call at
    runtime looking like a generic api_error, not a config error. Raise here
    instead so a config typo is caught immediately and loudly."""
    if settings.anthropic_api_key:
        return
    present = _wif_env_present()
    if present and len(present) != len(_WIF_ENV_VARS):
        missing = sorted(set(_WIF_ENV_VARS) - set(present))
        raise WifConfigError(
            "Incomplete Anthropic WIF configuration: "
            f"{', '.join(missing)} not set, but {', '.join(sorted(present))} "
            "is. Set all four federation env vars for WIF mode, or none of "
            "them (plus ANTHROPIC_API_KEY) for static-key mode — see "
            "docs/engineering/deploy-runbook.md § 2a."
        )


def build_anthropic_client() -> anthropic.AsyncAnthropic:
    """Build the AsyncAnthropic client for the active auth mode."""
    check_auth_config()
    if wif_configured():
        # No api_key=, or it would shadow federation.
        return anthropic.AsyncAnthropic()
    return anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
