"""
Rate limiting & request lifecycle (PRD 8) — falsifying tests written from the
spec and issue, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd8_rate_limiting_request_lifecycle.md

  - User Stories: "As a user, I want to see a clear inline error when I try to
    submit after hitting the daily cap, with the reset time in UTC, a
    countdown, and instructions to contact the operator for an override."
  - Core Experience: the at-limit canonical copy is "You've reached your daily
    limit of 10 critiques. Your limit resets at midnight UTC (in X hours Y
    minutes)." — the parenthetical countdown is part of the spec'd copy, not
    merely derivable client-side. PRD 8's text as written also appends "For a
    higher limit, contact the operator.", but per Nicky's review on PR #101
    (2026-09-07) that clause is no longer canonical going forward — her call,
    arbitrating a spec ambiguity, pending PRD 8 text + dispatcher.py copy
    catching up (tracked in issue #106). Only the countdown is asserted below;
    this file no longer treats the operator-contact clause as spec'd copy.
  - Integration Points: "PRD 7 (Evaluation Framework) — rate limiting is
    skipped during the in-process eval-harness phase" — i.e. harness runs
    (RawSubmissionInput.user_id is None) never hit the rate-limit gate.

Issue #15 ("C04: PRD 8 rate limiting") acceptance criteria: "Atomic
check-and-increment against the existing `rate_limits` table, 10
reviews/user/day, an override path, and a remaining-count endpoint."

Closed by PR #68, "Add per-user daily rate limiting to submission dispatch
(PRD 8)". Exercised here against `app.dispatcher.dispatcher.dispatch`'s public
SSE contract, with `check_and_increment` / `get_status` / `log_rate_limited`
mocked at the repo-function boundary (no real Postgres pool available to this
suite) — the same "mock at the call boundary, not deeper" convention used for
the Anthropic `messages.create` boundary elsewhere.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.dispatcher import dispatcher as dispatcher_mod
from app.db.repos.rate_limits import RateLimitStatus
from app.models.input import RawSubmissionInput
from app.models.output import ContextReviewerResult, ContextStatus


def _make_input(user_id) -> RawSubmissionInput:
    return RawSubmissionInput(
        request_id=uuid4(),
        user_id=user_id,
        pasted_text="A perfectly ordinary pasted analysis, well over the minimum length.",
    )


def _parse_sse(event_str: str) -> tuple[str, dict]:
    lines = event_str.strip("\n").split("\n")
    event = lines[0].removeprefix("event: ")
    data = json.loads(lines[1].removeprefix("data: "))
    return event, data


async def _first_event(agen):
    try:
        return await agen.__anext__()
    finally:
        await agen.aclose()


@pytest.mark.asyncio
async def test_rate_limited_message_includes_prd8_canonical_countdown():
    """PRD 8's at-limit copy is "...resets at midnight UTC (in X hours Y
    minutes)..." — the countdown parenthetical is part of the spec'd string,
    not left to the frontend to synthesize from `resets_at` alone."""
    over_limit_status = RateLimitStatus(
        limit=10, used=10, remaining=0,
        resets_at=datetime(2026, 9, 7, tzinfo=timezone.utc),
    )
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=None)), \
         patch.object(dispatcher_mod, "log_rate_limited", AsyncMock()), \
         patch.object(dispatcher_mod, "get_status", AsyncMock(return_value=over_limit_status)):
        agen = dispatcher_mod.dispatch(_make_input(uuid4()), pool=None)
        event, data = _parse_sse(await _first_event(agen))

    assert event == "error"
    assert data["code"] == "rate_limited"
    assert re.search(r"\(in \d+\s*h(?:ours?)?\s*\d+\s*m(?:in(?:utes?)?)?\)", data["message"]), (
        "PRD 8 core-experience copy requires an inline countdown, e.g. "
        f"'(in 4h 12m)' — got message: {data['message']!r}"
    )


@pytest.mark.discrepancy
@pytest.mark.xfail(
    strict=True,
    reason="OPEN (CPO 2026-09-13, resolving issue #106): PRD 8 §Core Experience — the "
    "at-limit copy must NOT direct users to the operator; the dispatcher still appends "
    "'For a higher limit, contact the operator.' Engineer: drop that sentence. Then "
    "this xpasses. Tracked in #106.",
)
@pytest.mark.asyncio
async def test_rate_limited_message_does_not_direct_user_to_the_operator():
    """PRD 8 §Core Experience (the section that governs the at-limit copy): 'The copy
    does not direct users to contact the operator; the operator-override path exists
    ... but is not advertised in the error message.' Nicky arbitrated this direction
    on 2026-09-13, resolving PRD 8's internal contradiction (three other sections imply
    an appeal path). The dispatcher currently appends 'For a higher limit, contact the
    operator.' — this pin fails until that sentence is removed."""
    over_limit_status = RateLimitStatus(
        limit=10, used=10, remaining=0,
        resets_at=datetime(2026, 9, 7, tzinfo=timezone.utc),
    )
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=None)), \
         patch.object(dispatcher_mod, "log_rate_limited", AsyncMock()), \
         patch.object(dispatcher_mod, "get_status", AsyncMock(return_value=over_limit_status)):
        agen = dispatcher_mod.dispatch(_make_input(uuid4()), pool=None)
        event, data = _parse_sse(await _first_event(agen))

    assert event == "error" and data["code"] == "rate_limited"
    msg = data["message"].lower()
    assert "operator" not in msg and "contact" not in msg, (
        "PRD 8 §Core Experience: the at-limit message must not advertise the "
        f"operator-appeal path — got: {data['message']!r}"
    )


@pytest.mark.asyncio
async def test_eval_harness_submission_skips_the_rate_limit_gate():
    """PRD 8 Integration Points: rate limiting is skipped for the PRD 7
    in-process eval-harness path, which carries no authenticated user."""
    check_and_increment_mock = AsyncMock()
    context_result = ContextReviewerResult(
        context_approved=False,
        reasoning_summary="stubbed for test",
        status=ContextStatus.api_error,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", check_and_increment_mock), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_context_reviewer_with_timeout", AsyncMock(return_value=context_result)):
        agen = dispatcher_mod.dispatch(_make_input(user_id=None), pool=None)
        event, data = _parse_sse(await _first_event(agen))

    check_and_increment_mock.assert_not_called()
    # Flow reached Phase 1 (context review) rather than being blocked at the rate-limit gate.
    assert data["code"] == "context_review_failed"


@pytest.mark.asyncio
async def test_under_limit_submission_is_not_rate_limited():
    """PRD 8 core experience: "Submission under limit — submission proceeds
    normally." A non-None check_and_increment result must not produce a
    rate_limited error or a log_rate_limited write."""
    under_limit_status = RateLimitStatus(
        limit=10, used=3, remaining=7,
        resets_at=datetime(2026, 9, 7, tzinfo=timezone.utc),
    )
    log_rate_limited_mock = AsyncMock()
    context_result = ContextReviewerResult(
        context_approved=False,
        reasoning_summary="stubbed for test",
        status=ContextStatus.api_error,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=under_limit_status)), \
         patch.object(dispatcher_mod, "log_rate_limited", log_rate_limited_mock), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_context_reviewer_with_timeout", AsyncMock(return_value=context_result)):
        agen = dispatcher_mod.dispatch(_make_input(uuid4()), pool=None)
        event, data = _parse_sse(await _first_event(agen))

    log_rate_limited_mock.assert_not_called()
    assert data["code"] != "rate_limited"
