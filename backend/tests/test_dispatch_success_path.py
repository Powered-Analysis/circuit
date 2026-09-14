"""
Full successful `dispatch()` path — no test previously drove
`app/dispatcher/dispatcher.py::dispatch` all the way through Phase 3, so two
backlog items (issue #43) stayed unverified across several SDET runs
(flagged from advtest/2026-09-11's PR #173 and PR #177/#179 comments):

  1. PRD 11 (refs/circuit-prds/v1/prd11_error_logging_dev_notification.md),
     Severity Tiers: a single critique reviewer failing both attempts is a
     "Normal priority" alert, distinct from the submission-fatal tiers —
     the report must still be "generated and delivered" for the other
     categories. `notifier.reviewer_failed`'s call site in dispatch()'s
     Phase 3 per-category loop, mid-success-path, had no direct test; only
     the two early-return alert paths (context_failed, all_reviewers_failed)
     were covered, by test_notifier_dispatcher_wiring.py.
  2. Technical Architecture Spec: the `report` SSE event carries
     `review_notices:[enum]`. test_review_notices_english_portion.py
     exercises the context reviewer / write_context_log / report_html
     layers individually, but nothing confirmed the value actually
     survives into the final `report` SSE payload of a live dispatch() run.

Governing issue for (1): #19 (C09, PRD 11 alerting). Governing issue for
(2): #47 ("Add a non-blocking 'reviewed English portion only' notice").
Both are pre-existing acceptance criteria, not new scope — this file adds
the missing full-success harness plus the two deferred assertions.

Follows the `patch.object(dispatcher_mod, ...)` convention already
established in test_notifier_dispatcher_wiring.py / test_critique_log_lifecycle.py,
extended one step further into Phase 3 (`finalize_critique_log`, report_html
render/upload, `session_store` chat handoff) so a *complete* run can be
exercised without a live Postgres pool, live Anthropic calls, or a live
Supabase Storage upload (this sandbox's `.env` carries real Supabase
credentials, so `render_report_html`/`upload_report_html` are mocked rather
than left to run for real, unlike the pure in-memory pieces).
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
    ReviewNotice,
)


def _make_input() -> RawSubmissionInput:
    return RawSubmissionInput(
        request_id=uuid4(),
        user_id=None,  # PRD 8: skips the rate-limit gate, irrelevant to this path
        pasted_text="A perfectly ordinary pasted analysis, well over the minimum length.",
    )


def _approved_context_result(review_notices: list[ReviewNotice]) -> ContextReviewerResult:
    return ContextReviewerResult(
        context_approved=True,
        analysis_domain="marketing",
        analysis_type="A/B test",
        reasoning_summary="stubbed for test",
        review_notices=review_notices,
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


def _failed_result(category: ReviewerCategory) -> ReviewerResult:
    return ReviewerResult(
        category=category,
        status=ReviewerStatus.api_error,
        error_detail="stubbed failure: both attempts exhausted",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


def _make_reviewer_fn(failing: set[ReviewerCategory]):
    async def _fn(category, reviewer, inp, timeout_s):
        return _failed_result(category) if category in failing else _clean_result(category)
    return _fn


def _parse_sse_events(chunks: list[str]) -> list[tuple[str, dict]]:
    events = []
    for chunk in chunks:
        lines = chunk.strip("\n").split("\n")
        event = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((event, data))
    return events


async def _run_full_dispatch(inp, context_result, reviewer_fn, notifier_mock, store):
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=context_result),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "write_reviewer_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", reviewer_fn), \
         patch.object(dispatcher_mod, "finalize_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "render_report_html", Mock(return_value="<html></html>")), \
         patch.object(dispatcher_mod, "upload_report_html", AsyncMock(return_value=None)), \
         patch.object(dispatcher_mod, "notifier", notifier_mock), \
         patch.object(dispatcher_mod, "session_store", store):
        return [chunk async for chunk in dispatcher_mod.dispatch(inp, pool=None)]


async def test_report_event_carries_review_notice_end_to_end():
    """Technical Architecture Spec: the `report` SSE event carries
    `review_notices:[enum]`. A mixed-language submission the context
    reviewer accepted with `english_portion_only` must have that value
    survive, unchanged, all the way to the final SSE payload."""
    context_result = _approved_context_result([ReviewNotice.english_portion_only])
    reviewer_fn = _make_reviewer_fn(failing=set())

    chunks = await _run_full_dispatch(
        _make_input(), context_result, reviewer_fn, Mock(), SessionStore()
    )

    events = _parse_sse_events(chunks)
    event, data = events[-1]
    assert event == "report"
    assert data["review_notices"] == ["english_portion_only"]


async def test_report_event_review_notices_empty_for_purely_english_submission():
    """Issue #47: 'Purely-English submissions carry no such notice.' — the
    wire-level counterpart is an empty array, not a null or omitted key."""
    context_result = _approved_context_result([])
    reviewer_fn = _make_reviewer_fn(failing=set())

    chunks = await _run_full_dispatch(
        _make_input(), context_result, reviewer_fn, Mock(), SessionStore()
    )

    events = _parse_sse_events(chunks)
    event, data = events[-1]
    assert event == "report"
    assert data["review_notices"] == []


async def test_single_reviewer_failure_mid_success_ships_report_and_alerts_once():
    """PRD 11 Severity Tiers: a single reviewer failing both attempts is
    Normal-priority, and 'the report is still generated and delivered' for
    the other six categories — this must not be confused with the
    submission-fatal all-reviewers-failed tier, which is already covered by
    test_notifier_dispatcher_wiring.py but never together with a healthy
    majority."""
    notifier_mock = Mock()
    context_result = _approved_context_result([])
    reviewer_fn = _make_reviewer_fn(failing={ReviewerCategory.outliers})

    chunks = await _run_full_dispatch(
        _make_input(), context_result, reviewer_fn, notifier_mock, SessionStore()
    )

    events = _parse_sse_events(chunks)
    event, data = events[-1]
    assert event == "report", (
        f"a single failed category must not turn a full run into review_failed, got {events}"
    )

    notifier_mock.reviewer_failed.assert_called_once()
    called_category = notifier_mock.reviewer_failed.call_args.args[1]
    assert called_category == ReviewerCategory.outliers
    notifier_mock.all_reviewers_failed.assert_not_called()
    notifier_mock.context_failed.assert_not_called()

    assert data["unavailable_categories"] == [{"category": "outliers", "reason": "api_error"}]


async def test_successful_dispatch_finalizes_critique_log_and_stores_chat_session():
    """PRD 4 Phase 3: aggregation, report assembly, then chat handoff. A
    clean run must both finalize the critique_log row (not leave it at
    in_progress, mirroring the all-reviewers-failed case already covered by
    test_critique_log_lifecycle.py) and stash a SessionState so Stream B chat
    has something to answer follow-ups against."""
    inp = _make_input()
    context_result = _approved_context_result([])
    reviewer_fn = _make_reviewer_fn(failing=set())
    store = SessionStore()
    finalize_mock = AsyncMock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=context_result),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "write_reviewer_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", reviewer_fn), \
         patch.object(dispatcher_mod, "finalize_critique_log", finalize_mock), \
         patch.object(dispatcher_mod, "render_report_html", Mock(return_value="<html></html>")), \
         patch.object(dispatcher_mod, "upload_report_html", AsyncMock(return_value=None)), \
         patch.object(dispatcher_mod, "notifier", Mock()), \
         patch.object(dispatcher_mod, "session_store", store):
        chunks = [chunk async for chunk in dispatcher_mod.dispatch(inp, pool=None)]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "report"

    finalize_mock.assert_awaited_once()

    session_id = str(inp.request_id)
    state = store.get(session_id)
    assert state is not None, "chat handoff requires a SessionState keyed by session_id"
    assert state.request_id == inp.request_id
    assert len(state.reviewer_results) == 7, "all seven critique categories should be in the handed-off session"
    assert state.report.verdict is not None


# ── SSE Event Contract (XC-6) — pinned to the CODE shape per Nicky's 2026-09-13 ──
# arbitration (adopt code over the tech-spec table; the tech-spec SSE table is to be
# updated to match, tracked in the handoff). Gap B in the audit: no test observed a
# `progress` event at all, and `report.highest_severity`'s nullability was unasserted.

async def test_progress_events_are_eight_context_first_then_seven_critique_with_raw_status():
    """One `progress` event per stage: step 1 is the context reviewer (phase
    'context', category null), steps 2-8 the seven critique reviewers (phase
    'critique'), `total` always 8. Per Q3, the critique `status` carries the RAW
    reviewer status ('no_findings' here), not the tech-spec table's
    complete|timeout|failed — the loading bar is category-agnostic and ignores it,
    while the granular value feeds the report's per-category outcome states."""
    context_result = _approved_context_result([])
    reviewer_fn = _make_reviewer_fn(failing=set())

    chunks = await _run_full_dispatch(_make_input(), context_result, reviewer_fn, Mock(), SessionStore())
    progress = [d for e, d in _parse_sse_events(chunks) if e == "progress"]

    assert len(progress) == 8
    assert progress[0] == {"step": 1, "total": 8, "phase": "context", "category": None, "status": "complete"}
    critique = progress[1:]
    assert [p["step"] for p in critique] == [2, 3, 4, 5, 6, 7, 8]
    assert all(p["phase"] == "critique" and p["total"] == 8 for p in critique)
    assert {p["category"] for p in critique} == {c.value for c in ReviewerCategory}
    # Raw reviewer status, NOT the spec table's complete|timeout|failed (Q3 decision).
    assert all(p["status"] == "no_findings" for p in critique)


async def test_report_event_highest_severity_is_null_on_a_zero_finding_report():
    """Q3: the tech-spec table lists highest_severity as critical|standard, but a
    clean report has no findings and therefore no highest severity — the code sends
    null, which is correct. Also round-trips the terminal event's identity fields:
    session_id == request_id (v1 carries the same value) and permalink == /r/<id>."""
    context_result = _approved_context_result([])
    reviewer_fn = _make_reviewer_fn(failing=set())  # all no_findings

    chunks = await _run_full_dispatch(_make_input(), context_result, reviewer_fn, Mock(), SessionStore())
    event, data = _parse_sse_events(chunks)[-1]

    assert event == "report"
    assert data["highest_severity"] is None
    assert data["finding_count"] == 0
    assert data["verdict"] == "good_to_go"
    assert data["session_id"] == data["request_id"]
    assert data["permalink"] == f"/r/{data['request_id']}"
