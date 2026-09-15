"""
Rate-limit slot refund on server-side failure (issue #266) — falsifying tests
written from the issue and PRD 8, independent of the implementation.

Governing issue: #266 ("Rate-limit cap counts failed requests: check_and_increment
runs before the review can crash"). No PRD pins the increment-then-decrement
lifecycle explicitly (PRD 8's Functional Requirements only describe the
up-front "otherwise increment and proceed" charge); issue #266's own "Ask" is
the operative spec here, naming three concrete failure classes that must not
cost the user a critique: "context-reviewer execution failure, an
all-reviewers-failed run, or an unexpected exception like DB schema drift /
connection-pooler failure" — while a request that reaches a *delivered
determination* (a content rejection, or a real report) keeps its charge,
consistent with PRD 8's "increment ... on every accepted submission."

One boundary case — extraction_error — was originally pinned as a spec-vs-code
discrepancy in test_open_discrepancies.py against PRD 4a's user-fault
classification. On PR #271's review (2026-09-15), Nicky arbitrated that the
refund is canonical: extraction_error keeps its user-fault classification for
logging/alerting (PRD 4a/PRD 11 — never pages the operator), but the
rate-limit slot is still refunded. PRD 4a's prose update to reflect this is
tracked in issue #273. That case now lives here as a plain passing test,
`test_extraction_error_refunds_the_reservation`, rather than as a pin.

Closed by PR #270. Exercised against `app.dispatcher.dispatcher.dispatch`'s
public SSE contract, following the `patch.object(dispatcher_mod, ...)`
convention from test_rate_limit_dispatch.py / test_notifier_dispatcher_wiring.py
/ test_dispatch_success_path.py — `check_and_increment` / `release_increment`
mocked at the repo-function boundary (no real Postgres pool available to this
suite; real SQL semantics belong in test_rate_limit_atomic_sql.py).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from app.dispatcher import dispatcher as dispatcher_mod
from app.dispatcher.session_store import SessionStore
from app.db.repos.rate_limits import RateLimitStatus
from app.models.input import RawSubmissionInput
from app.models.output import ContextReviewerResult, ContextStatus, ReviewerCategory, ReviewerResult, ReviewerStatus

_RESERVED_DAY = date(2026, 9, 6)


def _make_input(user_id) -> RawSubmissionInput:
    return RawSubmissionInput(
        request_id=uuid4(),
        user_id=user_id,
        pasted_text="A perfectly ordinary pasted analysis, well over the minimum length.",
    )


def _reserved_status() -> RateLimitStatus:
    return RateLimitStatus(
        limit=10, used=4, remaining=6,
        resets_at=datetime(2026, 9, 7, tzinfo=timezone.utc),
        last_reset=_RESERVED_DAY,
    )


def _approved_context_result() -> ContextReviewerResult:
    return ContextReviewerResult(
        context_approved=True,
        analysis_domain="marketing",
        analysis_type="A/B test",
        reasoning_summary="stubbed for test",
        review_notices=[],
        status=ContextStatus.success,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


def _rejected_context_result() -> ContextReviewerResult:
    """A correct gate rejection: context_approved=False but status=success —
    a delivered determination, not an execution failure."""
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
        status=ContextStatus.schema_error,
        error_detail="both attempts exhausted",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


def _extraction_error_context_result() -> ContextReviewerResult:
    """A Gate-1-accepted attachment whose bytes could not be parsed server-side
    (corrupt/unreadable .docx or .rtf) — user-fault per PRD 4a/PRD 11, but per
    Nicky's PR #271 review arbitration, the rate-limit slot is still refunded."""
    return ContextReviewerResult(
        context_approved=False,
        reasoning_summary="Attachment text extraction failed; the submission could not be read.",
        status=ContextStatus.extraction_error,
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


async def _always_clean_reviewer(category, reviewer, inp, timeout_s) -> ReviewerResult:
    return _clean_result(category)


def _parse_sse_events(chunks: list[str]) -> list[tuple[str, dict]]:
    events = []
    for chunk in chunks:
        lines = chunk.strip("\n").split("\n")
        event = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((event, data))
    return events


async def test_context_reviewer_execution_failure_refunds_the_reservation():
    """Issue #266's Ask names 'context-reviewer execution failure' as a case that
    must not cost the user a critique."""
    release_mock = AsyncMock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=_reserved_status())), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_failed_context_result()),
         ), \
         patch.object(dispatcher_mod, "release_increment", release_mock):
        user_id = uuid4()
        chunks = [c async for c in dispatcher_mod.dispatch(_make_input(user_id), pool="pool-sentinel")]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "error"
    release_mock.assert_awaited_once_with("pool-sentinel", user_id, _RESERVED_DAY)


