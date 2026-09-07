"""
POST /api/feedback (PRD 9 §user_feedback, PRD 10 §Report UI voting) —
falsifying tests written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd9_data_logging_privacy.md, line 178+:
  - "Findings have no unique identifier (they live as a variable-length array
    in `reviewer_log.findings`), so finding feedback is keyed by
    `(request_id, reviewer_category, finding_index)`; chat feedback
    references `chat_log.id`."
  - "A user may change a vote, so each target has at most one row (upsert)."
  - "A user can also clear a vote (untoggle an accidental thumb): clearing
    deletes the row — an un-voted target is the absence of a row, so no
    'none' value is ever stored and the `vote` enum stays `up | down`."

Governing issue: #22 ("C12: Frontend 3 - report"), closed by PR #103 — its
acceptance criteria list "voting" as a report-UI requirement (PRD 10's Q3-2
thumbs up/down on each finding card). PR #103 itself is frontend-only
(`frontend/src/report/useFindingVote.ts`); the backend contract it depends on
— `POST /api/feedback` with body
`{target_type, request_id, vote, reviewer_category, finding_index}` — already
exists in `app/api/feedback.py` (PR #72) but has no prior test coverage. This
file falsifies that contract directly, since it's exactly what #22's "voting"
acceptance criterion cashes out to on the backend, and is a public interface
the new frontend code declares (`useFindingVote.ts`'s request shape) rather
than an implementation detail of PR #103.

Mocked at the repo-function boundary (`get_pool`, `get_submission_owner`,
`get_chat_message_owner`, `upsert_finding_vote`, `delete_finding_vote`,
`upsert_chat_vote`, `delete_chat_vote`) — no real Postgres pool available to
this suite, same convention as `test_rate_limit_dispatch.py`.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import feedback as feedback_mod
from app.api.feedback import FeedbackBody, submit_feedback
from app.auth import AuthenticatedUser
from app.models.output import ReviewerCategory


def _user(user_id) -> AuthenticatedUser:
    return AuthenticatedUser(user_id=user_id, email="user@example.com")


# ── Schema validation (public request contract `useFindingVote.ts` relies on) ──

def test_finding_feedback_requires_reviewer_category_and_finding_index():
    """PRD 9: finding feedback is keyed by (request_id, reviewer_category,
    finding_index) — all three are required when target_type='finding'."""
    with pytest.raises(ValidationError):
        FeedbackBody(target_type="finding", request_id=uuid4(), vote="up")


def test_finding_feedback_rejects_negative_finding_index():
    with pytest.raises(ValidationError):
        FeedbackBody(
            target_type="finding",
            request_id=uuid4(),
            vote="up",
            reviewer_category=ReviewerCategory.measurement,
            finding_index=-1,
        )


def test_chat_feedback_requires_chat_log_id():
    with pytest.raises(ValidationError):
        FeedbackBody(target_type="chat_message", request_id=uuid4(), vote="up")


# ── Ownership (privacy: 404, never 403 — app/api/reports.py rationale) ───────

@pytest.mark.asyncio
async def test_finding_vote_404s_when_caller_does_not_own_the_submission():
    """A caller pairing their own request with someone else's request_id must
    get the same 'doesn't exist' 404 as a nonexistent report — never a 403,
    which would confirm another user's report exists."""
    body = FeedbackBody(
        target_type="finding",
        request_id=uuid4(),
        vote="up",
        reviewer_category=ReviewerCategory.measurement,
        finding_index=0,
    )
    other_owner = uuid4()
    caller = _user(uuid4())
    assert other_owner != caller.user_id

    with patch.object(feedback_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(feedback_mod, "get_submission_owner", AsyncMock(return_value=other_owner)), \
         patch.object(feedback_mod, "upsert_finding_vote", AsyncMock()) as upsert_mock:
        with pytest.raises(HTTPException) as exc_info:
            await submit_feedback(body, caller)

    assert exc_info.value.status_code == 404
    upsert_mock.assert_not_called()


# ── Vote is changeable (upsert), keyed by (request_id, category, index) ─────

@pytest.mark.asyncio
async def test_finding_vote_upserts_keyed_by_request_category_and_index():
    owner = uuid4()
    body = FeedbackBody(
        target_type="finding",
        request_id=uuid4(),
        vote="down",
        reviewer_category=ReviewerCategory.outliers,
        finding_index=2,
    )

    with patch.object(feedback_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(feedback_mod, "get_submission_owner", AsyncMock(return_value=owner)), \
         patch.object(feedback_mod, "upsert_finding_vote", AsyncMock()) as upsert_mock, \
         patch.object(feedback_mod, "delete_finding_vote", AsyncMock()) as delete_mock:
        response = await submit_feedback(body, _user(owner))

    assert response.status_code == 204
    delete_mock.assert_not_called()
    upsert_mock.assert_awaited_once()
    _, kwargs = upsert_mock.call_args
    assert kwargs["request_id"] == body.request_id
    assert kwargs["reviewer_category"] == ReviewerCategory.outliers.value
    assert kwargs["finding_index"] == 2
    assert kwargs["vote"] == "down"


# ── Clearing ("none") deletes the row rather than storing a "none" vote ─────

@pytest.mark.asyncio
async def test_finding_vote_none_clears_by_deleting_not_storing():
    """PRD 9: 'clearing deletes the row ... no "none" value is ever stored.'"""
    owner = uuid4()
    body = FeedbackBody(
        target_type="finding",
        request_id=uuid4(),
        vote="none",
        reviewer_category=ReviewerCategory.measurement,
        finding_index=0,
    )

    with patch.object(feedback_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(feedback_mod, "get_submission_owner", AsyncMock(return_value=owner)), \
         patch.object(feedback_mod, "upsert_finding_vote", AsyncMock()) as upsert_mock, \
         patch.object(feedback_mod, "delete_finding_vote", AsyncMock()) as delete_mock:
        response = await submit_feedback(body, _user(owner))

    assert response.status_code == 204
    upsert_mock.assert_not_called()
    delete_mock.assert_awaited_once()


# ── Chat feedback ownership is derived from chat_log_id, not the client's request_id ──

@pytest.mark.asyncio
async def test_chat_vote_404s_when_request_id_does_not_match_the_chat_turns_owner():
    """A client pairing its own request_id with someone else's chat_log_id must
    404 — ownership is derived from chat_log_id itself, not trusted from the
    client-supplied request_id (app/db/repos/chat_log.py's stated rationale)."""
    caller = _user(uuid4())
    mismatched_request_id = uuid4()
    chat_log_id = uuid4()
    owner_record = {"request_id": uuid4(), "user_id": caller.user_id}  # different request_id
    body = FeedbackBody(
        target_type="chat_message",
        request_id=mismatched_request_id,
        vote="up",
        chat_log_id=chat_log_id,
    )

    with patch.object(feedback_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(feedback_mod, "get_chat_message_owner", AsyncMock(return_value=owner_record)), \
         patch.object(feedback_mod, "upsert_chat_vote", AsyncMock()) as upsert_mock:
        with pytest.raises(HTTPException) as exc_info:
            await submit_feedback(body, caller)

    assert exc_info.value.status_code == 404
    upsert_mock.assert_not_called()
