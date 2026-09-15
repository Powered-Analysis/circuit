"""
`dispatch()`'s audit-log persistence must be best-effort — issue #249 / PR #250.

Governing issue: #249 ("Staging DB schema is not applied on deploy: every
submission 500s at write_context_log"). Root cause was schema drift, but the
acceptance bar the fix actually targets is architectural, stated in the
issue's own diagnosis: `write_context_log` "propagates straight out of the
`dispatch()` async generator and kills the SSE stream for the user, even
though `context_log` is a write-only audit record ... with no bearing on the
report already assembled in memory. The same crash mode exists for
`write_reviewer_log`." The fix (PR #250) added a bare try/except around both
calls in `app/dispatcher/dispatcher.py`, mirroring the pattern already used
there for `_register_reviewer_prompts` and the report-HTML upload.

No test file was touched by PR #250's own diff, so this is a genuine
coverage gap: a persistence-layer exception of *any* kind (not just
`UndefinedColumnError`) must degrade to a lost audit row, never a broken
Stream A response for a user whose review otherwise succeeded.

Reuses the `patch.object(dispatcher_mod, ...)` full-dispatch harness
established in `test_dispatch_success_path.py`, duplicated here per that
file's own precedent (each dispatcher test file is self-contained).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from app.dispatcher import dispatcher as dispatcher_mod
from app.dispatcher.session_store import SessionStore
from app.models.input import RawSubmissionInput
from app.models.output import (
    ContextReviewerResult,
    ContextStatus,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
)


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


def _clean_result(category: ReviewerCategory) -> ReviewerResult:
    return ReviewerResult(
        category=category,
        status=ReviewerStatus.no_findings,
        findings=[],
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


async def _reviewer_fn(category, reviewer, inp, timeout_s):
    return _clean_result(category)


def _parse_sse_events(chunks: list[str]) -> list[tuple[str, dict]]:
    events = []
    for chunk in chunks:
        lines = chunk.strip("\n").split("\n")
        event = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((event, data))
    return events


async def _run_dispatch(*, context_log_mock, reviewer_log_mock):
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", context_log_mock), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_approved_context_result()),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "write_reviewer_log", reviewer_log_mock), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", _reviewer_fn), \
         patch.object(dispatcher_mod, "finalize_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "render_report_html", Mock(return_value="<html></html>")), \
         patch.object(dispatcher_mod, "upload_report_html", AsyncMock(return_value=None)), \
         patch.object(dispatcher_mod, "notifier", Mock()), \
         patch.object(dispatcher_mod, "session_store", SessionStore()):
        return [chunk async for chunk in dispatcher_mod.dispatch(_make_input(), pool=None)]


async def test_context_log_write_failure_does_not_break_the_review():
    """Issue #249: a `write_context_log` exception (schema drift, a dropped
    connection, anything) must not propagate out of `dispatch()` — the
    context reviewer already succeeded and Phase 2/3 have everything they
    need in memory. The stream must still terminate in a `report` event."""
    chunks = await _run_dispatch(
        context_log_mock=AsyncMock(side_effect=RuntimeError("relation \"context_log\" does not exist")),
        reviewer_log_mock=AsyncMock(),
    )

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "report", (
        f"a context_log write failure must degrade to a lost audit row, not a "
        f"broken review — got final event {events[-1] if events else None}"
    )
    assert not any(e == "error" for e, _ in events)


async def test_reviewer_log_write_failure_does_not_break_the_review():
    """Same contract for `write_reviewer_log`, one phase later (issue #249's
    own note: 'The same crash mode exists for write_reviewer_log'). A single
    category's audit-row failure must not take down the whole Phase 2 fan-out
    nor the final report, and the reviewer's real result must still make it
    into the assembled report — a logging hiccup is not a reviewer failure."""
    chunks = await _run_dispatch(
        context_log_mock=AsyncMock(),
        reviewer_log_mock=AsyncMock(side_effect=RuntimeError("connection reset")),
    )

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "report", (
        f"a reviewer_log write failure must degrade to a lost audit row, not a "
        f"broken review — got final event {events[-1] if events else None}"
    )
    report_data = events[-1][1]
    assert report_data["finding_count"] == 0
    assert report_data["unavailable_categories"] == [], (
        "a reviewer_log write failure is a logging problem, not a reviewer "
        "failure — it must not mark the category unavailable in the report"
    )


async def test_both_audit_writes_failing_still_ships_a_complete_report():
    """Belt-and-braces: both audit writes failing on the same request (exactly
    issue #249's staging scenario, where schema drift affected every table
    gaining a column since the last manual migration) must still ship a
    normal report for all seven categories, not just survive one failure at
    a time."""
    chunks = await _run_dispatch(
        context_log_mock=AsyncMock(side_effect=RuntimeError("context_log boom")),
        reviewer_log_mock=AsyncMock(side_effect=RuntimeError("reviewer_log boom")),
    )

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "report"
    critique_progress = [d for e, d in events if e == "progress" and d["phase"] == "critique"]
    assert len(critique_progress) == 7, "all seven critique categories must still run and report progress"
