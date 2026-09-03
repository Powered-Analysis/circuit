"""GET /r/{request_id} permalink + GET /api/reports history (PRD 9b / XC-10)."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.auth import AuthenticatedUser, require_user
from app.db.connection import get_pool
from app.db.repos.critique_log import list_user_reports
from app.db.repos.submissions import get_submission_owner
from app.storage import fetch_report_html

router = APIRouter()

_REPORT_NOT_FOUND_MESSAGE = "This report doesn't exist or is no longer available."


class ReportSummary(BaseModel):
    request_id: UUID
    submitted_at: datetime
    verdict: str
    finding_count: int
    highest_severity: str | None
    permalink: str


@router.get("/r/{request_id}")
async def get_report_permalink(request_id: UUID, user: AuthenticatedUser = Depends(require_user)):
    pool = await get_pool()
    owner_id = await get_submission_owner(pool, request_id)
    # 404, not 403, on a mismatch — this endpoint must not confirm to a caller
    # that a request_id belongs to someone else's report (PRD 1 privacy stance).
    if owner_id is None or owner_id != user.user_id:
        raise HTTPException(status_code=404, detail=_REPORT_NOT_FOUND_MESSAGE)

    html = await fetch_report_html(request_id)
    if html is None:
        raise HTTPException(status_code=404, detail=_REPORT_NOT_FOUND_MESSAGE)

    return HTMLResponse(html)


@router.get("/api/reports", response_model=list[ReportSummary])
async def get_report_history(user: AuthenticatedUser = Depends(require_user)) -> list[ReportSummary]:
    pool = await get_pool()
    rows = await list_user_reports(pool, user.user_id)
    return [
        ReportSummary(
            request_id=row["request_id"],
            submitted_at=row["submitted_at"],
            verdict=row["verdict"],
            finding_count=row["finding_count"],
            highest_severity=row["highest_severity"],
            permalink=f"/r/{row['request_id']}",
        )
        for row in rows
    ]
