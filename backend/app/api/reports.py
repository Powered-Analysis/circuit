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
from app.db.repos.submissions import (
    get_or_create_share_slug,
    get_request_id_for_share_slug,
    get_submission_owner,
)
from app.storage import fetch_report_html

router = APIRouter()

_REPORT_NOT_FOUND_MESSAGE = "This report doesn't exist or is no longer available."


def _share_url(share_slug: str | None) -> str | None:
    return f"/s/{share_slug}" if share_slug else None


class ReportSummary(BaseModel):
    request_id: UUID
    submitted_at: datetime
    verdict: str
    finding_count: int
    highest_severity: str | None
    permalink: str
    # None until the owner mints a public link; a value means it's already shared.
    share_url: str | None


class ShareLink(BaseModel):
    share_url: str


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


@router.post("/api/reports/{request_id}/share", response_model=ShareLink)
async def create_report_share_link(
    request_id: UUID, user: AuthenticatedUser = Depends(require_user)
) -> ShareLink:
    """Mint (or return) a report's public share link on demand (PRD 10 § Report
    Recovery; Nicky canonical decision on PR #128). Idempotent: the same report
    always yields the same slug. 404 — not 403 — when the caller isn't the owner,
    so this can't confirm a request_id belongs to someone else's report."""
    pool = await get_pool()
    slug = await get_or_create_share_slug(pool, request_id, user.user_id)
    if slug is None:
        raise HTTPException(status_code=404, detail=_REPORT_NOT_FOUND_MESSAGE)
    return ShareLink(share_url=f"/s/{slug}")


@router.get("/s/{share_slug}")
async def get_shared_report(share_slug: str):
    """Public, unauthenticated view of a report the owner chose to share. The slug
    is the only credential — an unguessable capability URL carrying no user token,
    so it survives being pasted into a message or bookmarked."""
    pool = await get_pool()
    request_id = await get_request_id_for_share_slug(pool, share_slug)
    if request_id is None:
        raise HTTPException(status_code=404, detail=_REPORT_NOT_FOUND_MESSAGE)

    html = await fetch_report_html(request_id)
    if html is None:
        raise HTTPException(status_code=404, detail=_REPORT_NOT_FOUND_MESSAGE)

    # Shared links are handed out deliberately, not meant to be crawled: keep the
    # capability URL out of search indexes even if it's pasted somewhere public.
    return HTMLResponse(html, headers={"X-Robots-Tag": "noindex"})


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
            share_url=_share_url(row["share_slug"]),
        )
        for row in rows
    ]
