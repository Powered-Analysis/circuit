"""GET /api/rate-limit — live remaining-count for the current user (PRD 8)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.auth import AuthenticatedUser, require_user
from app.db.connection import get_pool
from app.db.repos.rate_limits import RateLimitStatus, get_status

router = APIRouter()


@router.get("/api/rate-limit", response_model=RateLimitStatus)
async def rate_limit_status(user: AuthenticatedUser = Depends(require_user)) -> RateLimitStatus:
    pool = await get_pool()
    return await get_status(pool, user.user_id)
