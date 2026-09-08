"""
Dispatcher retry/timeout policy (PRD 4) — falsifying tests written from spec,
independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd4_async_agent_dispatch_layer.md

  - Structured Output Contract: "On API error (5xx/timeout), `stop_reason:
    refusal`, or Pydantic validation failure, the dispatcher performs a single
    immediate retry. ... On second failure the row is logged with
    `status = api_error` and the category is marked unavailable."
  - Failure Isolation: "Reviewer timeout: 120 seconds per reviewer attempt...
    Categories that time out on both attempts are marked unavailable;
    aggregation continues with remaining results."
  - Edge Cases: "Reviewer timeout — retried once like any other reviewer
    failure; a category that times out on both attempts is marked unavailable
    and the report continues with remaining findings."

This backlog item is tracked at the SDET level via issue #43 (test-debt
backlog, item 2: "PRD 4 — dispatcher retry/timeout policy ... a scripted fake
reviewer, no real API calls"). No governing feature PR/issue closes this
directly since the dispatcher's retry/timeout machinery predates the SDET
loop; expected behavior is derived from PRD 4 alone, exercised directly
against `app.dispatcher.dispatcher._run_reviewer_with_timeout` with a scripted
fake reviewer (no network boundary crossed, nothing to mock).

SPEC-VS-CODE DISCREPANCY (see also issue #55, already filed and
Nicky-ratified as a conformance gap, "cycle"-labeled and groomed for the
engineer): PRD 4 groups timeout with api_error/schema_error as retryable
("API error (5xx/timeout)... single immediate retry", "time out on **both**
attempts"), but `dispatcher.py`'s `_RETRYABLE_STATUSES = {api_error,
schema_error}` excludes timeout, and `_run_reviewer_with_timeout` returns
immediately on a first-attempt `asyncio.TimeoutError` without ever reaching
the retry path — a category can be marked unavailable after a single
timeout, not two. The two tests below marked DISCREPANCY are left failing,
not weakened or xfail-suppressed, per the SDET charter; they will pass once
issue #55 is implemented.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from app.dispatcher import dispatcher as dispatcher_mod
from app.models.output import (
    ExtractedContext,
    CritiqueReviewerInput,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
)


def _input() -> CritiqueReviewerInput:
    return CritiqueReviewerInput(
        request_id=uuid4(),
        pasted_text="A perfectly ordinary pasted analysis, well over the minimum length.",
        analysis_domain="marketing",
        analysis_type="observational",
        extracted_context=ExtractedContext(),
    )


def _result(status: ReviewerStatus, error_detail: str | None = None) -> ReviewerResult:
    now = datetime.now(timezone.utc)
    return ReviewerResult(
        category=ReviewerCategory.measurement,
        status=status,
        error_detail=error_detail,
        reasoning_summary="ok" if status in (ReviewerStatus.success, ReviewerStatus.no_findings) else None,
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend="test",
    )


class _ScriptedReviewer:
    """A fake reviewer whose `review()` replays a fixed script of behaviors,
    one per call — either a `ReviewerResult` to return, or the sentinel
    `"timeout"` to sleep past whatever timeout the caller passes to
    `asyncio.wait_for`, simulating a hung reviewer."""

    def __init__(self, behaviors: list):
        self._behaviors = list(behaviors)
        self.calls = 0
        self.prompt_hash = "fakehash123"

    async def review(self, inp: CritiqueReviewerInput) -> ReviewerResult:
        behavior = self._behaviors[self.calls]
        self.calls += 1
        if behavior == "timeout":
            await asyncio.sleep(10)
            raise AssertionError("scripted timeout was not cancelled by the caller's wait_for")
        return behavior


async def test_retry_once_on_api_error_then_succeeds():
    """PRD 4: 'On API error ... the dispatcher performs a single immediate
    retry.' A first-attempt api_error must not be terminal if the retry
    succeeds."""
    reviewer = _ScriptedReviewer([
        _result(ReviewerStatus.api_error, error_detail="first call: connection reset"),
        _result(ReviewerStatus.success),
    ])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ReviewerStatus.success
    assert "connection reset" in result.error_detail
    assert "Succeeded on retry" in result.error_detail


async def test_retry_once_on_schema_error_then_succeeds():
    """Same retry-once contract for schema_error (Pydantic validation
    failure), the other named retryable condition in PRD 4."""
    reviewer = _ScriptedReviewer([
        _result(ReviewerStatus.schema_error, error_detail="first call: missing required field"),
        _result(ReviewerStatus.success),
    ])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ReviewerStatus.success
    assert "missing required field" in result.error_detail


async def test_both_attempts_fail_marks_category_unavailable_with_both_reasons():
    """PRD 4: 'On second failure the row is logged with status = api_error
    and the category is marked unavailable.' Both failure reasons must be
    recorded, not just the last one — the first is otherwise lost."""
    reviewer = _ScriptedReviewer([
        _result(ReviewerStatus.api_error, error_detail="first call: 503"),
        _result(ReviewerStatus.schema_error, error_detail="second call: bad enum"),
    ])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ReviewerStatus.api_error
    assert "first call: 503" in result.error_detail
    assert "second call: bad enum" in result.error_detail


# SPEC-VS-CODE DISCREPANCY (issue #55): dispatcher.py's _RETRYABLE_STATUSES
# excludes timeout, so a first-attempt asyncio.TimeoutError returns
# immediately without a second attempt, contradicting PRD 4's "time out on
# both attempts" / "(5xx/timeout) ... single immediate retry". Do not weaken
# this test to match single-attempt behavior; the fix is to retry timeout
# like any other failure, per issue #55 (already filed and ratified).
async def test_reviewer_timeout_on_first_attempt_is_retried_once_per_prd4():
    """PRD 4 Failure Isolation: 'Categories that time out on both attempts
    are marked unavailable.' A single timeout must trigger exactly one more
    attempt before the category is given up on."""
    reviewer = _ScriptedReviewer(["timeout", "timeout"])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=0.05
    )

    assert reviewer.calls == 2, (
        f"expected 2 attempts before giving up on a timing-out reviewer per PRD 4, got {reviewer.calls}"
    )
    assert result.status == ReviewerStatus.timeout


# SPEC-VS-CODE DISCREPANCY (issue #55): same root cause as the test above —
# a first-attempt timeout never reaches the retry path, so a reviewer that
# times out once and would have succeeded on retry is wrongly marked
# unavailable instead of returning the retry's result. Do not weaken.
async def test_reviewer_that_times_out_once_then_succeeds_is_not_marked_unavailable():
    """PRD 4 Edge Cases: timeout is 'retried once like any other reviewer
    failure' — a transient timeout followed by a clean retry must produce
    that clean result, not a terminal unavailable status."""
    reviewer = _ScriptedReviewer(["timeout", _result(ReviewerStatus.success)])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=0.05
    )

    assert reviewer.calls == 2
    assert result.status == ReviewerStatus.success