async def test_extraction_error_refunds_the_reservation():
    """Nicky's PR #271 review arbitration: extraction_error (a Gate-1-accepted
    attachment that failed server-side parsing) is user-fault for logging/
    alerting purposes (PRD 4a/PRD 11), but still refunds the rate-limit slot,
    same as the other context-reviewer execution-failure paths. Canonical
    behavior — issue #273 tracks updating PRD 4a's prose to match."""
    release_mock = AsyncMock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=_reserved_status())), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_extraction_error_context_result()),
         ), \
         patch.object(dispatcher_mod, "release_increment", release_mock):
        user_id = uuid4()
        chunks = [c async for c in dispatcher_mod.dispatch(_make_input(user_id), pool="pool-sentinel")]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "error"
    release_mock.assert_awaited_once_with("pool-sentinel", user_id, _RESERVED_DAY)


async def test_all_reviewers_failed_refunds_the_reservation():
    """Issue #266's Ask names 'an all-reviewers-failed run' as a case that must
    not cost the user a critique."""
    release_mock = AsyncMock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=_reserved_status())), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_approved_context_result()),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "write_reviewer_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", _always_failing_reviewer), \
         patch.object(dispatcher_mod, "fail_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "release_increment", release_mock):
        user_id = uuid4()
        chunks = [c async for c in dispatcher_mod.dispatch(_make_input(user_id), pool="pool-sentinel")]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "review_failed"
    release_mock.assert_awaited_once_with("pool-sentinel", user_id, _RESERVED_DAY)


async def test_unexpected_exception_refunds_the_reservation_and_still_propagates():
    """Issue #266's Ask names 'an unexpected exception like DB schema drift /
    connection-pooler failure' as a case that must not cost the user a critique
    — and the refund must not swallow the underlying crash (best-effort refund,
    not a substitute for surfacing the real failure)."""
    release_mock = AsyncMock()
    boom = RuntimeError("simulated schema drift")

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=_reserved_status())), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_approved_context_result()),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock(side_effect=boom)), \
         patch.object(dispatcher_mod, "release_increment", release_mock):
        user_id = uuid4()
        agen = dispatcher_mod.dispatch(_make_input(user_id), pool="pool-sentinel")
        raised = None
        try:
            async for _ in agen:
                pass
        except RuntimeError as exc:
            raised = exc

    assert raised is boom, "the refund must not mask the underlying crash"
    release_mock.assert_awaited_once_with("pool-sentinel", user_id, _RESERVED_DAY)


async def test_context_rejected_keeps_the_charge():
    """A content rejection is a delivered determination that consumed a real
    API call — PRD 8 charges 'every accepted submission' (i.e. every attempt
    that passed the rate-limit gate), so this must NOT refund."""
    release_mock = AsyncMock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=_reserved_status())), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_rejected_context_result()),
         ), \
         patch.object(dispatcher_mod, "release_increment", release_mock):
        chunks = [c async for c in dispatcher_mod.dispatch(_make_input(uuid4()), pool="pool-sentinel")]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "context_rejected"
    release_mock.assert_not_awaited()


async def test_successful_report_keeps_the_charge():
    """A delivered report is genuine usage — PRD 8 charges every accepted
    submission, and issue #266 only exempts server-side failures. Must NOT
    refund."""
    release_mock = AsyncMock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=_reserved_status())), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_approved_context_result()),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "write_reviewer_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", _always_clean_reviewer), \
         patch.object(dispatcher_mod, "finalize_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "render_report_html", Mock(return_value="<html></html>")), \
         patch.object(dispatcher_mod, "upload_report_html", AsyncMock(return_value=None)), \
         patch.object(dispatcher_mod, "session_store", SessionStore()), \
         patch.object(dispatcher_mod, "release_increment", release_mock):
        chunks = [c async for c in dispatcher_mod.dispatch(_make_input(uuid4()), pool="pool-sentinel")]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "report"
    release_mock.assert_not_awaited()


async def test_rate_limited_rejection_never_attempts_a_refund():
    """A request blocked at the rate-limit gate itself was never reserved —
    there is nothing to release, and release_increment must not be called."""
    release_mock = AsyncMock()
    over_limit_status = RateLimitStatus(
        limit=10, used=10, remaining=0,
        resets_at=datetime(2026, 9, 7, tzinfo=timezone.utc),
    )

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=None)), \
         patch.object(dispatcher_mod, "log_rate_limited", AsyncMock()), \
         patch.object(dispatcher_mod, "get_status", AsyncMock(return_value=over_limit_status)), \
         patch.object(dispatcher_mod, "release_increment", release_mock):
        chunks = [c async for c in dispatcher_mod.dispatch(_make_input(uuid4()), pool="pool-sentinel")]

    events = _parse_sse_events(chunks)
    assert events[-1][0] == "error" and events[-1][1]["code"] == "rate_limited"
    release_mock.assert_not_awaited()
