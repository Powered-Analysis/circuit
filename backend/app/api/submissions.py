"""POST /api/submissions — SSE Stream A."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, UploadFile, File
from fastapi.responses import StreamingResponse

from app.auth import AuthenticatedUser, require_user
from app.db.connection import get_pool
from app.dispatcher.dispatcher import dispatch
from app.models.input import RawAttachment, RawSubmissionInput, ACCEPTED_FIGURE_MIME_TYPES

router = APIRouter()


@router.post("/api/submissions")
async def submit(
    request: Request,
    text: str | None = Form(None),
    files: list[UploadFile] = File(default=[]),
    user: AuthenticatedUser = Depends(require_user),
):
    attachments: list[RawAttachment] = []
    for i, f in enumerate(files):
        content = await f.read()
        mime = f.content_type or "application/octet-stream"
        att_type = "figure" if mime in ACCEPTED_FIGURE_MIME_TYPES else "report"
        attachments.append(RawAttachment(
            content_bytes=content,
            mime_type=mime,
            filename=f.filename or f"file_{i}",
            attachment_type=att_type,
            size_bytes=len(content),
        ))

    inp = RawSubmissionInput(pasted_text=text or None, attachments=attachments)
    inp.user_id = user.user_id
    pool = await get_pool()

    async def event_stream():
        async for chunk in dispatch(inp, pool):
            yield chunk

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
