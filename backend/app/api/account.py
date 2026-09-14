"""DELETE /api/account/data — self-service "delete my data" (PRD 10 §129, PRD 9 §292 / Q9-1/Q9-2).

PRD 10 §129 specifies a "Delete my data" settings control with confirmation
that triggers full account/data deletion (Q9-1/Q9-2). PRD 9 §292 designed
`delete_user_data(user_id)` as a standalone primitive so that a later move to
"a fully automated self-service flow ... needs no schema change" — Nicky's
canonical decision on issue #118 makes that move now, for v1: the user
self-serves the deletion here rather than an operator running it by hand via
`scripts/delete_user_data.py`.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response

from app.auth import AuthenticatedUser, require_user
from app.data_deletion import delete_user_data
from app.db.connection import get_pool
from app.db.repos.user_profiles import record_consent

router = APIRouter()


@router.delete("/api/account/data", status_code=204)
async def delete_my_data(user: AuthenticatedUser = Depends(require_user)) -> Response:
    """Permanently deletes the authenticated caller's data (PRD 9 §292 / Q9-1/Q9-2).

    The target user id always comes from the verified auth token
    (`user.user_id`), never from the request — a caller can only ever delete
    their own data. Storage failures are best-effort and logged by
    `delete_user_data` itself; this route doesn't surface the `DeletionResult`
    counts, since a failed Storage delete is an operator concern, not
    something the user can act on.
    """
    pool = await get_pool()
    await delete_user_data(pool, user.user_id)
    return Response(status_code=204)


@router.post("/api/account/consent", status_code=204)
async def acknowledge_disclosure(user: AuthenticatedUser = Depends(require_user)) -> Response:
    """The first-session disclosure modal's ack action (PRD 10 §134 / PRD 9 §consent).

    PRD 10 line 134 specifies that acknowledging the modal "writes
    `consent_granted = True` + `consent_timestamp`" — v1 has no decline path
    (the disclosure is mandatory-to-proceed, not opt-in/out, per PRD 9's
    Consent & Disclosure Model), so this route always records `granted=True`.
    The timestamp is taken server-side rather than from the request so it
    can't be backdated or skewed by the caller's clock. Idempotent: PRD 9
    says "one disclosure per user," but re-acknowledging (e.g. from the
    settings-page disclosure link) just re-records the same fact.
    """
    pool = await get_pool()
    await record_consent(pool, user.user_id, granted=True, when=datetime.now(timezone.utc))
    return Response(status_code=204)
