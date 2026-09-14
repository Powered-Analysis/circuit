"""POST /api/feedback — finding thumbs up/down/clear (PRD 9c)."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, model_validator

from app.auth import AuthenticatedUser, require_user
from app.db.connection import get_pool
from app.db.repos.submissions import get_submission_owner
from app.db.repos.user_feedback import delete_finding_vote, upsert_finding_vote
from app.models.output import ReviewerCategory

router = APIRouter()

_REPORT_NOT_FOUND_MESSAGE = "This report doesn't exist or is no longer available."


class FeedbackBody(BaseModel):
    target_type: Literal["finding"]
    request_id: UUID
    # "none" clears an existing vote (untoggle), so a user who up/down-voted by
    # accident can undo it rather than being forced to pick the opposite. It is
    # never stored — a cleared vote is the absence of a row (see the repo).
    vote: Literal["up", "down", "none"]
    reviewer_category: ReviewerCategory | None = None
    finding_index: int | None = None

    @model_validator(mode="after")
    def _check_target_fields(self) -> "FeedbackBody":
        if self.reviewer_category is None or self.finding_index is None:
            raise ValueError("finding feedback requires reviewer_category and finding_index")
        if self.finding_index < 0:
            raise ValueError("finding_index must be >= 0")
        return self


@router.post("/api/feedback", status_code=204)
async def submit_feedback(body: FeedbackBody, user: AuthenticatedUser = Depends(require_user)) -> Response:
    pool = await get_pool()

    # 404, not 403, on any ownership failure — see app/api/reports.py for the
    # same privacy rationale (don't confirm another user's data exists).
    owner_id = await get_submission_owner(pool, body.request_id)
    if owner_id is None or owner_id != user.user_id:
        raise HTTPException(status_code=404, detail=_REPORT_NOT_FOUND_MESSAGE)
    if body.vote == "none":
        await delete_finding_vote(
            pool,
            request_id=body.request_id,
            reviewer_category=body.reviewer_category.value,
            finding_index=body.finding_index,
        )
    else:
        await upsert_finding_vote(
            pool,
            request_id=body.request_id,
            reviewer_category=body.reviewer_category.value,
            finding_index=body.finding_index,
            vote=body.vote,
        )

    return Response(status_code=204)
