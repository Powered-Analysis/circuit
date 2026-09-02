"""
SSE Stream B — chat session.

GET  /api/sessions/{session_id}/stream   — persistent SSE; client opens once after report renders
POST /api/sessions/{session_id}/messages — send a follow-up message; returns 202
"""
from __future__ import annotations

import asyncio
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.auth import AuthenticatedUser, require_user
from app.chat.agent import process_message
from app.dispatcher.session_store import session_store

router = APIRouter()

HEARTBEAT_INTERVAL = 15  # seconds


class MessageBody(BaseModel):
    content: str
    source: Literal["user", "starter"] = "user"


@router.get("/api/sessions/{session_id}/stream")
async def chat_stream(session_id: str, user: AuthenticatedUser = Depends(require_user)):
    state = session_store.get(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found or expired.")

    async def event_stream():
        try:
            while True:
                try:
                    chunk = await asyncio.wait_for(
                        state.response_queue.get(), timeout=HEARTBEAT_INTERVAL
                    )
                    yield chunk
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            # A client disconnect cancels this generator (CancelledError /
            # GeneratorExit); evict here so it fires on that close path while
            # still letting the exception propagate.
            session_store.evict(session_id)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/api/sessions/{session_id}/messages", status_code=202)
async def send_message(
    session_id: str, body: MessageBody, user: AuthenticatedUser = Depends(require_user)
):
    state = session_store.get(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found or expired.")

    # Fire-and-forget — streams response back over the GET stream
    asyncio.create_task(process_message(state, body.content, source=body.source))

    return Response(status_code=202)
