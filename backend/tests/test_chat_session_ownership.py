"""
Chat-session ownership on Stream B (PRD 1 privacy stance / PRD 4b) -- an OPEN
P0 discrepancy the V&V audit verified directly in code.

All three Stream B routes (stream, messages, reset) check only that *some* user
is signed in (require_user); none checks that the caller OWNS the session.
session_id == request_id, and the stored/shared report HTML embeds the
request_id, so under open signup any authenticated share-link viewer can attach
to, message, or reset the owner's live chat. SessionState carries no owner today.

Desired (engineer): SessionState records the owner's user_id, and each Stream B
route 404s -- not 403, the same non-confirming privacy stance as the permalink
route -- when the caller is not the owner. Pinned here as xfail(strict) until
that lands, then these become plain passing tests.

The routes are invoked directly with a fabricated non-owner rather than through
TestClient so the GET /stream pin can assert the 404 is raised BEFORE the SSE
generator opens -- TestClient would try to drain the never-ending stream and
hang. A lightweight stand-in state (carrying the owner user_id the fix must add
and check) is placed in the store; the routes only dict-look-it-up.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock, patch

from app.api import sessions as sessions_mod
from app.auth import AuthenticatedUser

_OPEN_P0 = (
    "OPEN P0 (PRD 1 privacy stance / PRD 4b): Stream B routes don't check session "
    "ownership. session_id == request_id, embedded in the shared report HTML, so any "
    "signed-in user can attach to / message / reset the owner's live chat. Engineer: "
    "record the owner user_id on SessionState and 404 a non-owner on stream/messages/"
    "reset (404 not 403, matching the permalink route's non-confirming stance). Then "
    "these xpass. Tracked in #212."
)


def _install_session_owned_by(owner_id) -> str:
    session_id = str(uuid4())
    sessions_mod.session_store._sessions[session_id] = SimpleNamespace(
        session_id=session_id,
        user_id=owner_id,            # the owner field the fix must add + check
        response_queue=asyncio.Queue(),
        reset_chat=lambda: None,
    )
    return session_id


def _non_owner() -> AuthenticatedUser:
    return AuthenticatedUser(user_id=uuid4(), email="share-link-viewer@example.com")


@pytest.mark.discrepancy
@pytest.mark.xfail(strict=True, reason=_OPEN_P0)
@pytest.mark.asyncio
async def test_chat_stream_404s_for_a_non_owner():
    session_id = _install_session_owned_by(uuid4())
    try:
        with pytest.raises(HTTPException) as exc:
            await sessions_mod.chat_stream(session_id, user=_non_owner())
        assert exc.value.status_code == 404
    finally:
        sessions_mod.session_store.evict(session_id)


@pytest.mark.discrepancy
@pytest.mark.xfail(strict=True, reason=_OPEN_P0)
@pytest.mark.asyncio
async def test_send_message_404s_for_a_non_owner():
    session_id = _install_session_owned_by(uuid4())
    raised = None
    try:
        with patch.object(sessions_mod, "process_message", AsyncMock()):
            try:
                await sessions_mod.send_message(
                    session_id, sessions_mod.MessageBody(content="hi"), user=_non_owner()
                )
            except HTTPException as exc:
                raised = exc
            await asyncio.sleep(0)  # drain the fire-and-forget task the unfixed route creates
    finally:
        sessions_mod.session_store.evict(session_id)
    assert raised is not None and raised.status_code == 404


@pytest.mark.discrepancy
@pytest.mark.xfail(strict=True, reason=_OPEN_P0)
@pytest.mark.asyncio
async def test_reset_session_404s_for_a_non_owner():
    session_id = _install_session_owned_by(uuid4())
    try:
        with pytest.raises(HTTPException) as exc:
            await sessions_mod.reset_session(session_id, user=_non_owner())
        assert exc.value.status_code == 404
    finally:
        sessions_mod.session_store.evict(session_id)
