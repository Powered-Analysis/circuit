"""Authentication + access control for both SSE surfaces (PRD 1).

Token verification delegates to Supabase's Auth API rather than hand-rolling
JWT crypto — see PRD 1 / technical_architecture_spec.md "Auth and Access".
"""
from __future__ import annotations

import logging
from typing import Mapping
from uuid import UUID

import httpx
from fastapi import HTTPException, Request
from pydantic import BaseModel

from app.config import settings
from app.db.connection import get_pool
from app.db.repos import authorized_users

logger = logging.getLogger(__name__)

# Fixed synthetic user for AUTH_DEV_BYPASS=true — lets local dev exercise the
# denylist / revoked-access path without a real Supabase project.
DEV_USER_ID = UUID("00000000-0000-0000-0000-000000000001")
DEV_USER_EMAIL = "dev-local@circuit.invalid"

_INVALID_SESSION_MESSAGE = "Your session has expired or is invalid. Please sign in again."
_DEACTIVATED_MESSAGE = "Your access has been revoked. Please contact support@getcircuit.app."
_UNAVAILABLE_MESSAGE = "Authentication is temporarily unavailable. Please try again in a moment."

# One process-wide client for the Supabase Auth round-trip every authenticated
# request makes. A client-per-request re-did a TLS handshake to Supabase on
# every API call — CPU work on the single shared core that capped the
# authenticated-request rate at ~28/s in the 2026-09-16 pre-launch load test.
# Keep-alive connections remove the handshake from the per-request path.
_auth_client: httpx.AsyncClient | None = None


def _get_auth_client() -> httpx.AsyncClient:
    global _auth_client
    if _auth_client is None:
        _auth_client = httpx.AsyncClient(
            timeout=10.0,
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        )
    return _auth_client


class AuthenticatedUser(BaseModel):
    user_id: UUID
    email: str


def extract_bearer_token(
    authorization: str | None,
    query_params: Mapping[str, str] | None = None,
) -> str | None:
    """Header first, then the `access_token` query param.

    The query-param path exists solely for `GET /api/sessions/{id}/stream`,
    which browsers open with native EventSource — it cannot set custom
    headers, so the token has nowhere else to travel.
    """
    if authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() == "bearer" and value:
            return value
    if query_params:
        token = query_params.get("access_token")
        if token:
            return token
    return None


async def verify_supabase_token(token: str) -> AuthenticatedUser:
    try:
        resp = await _get_auth_client().get(
            f"{settings.supabase_url}/auth/v1/user",
            headers={
                "Authorization": f"Bearer {token}",
                "apikey": settings.supabase_publishable_key,
            },
        )
    except httpx.HTTPError as exc:
        # Fail closed, but leave an operator a signal to tell "auth service down"
        # from "bad token" apart. The token rides an Authorization header, not
        # the URL, so it is not present in this exception.
        logger.warning("Supabase token verification unreachable: %s", exc)
        raise HTTPException(status_code=503, detail=_UNAVAILABLE_MESSAGE)

    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail=_INVALID_SESSION_MESSAGE)

    try:
        data = resp.json()
        return AuthenticatedUser(user_id=data["id"], email=data["email"])
    except (ValueError, KeyError):
        raise HTTPException(status_code=401, detail=_INVALID_SESSION_MESSAGE)


async def require_user(request: Request) -> AuthenticatedUser:
    if settings.auth_dev_bypass:
        user = AuthenticatedUser(user_id=DEV_USER_ID, email=DEV_USER_EMAIL)
    else:
        token = extract_bearer_token(
            request.headers.get("authorization"), request.query_params
        )
        if token is None:
            raise HTTPException(status_code=401, detail=_INVALID_SESSION_MESSAGE)
        user = await verify_supabase_token(token)

    pool = await get_pool()
    is_active = await authorized_users.check_active(pool, user.email)
    if not is_active:
        raise HTTPException(status_code=403, detail=_DEACTIVATED_MESSAGE)

    return user
