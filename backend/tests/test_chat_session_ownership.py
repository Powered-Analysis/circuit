"""
Chat-session ownership on Stream B (PRD 1 privacy stance / PRD 4b) -- a P0
discrepancy the V&V audit verified directly in code (issue #212), fixed on
`main`: `SessionState` now records the owner's `user_id`, and each Stream B
route 404s -- not 403, the same non-confirming privacy stance as the
permalink route -- when the caller is not the owner.

Before the fix, all three Stream B routes (stream, messages, reset) checked
only that *some* user was signed in (require_user); none checked that the
caller OWNED the session. session_id == request_id, and the stored/shared
report HTML embeds the request_id, so under open signup any authenticated
share-link viewer could attach to, message, or reset the owner's live chat.

The routes are invoked directly with a fabricated non-owner rather than through
TestClient so the GET /stream test can assert the 404 is raised BEFORE the SSE
generator opens -- TestClient would try to drain the never-ending stream and
hang. A lightweight stand-in state (carrying the owner user_id the route
checks) is placed in the store; the routes only dict-look-it-up.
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


@pytest.mark.asyncio
async def test_chat_stream_404s_for_a_non_owner():
    session_id = _install_session_owned_by(uuid4())
    try:
        with pytest.raises(HTTPException) as exc:
            await sessions_mod.chat_stream(session_id, user=_non_owner())
        assert exc.value.status_code == 404
    finally:
        sessions_mod.session_store.evict(session_id)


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


@pytest.mark.asyncio
async def test_reset_session_404s_for_a_non_owner():
    session_id = _install_session_owned_by(uuid4())
    try:
        with pytest.raises(HTTPException) as exc:
            await sessions_mod.reset_session(session_id, user=_non_owner())
        assert exc.value.status_code == 404
    finally:
        sessions_mod.session_store.evict(session_id)
