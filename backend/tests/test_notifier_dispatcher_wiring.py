"""
PRD 11 (Error Logging & Dev Notification) — the dispatcher's notifier hooks
in `app/dispatcher/dispatcher.py`, tested against `dispatch()` directly.

Governing spec: refs/circuit-prds/v1/prd11_error_logging_dev_notification.md
Governing issue: #19 ("C09: PRD 11 alerting") — no acceptance-criteria
checklist of its own, defers entirely to the PRD (see test_notifier_alerting.py's
module docstring). Governing PR: #168.

Quotes exercised below:
  - Severity Tiers: "Submission-fatal failure — the context reviewer failed
    to run (no review possible), or *all* critique reviewers failed on one
    submission ... High-priority alert, exempt from throttling."
  - Notification Emission: "The dispatcher invokes an in-process notifier
    hook at the point it writes a terminal failure `status`."
  - Failure Detection & Classification / Edge Cases: "`context_approved =
    False` with `status = success` [is] a *correct gate rejection*, not a
    failure ... A regression that alerts on [it] would erode trust in every
    alert and is a release blocker."

Scope note: this file only covers the two early-return dispatch paths
(context-reviewer execution failure, and all-critique-reviewers-failed).
The Phase 3 per-category `notifier.reviewer_failed` call (single-reviewer
partial_failure, mid-success-path) needs a full successful-dispatch harness
(mocking `finalize_critique_log` / `render_report_html` / `upload_report_html`)
that doesn't yet exist in this suite; deferred to the test-debt backlog
rather than risking a rushed, brittle mock of the whole success path here.

`dispatcher_mod.notifier` is patched with a plain `Mock` (the dispatcher
calls its methods synchronously, fire-and-forget — see `app/notifier.py`),
matching the `patch.object(dispatcher_mod, ...)` convention already used in
test_critique_log_lifecycle.py / test_rate_limit_dispatch.py.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest

from app.dispatcher import dispatcher as dispatcher_mod
from app.models.input import RawSubmissionInput
from app.models.output import ContextReviewerResult, ContextStatus, ReviewerResult, ReviewerStatus


def _make_input() -> RawSubmissionInput:
    return RawSubmissionInput(
        request_id=uuid4(),
        user_id=None,  # PRD 8: skips the rate-limit gate, irrelevant to this path
        pasted_text="A perfectly ordinary pasted analysis, well over the minimum length.",
    )


def _approved_context_result() -> ContextReviewerResult:
    return ContextReviewerResult(
        context_approved=True,
        analysis_domain="marketing",
        analysis_type="A/B test",
        reasoning_summary="stubbed for test",
        status=ContextStatus.success,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


def _rejected_context_result() -> ContextReviewerResult:
    """A *correct* gate rejection: context_approved=False but status=success
    — must never be confused with an execution failure (PRD 11 Edge Cases)."""
    return ContextReviewerResult(
        context_approved=False,
        rejection_message="This looks like raw data, not an analysis.",
        reasoning_summary="stubbed for test",
        status=ContextStatus.success,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


def _failed_context_result() -> ContextReviewerResult:
    """An execution failure: the context reviewer never ran to completion."""
    return ContextReviewerResult(
        context_approved=False,
        reasoning_summary="stubbed for test",
        status=ContextStatus.timeout,
        error_detail="both attempts timed out",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


async def _always_failing_reviewer(category, reviewer, inp, timeout_s) -> ReviewerResult:
    return ReviewerResult(
        category=category,
        status=ReviewerStatus.api_error,
        error_detail="stubbed failure: both attempts exhausted",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


def _parse_sse_events(chunks: list[str]) -> list[tuple[str, dict]]:
    events = []
    for chunk in chunks:
        lines = chunk.strip("\n").split("\n")
        event = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((event, data))
    return events


async def test_context_reviewer_execution_failure_triggers_context_failed_alert():
    notifier_mock = Mock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_failed_context_result()),
         ), \
         patch.object(dispatcher_mod, "notifier", notifier_mock):
        chunks = [chunk async for chunk in dispatcher_mod.dispatch(_make_input(), pool=None)]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "error"
    notifier_mock.context_failed.assert_called_once()
    notifier_mock.all_reviewers_failed.assert_not_called()
    notifier_mock.reviewer_failed.assert_not_called()


async def test_context_reviewer_correct_rejection_does_not_trigger_alert():
    """A correct gate rejection (`context_approved=False`, `status=success`)
    must never call `context_failed` — PRD 11 calls a regression here a
    release blocker, since it would page the operator for a healthy outcome."""
    notifier_mock = Mock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_rejected_context_result()),
         ), \
         patch.object(dispatcher_mod, "notifier", notifier_mock):
        chunks = [chunk async for chunk in dispatcher_mod.dispatch(_make_input(), pool=None)]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "context_rejected"
    notifier_mock.context_failed.assert_not_called()
    notifier_mock.all_reviewers_failed.assert_not_called()
    notifier_mock.reviewer_failed.assert_not_called()


async def test_all_reviewers_failed_triggers_submission_fatal_alert():
    notifier_mock = Mock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_approved_context_result()),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "write_reviewer_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", _always_failing_reviewer), \
         patch.object(dispatcher_mod, "fail_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "notifier", notifier_mock):
        chunks = [chunk async for chunk in dispatcher_mod.dispatch(_make_input(), pool=None)]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "review_failed"
    notifier_mock.all_reviewers_failed.assert_called_once()
    notifier_mock.reviewer_failed.assert_not_called()
    notifier_mock.context_failed.assert_not_called()
