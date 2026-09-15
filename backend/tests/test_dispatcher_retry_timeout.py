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

RESOLVED DISCREPANCY (was: issue #55, closed by PR #146): PRD 4 groups
timeout with api_error/schema_error as retryable ("API error (5xx/timeout)...
single immediate retry", "time out on **both** attempts"). Before PR #146,
`_run_reviewer_with_timeout` returned immediately on a first-attempt
`asyncio.TimeoutError` without ever reaching the retry path, so the two tests
below (still named `..._per_prd4` / `..._is_not_marked_unavailable`) failed
against `main`. They are unchanged here — same assertions as when they were
written as falsifying tests — and now pass because the dispatcher was fixed,
not because the tests were weakened. They remain as regression coverage for
the fix.

PRD 4a ("Structured Output Contract" cross-reference, "PRD 4 (Async
Dispatch) ... applies retry logic") states the same dispatcher retry policy
governs the Phase 1 context reviewer, not just the seven Phase 2 critique
reviewers. PR #146 extended its timeout fix to
`_run_context_reviewer_with_timeout` (`_CONTEXT_RETRYABLE_STATUSES`) as a
"deliberate near-duplicate" of the critique-reviewer path. That mirrored
behavior had no direct test coverage before this file — the tests below
under "Context reviewer" close that gap.

RESOLVED DISCREPANCY (was: issue #211, closed by PR #238): CPO arbitration
(2026-09-13) of PRD 4's §Failure Isolation vs §Structured Output Contract
contradiction requires the terminal status on a double reviewer failure to
reflect the *final attempt's* actual failure type (timeout/schema_error/
api_error), not a hardcoded api_error. Before PR #238, both
`_run_reviewer_with_timeout` and its context twin collapsed every double
non-timeout failure to api_error regardless of the real cause. The
schema_error-terminal tests below (both the critique-reviewer and
context-reviewer versions) are unchanged from when they were written as
falsifying tests and now pass because the dispatcher was fixed, not because
the tests were weakened.

REDUCED-EFFORT TIMEOUT RETRY (issue #253): the single retry after a *timeout*
runs at `settings.reviewer_fallback_effort` via `reviewer.review(inp,
effort=...)` rather than repeating the identical call — on the 2026-09-14
staging smoke test every timed-out lane also timed out on its identical retry.
The api_error/schema_error retry still repeats the call at the normal effort
(no `effort` keyword passed, so a reviewer that never takes it keeps working).
A fallback success is stamped `<backend>-fallback-<effort>` on
`reviewer_backend` and noted in `error_detail`. The tests under "Reduced-effort
timeout retry" pin that policy for both reviewer paths.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.config import settings
from app.dispatcher import dispatcher as dispatcher_mod
from app.models.input import RawSubmissionInput
from app.models.output import (
    ContextReviewerResult,
    ContextStatus,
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
    `asyncio.wait_for`, simulating a hung reviewer. Records the `effort`
    keyword it was called with (None when the dispatcher passed none)."""

    def __init__(self, behaviors: list):
        self._behaviors = list(behaviors)
        self.calls = 0
        self.efforts: list[str | None] = []
        self.prompt_hash = "fakehash123"

    async def review(self, inp: CritiqueReviewerInput, *, effort: str | None = None) -> ReviewerResult:
        behavior = self._behaviors[self.calls]
        self.calls += 1
        self.efforts.append(effort)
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
    # Both attempts are api_error so the terminal-status assertion is unambiguous
    # under the CPO's 2026-09-13 schema_error/api_error distinction (final
    # attempt's failure type wins). The malformed-output terminal case is pinned
    # separately in test_double_schema_error_is_terminal_schema_error_not_api_error.
    # This test's own invariant is that BOTH failure reasons survive in error_detail.
    reviewer = _ScriptedReviewer([
        _result(ReviewerStatus.api_error, error_detail="first call: 503"),
        _result(ReviewerStatus.api_error, error_detail="second call: 502"),
    ])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ReviewerStatus.api_error
    assert "first call: 503" in result.error_detail
    assert "second call: 502" in result.error_detail


# Regression test for the fix landed in PR #238 (issue #211). Assertions are
# unchanged from when this was a failing falsifying test — see the module
# docstring's "RESOLVED DISCREPANCY" note.
async def test_double_schema_error_is_terminal_schema_error_not_api_error():
    """CPO arbitration (2026-09-13) on PRD 4's internal contradiction: the persisted
    terminal status must distinguish a malformed/validation failure (schema_error)
    from an API/refusal failure (api_error). A reviewer failing Pydantic/JSON
    validation on BOTH attempts is unambiguously a schema_error case — no API
    component — so the terminal reviewer_log row must read schema_error."""
    reviewer = _ScriptedReviewer([
        _result(ReviewerStatus.schema_error, error_detail="attempt 1: bad enum"),
        _result(ReviewerStatus.schema_error, error_detail="attempt 2: missing field"),
    ])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ReviewerStatus.schema_error


# Regression test for the fix landed in PR #146 (issue #55). Assertions are
# unchanged from when this was a failing falsifying test — see the module
# docstring's "RESOLVED DISCREPANCY" note.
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


# Regression test for the fix landed in PR #146 (issue #55). Assertions are
# unchanged from when this was a failing falsifying test — see the module
# docstring's "RESOLVED DISCREPANCY" note.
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


# ── Reduced-effort timeout retry (issue #253) ─────────────────────────────────

async def test_timeout_retry_runs_at_fallback_effort_and_stamps_the_backend():
    """After a first-attempt timeout the single retry must be the cheaper call
    (effort=settings.reviewer_fallback_effort), and a success on that path must
    be visible in reviewer_log: `-fallback-<effort>` on reviewer_backend and the
    effort named in error_detail. A lane that ran degraded is not the same as a
    lane that ran normally, and the log row is the only place that distinction
    lives today."""
    reviewer = _ScriptedReviewer(["timeout", _result(ReviewerStatus.success)])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=0.05
    )

    assert reviewer.efforts == [None, settings.reviewer_fallback_effort]
    assert result.status == ReviewerStatus.success
    assert result.reviewer_backend == f"test-fallback-{settings.reviewer_fallback_effort}"
    assert f"fallback effort={settings.reviewer_fallback_effort}" in result.error_detail
    assert "Succeeded on retry" in result.error_detail
    assert "Timed out after 0.05s" in result.error_detail


async def test_api_error_retry_keeps_the_normal_effort_and_backend():
    """Only a timeout earns the fallback: api_error/schema_error are transient,
    not slow, so their retry repeats the identical call with no effort override
    and leaves reviewer_backend untouched."""
    reviewer = _ScriptedReviewer([
        _result(ReviewerStatus.api_error, error_detail="first call: 503"),
        _result(ReviewerStatus.success),
    ])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=5
    )

    assert reviewer.efforts == [None, None]
    assert result.reviewer_backend == "test"
    assert "fallback" not in result.error_detail


async def test_double_timeout_error_detail_names_the_fallback_effort():
    """When even the cheaper retry times out, the terminal row must say so — the
    error_detail is how a `SELECT error_detail FROM reviewer_log` groups the
    failure modes, so it has to distinguish 'identical retry timed out' (the
    pre-#253 world) from 'fallback-effort retry timed out'."""
    reviewer = _ScriptedReviewer(["timeout", "timeout"])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=0.05
    )

    assert reviewer.efforts == [None, settings.reviewer_fallback_effort]
    assert result.status == ReviewerStatus.timeout
    assert "Timed out on retry after 0.05s" in result.error_detail
    assert f"fallback effort={settings.reviewer_fallback_effort}" in result.error_detail
    assert result.reviewer_backend == f"{settings.reviewer_model}-timeout"


class _LegacyReviewer:
    """A reviewer written against the pre-#253 protocol: `review(inp)` with no
    `effort` keyword. Normal attempts and non-timeout retries must keep working
    for it, because the dispatcher only passes `effort` on the timeout path."""

    def __init__(self, behaviors: list):
        self._behaviors = list(behaviors)
        self.calls = 0
        self.prompt_hash = "legacyhash"

    async def review(self, inp: CritiqueReviewerInput) -> ReviewerResult:
        behavior = self._behaviors[self.calls]
        self.calls += 1
        return behavior


async def test_reviewer_without_effort_keyword_still_works_on_non_timeout_paths():
    reviewer = _LegacyReviewer([
        _result(ReviewerStatus.schema_error, error_detail="first call: bad enum"),
        _result(ReviewerStatus.success),
    ])

    result = await dispatcher_mod._run_reviewer_with_timeout(
        ReviewerCategory.measurement, reviewer, _input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ReviewerStatus.success


# ── Context reviewer (PRD 4a mirrors PRD 4's retry policy) ──────────────────
#
# `_run_context_reviewer_with_timeout` / `_CONTEXT_RETRYABLE_STATUSES` are a
# "deliberate near-duplicate" (PR #146's own description) of
# `_run_reviewer_with_timeout` / `_RETRYABLE_STATUSES` above, extended by the
# same PR to retry a first-attempt timeout instead of treating it as
# terminal. PRD 4a says PRD 4 "applies retry logic" to the context reviewer,
# so the same falsifying scenarios apply here. This path had no direct test
# coverage before this file.
#
# The timeout-specific scenarios below were added alongside PR #146/#148.
# The non-timeout retryable statuses (`_CONTEXT_RETRYABLE_STATUSES` =
# {api_error, schema_error}) mirror `_RETRYABLE_STATUSES` above but had no
# tests of their own until the block at the bottom of this file — flagged as
# the remaining gap on issue #43 after PR #148 landed.

def _context_input() -> RawSubmissionInput:
    return RawSubmissionInput(pasted_text="A perfectly ordinary pasted analysis, well over the minimum length.")


class _ScriptedContextReviewer:
    """Same scripted-behavior fake as `_ScriptedReviewer`, for the context
    reviewer's `review(RawSubmissionInput) -> ContextReviewerResult`
    signature."""

    def __init__(self, behaviors: list):
        self._behaviors = list(behaviors)
        self.calls = 0
        self.efforts: list[str | None] = []
        self.prompt_hash = "fakehash123"

    async def review(self, inp: RawSubmissionInput, *, effort: str | None = None) -> ContextReviewerResult:
        behavior = self._behaviors[self.calls]
        self.calls += 1
        self.efforts.append(effort)
        if behavior == "timeout":
            await asyncio.sleep(10)
            raise AssertionError("scripted timeout was not cancelled by the caller's wait_for")
        return behavior


def _context_success() -> ContextReviewerResult:
    now = datetime.now(timezone.utc)
    return ContextReviewerResult(
        context_approved=True,
        analysis_domain="marketing",
        analysis_type="observational",
        reasoning_summary="ok",
        status=ContextStatus.success,
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend="test",
    )


def _context_error(status: ContextStatus, error_detail: str) -> ContextReviewerResult:
    now = datetime.now(timezone.utc)
    return ContextReviewerResult(
        context_approved=False,
        reasoning_summary="ok",
        status=status,
        error_detail=error_detail,
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend="test",
    )


async def test_context_reviewer_timeout_on_first_attempt_is_retried_once_per_prd4():
    """PRD 4 Failure Isolation, applied to the context reviewer per PRD 4a:
    a single timeout must trigger exactly one more attempt before the gate
    is given up on, not an immediate terminal timeout."""
    reviewer = _ScriptedContextReviewer(["timeout", "timeout"])

    result = await dispatcher_mod._run_context_reviewer_with_timeout(
        reviewer, _context_input(), timeout_s=0.05
    )

    assert reviewer.calls == 2, (
        f"expected 2 attempts before giving up on a timing-out context reviewer per PRD 4, got {reviewer.calls}"
    )
    assert result.status == ContextStatus.timeout
    assert result.context_approved is False


async def test_context_reviewer_that_times_out_once_then_succeeds_is_not_marked_unavailable():
    """PRD 4 Edge Cases, applied to the context reviewer: a transient
    timeout followed by a clean retry must produce that clean result, not a
    terminal failure that would reject the submission outright."""
    reviewer = _ScriptedContextReviewer(["timeout", _context_success()])

    result = await dispatcher_mod._run_context_reviewer_with_timeout(
        reviewer, _context_input(), timeout_s=0.05
    )

    assert reviewer.calls == 2
    assert result.status == ContextStatus.success
    assert result.context_approved is True
    assert "Succeeded on retry" in result.error_detail


async def test_context_reviewer_both_attempts_timing_out_records_both_reasons():
    """Mirrors `test_both_attempts_fail_marks_category_unavailable_with_both_reasons`
    for the context reviewer: the terminal result must note it timed out on
    the retry specifically (not just "failed"), per the distinct `timeout`
    status PRD 4 requires when *both* attempts time out."""
    reviewer = _ScriptedContextReviewer(["timeout", "timeout"])

    result = await dispatcher_mod._run_context_reviewer_with_timeout(
        reviewer, _context_input(), timeout_s=0.05
    )

    assert result.status == ContextStatus.timeout
    assert "Timed out on retry after 0.05s" in result.error_detail
    assert "Initial failure" in result.error_detail


async def test_context_reviewer_timeout_retry_runs_at_fallback_effort_and_stamps_the_backend():
    """Context-reviewer twin of
    `test_timeout_retry_runs_at_fallback_effort_and_stamps_the_backend`: the gate
    gets the same reduced-effort retry after a timeout (issue #253), recorded the
    same way on context_log."""
    reviewer = _ScriptedContextReviewer(["timeout", _context_success()])

    result = await dispatcher_mod._run_context_reviewer_with_timeout(
        reviewer, _context_input(), timeout_s=0.05
    )

    assert reviewer.efforts == [None, settings.reviewer_fallback_effort]
    assert result.status == ContextStatus.success
    assert result.context_approved is True
    assert result.reviewer_backend == f"test-fallback-{settings.reviewer_fallback_effort}"
    assert f"fallback effort={settings.reviewer_fallback_effort}" in result.error_detail


async def test_context_reviewer_retry_once_on_api_error_then_succeeds():
    """PRD 4 (via PRD 4a's 'applies retry logic' cross-reference): 'On API
    error ... the dispatcher performs a single immediate retry.' Mirrors
    `test_retry_once_on_api_error_then_succeeds` for the context reviewer —
    a first-attempt api_error must not be terminal if the retry succeeds."""
    reviewer = _ScriptedContextReviewer([
        _context_error(ContextStatus.api_error, "first call: connection reset"),
        _context_success(),
    ])

    result = await dispatcher_mod._run_context_reviewer_with_timeout(
        reviewer, _context_input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ContextStatus.success
    assert result.context_approved is True
    assert "connection reset" in result.error_detail
    assert "Succeeded on retry" in result.error_detail


async def test_context_reviewer_retry_once_on_schema_error_then_succeeds():
    """Same retry-once contract for schema_error (Pydantic validation
    failure), mirroring `test_retry_once_on_schema_error_then_succeeds`."""
    reviewer = _ScriptedContextReviewer([
        _context_error(ContextStatus.schema_error, "first call: missing required field"),
        _context_success(),
    ])

    result = await dispatcher_mod._run_context_reviewer_with_timeout(
        reviewer, _context_input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ContextStatus.success
    assert "missing required field" in result.error_detail


async def test_context_reviewer_both_attempts_fail_marks_terminal_with_both_reasons():
    """PRD 4: 'On second failure the row is logged with status = api_error
    and the category is marked unavailable.' Mirrors
    `test_both_attempts_fail_marks_category_unavailable_with_both_reasons` —
    both failure reasons must be recorded, not just the last one, and
    `context_approved` must be False so the submission doesn't silently
    proceed past a gate that never actually ran to completion."""
    # Both attempts are api_error so the terminal-status assertion is unambiguous
    # under the CPO's 2026-09-13 schema_error/api_error distinction (final
    # attempt's failure type wins). The malformed-output terminal case is pinned
    # separately in test_context_reviewer_double_schema_error_is_terminal_schema_error_not_api_error.
    # This test's own invariant is that BOTH failure reasons survive in error_detail.
    reviewer = _ScriptedContextReviewer([
        _context_error(ContextStatus.api_error, "first call: 503"),
        _context_error(ContextStatus.api_error, "second call: 502"),
    ])

    result = await dispatcher_mod._run_context_reviewer_with_timeout(
        reviewer, _context_input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ContextStatus.api_error
    assert result.context_approved is False
    assert "first call: 503" in result.error_detail
    assert "second call: 502" in result.error_detail


# Regression test for the fix landed in PR #238 (issue #211) — the context-reviewer
# twin of test_double_schema_error_is_terminal_schema_error_not_api_error. See the
# module docstring's "RESOLVED DISCREPANCY" note.
async def test_context_reviewer_double_schema_error_is_terminal_schema_error_not_api_error():
    """CPO arbitration (2026-09-13) on PRD 4's internal contradiction, applied to the
    context reviewer via PRD 4a's cross-reference: a context reviewer failing
    Pydantic/JSON validation on BOTH attempts is unambiguously a schema_error case,
    so the terminal context_log row must read schema_error, not api_error."""
    reviewer = _ScriptedContextReviewer([
        _context_error(ContextStatus.schema_error, "attempt 1: bad enum"),
        _context_error(ContextStatus.schema_error, "attempt 2: missing field"),
    ])

    result = await dispatcher_mod._run_context_reviewer_with_timeout(
        reviewer, _context_input(), timeout_s=5
    )

    assert reviewer.calls == 2
    assert result.status == ContextStatus.schema_error
    assert result.context_approved is False
