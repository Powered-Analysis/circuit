"""Fly.io OIDC identity-token refresher for Anthropic Workload Identity Federation.

On Fly the IdP JWT is not ambient the way a Kubernetes projected token is: the app
mints it on demand over the Machine's `/.fly/api` unix socket and writes it to the
file the Anthropic SDK reads (`ANTHROPIC_IDENTITY_TOKEN_FILE`). WIF treats identity
tokens as single-use — a re-presented `jti` is rejected as `jti_reused` — so the
file must always hold a freshly minted JWT, rotated ahead of the SDK's own refresh
schedule. This runs only in WIF mode on Fly; in local dev / static-key mode, and on
any host without the Fly socket, it is a no-op.
"""
from __future__ import annotations

import asyncio
import logging
import os

import httpx

from app.config import settings
from app.llm_client import wif_configured

logger = logging.getLogger(__name__)

# Fly Machine API unix socket and the OIDC token endpoint served on it.
_SOCKET = "/.fly/api"
_TOKEN_URL = "http://localhost/v1/tokens/oidc"

# Re-mint well inside the Fly JWT's ~15-minute life and comfortably ahead of the
# SDK's own token refresh (which re-reads the file), so the file always holds a
# fresh, never-exchanged JWT. Kept short enough that a single failed mint still
# leaves the previously written token valid until the next attempt.
_REFRESH_SECONDS = 300


async def _mint(aud: str) -> str:
    """Mint a fresh Fly OIDC JWT for the given audience. Returns the raw JWT."""
    transport = httpx.AsyncHTTPTransport(uds=_SOCKET)
    async with httpx.AsyncClient(transport=transport) as client:
        resp = await client.post(_TOKEN_URL, json={"aud": aud}, timeout=10.0)
        resp.raise_for_status()
        return resp.text.strip()


def _write_token(path: str, token: str) -> None:
    """Atomically write the token so the SDK never reads a half-written file."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(token)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


async def _refresh_loop(path: str, aud: str, interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            _write_token(path, await _mint(aud))
        except Exception:
            logger.exception("Fly OIDC token refresh failed; retrying next cycle")


async def start() -> asyncio.Task | None:
    """Start the refresher if WIF is configured on a Fly Machine; else no-op.

    Mints an initial token synchronously so the first Anthropic call has one, then
    returns a background task the caller cancels on shutdown."""
    if not wif_configured():
        logger.info(
            "Anthropic WIF not configured; Fly OIDC refresher not started "
            "(static-key mode)"
        )
        return None
    if not os.path.exists(_SOCKET):
        logger.warning(
            "Anthropic WIF is configured but Fly socket %s is absent; "
            "Fly OIDC refresher not started",
            _SOCKET,
        )
        return None

    token_file = os.environ["ANTHROPIC_IDENTITY_TOKEN_FILE"]
    aud = settings.fly_oidc_audience
    try:
        _write_token(token_file, await _mint(aud))
        logger.info("Minted initial Fly OIDC identity token to %s", token_file)
    except Exception:
        logger.exception("Initial Fly OIDC mint failed; refresher loop will retry")
    return asyncio.create_task(_refresh_loop(token_file, aud, _REFRESH_SECONDS))
