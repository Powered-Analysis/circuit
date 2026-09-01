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


def wif_configured() -> bool:
    """True when WIF is the active auth mode: no static key set, and all four
    federation env vars present. ANTHROPIC_API_KEY outranks WIF in the SDK's
    credential precedence, so a static key always wins when both are present."""
    return not settings.anthropic_api_key and all(
        os.environ.get(name) for name in _WIF_ENV_VARS
    )


def build_anthropic_client() -> anthropic.AsyncAnthropic:
    """Build the AsyncAnthropic client for the active auth mode."""
    if wif_configured():
        # No api_key=, or it would shadow federation.
        return anthropic.AsyncAnthropic()
    return anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
