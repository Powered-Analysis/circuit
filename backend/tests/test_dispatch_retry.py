"""Tier 2 — dispatcher retry/timeout policy (PRD 4), driven by a scripted fake
reviewer. No real Anthropic client and no database — just the orchestration logic
in `_run_reviewer_with_timeout`.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.dispatcher.dispatcher import _run_reviewer_with_timeout
from app.models.output import ReviewerCategory, ReviewerResult, ReviewerStatus

CATEGORY = ReviewerCategory.measurement
TIMEOUT_S = 0.05  # keep the timeout tests fast; the reviewer sleeps well past this


def _result(status: ReviewerStatus, **kw) -> ReviewerResult:
    now = datetime.now(timezone.utc)
    return ReviewerResult(
        category=CATEGORY, status=status,
        started_at=now, completed_at=now, latency_ms=1,
        reviewer_backend="claude-opus-4-8", **kw,
    )


class ScriptedReviewer:
    """Each entry in `script` is either a ReviewerResult (returned immediately on that
    call) or a positive float (seconds to sleep before returning — used to force a
    real `asyncio.wait_for` timeout instead of faking one)."""

    def __init__(self, script, prompt_hash="scripted-hash"):
        self._script = list(script)
        self.prompt_hash = prompt_hash
        self.calls = 0

    async def review(self, inp):
        step = self._script[self.calls]
        self.calls += 1
        if isinstance(step, (int, float)):
            await asyncio.sleep(step)
            raise AssertionError("sleep outlasted the timeout but wasn't cancelled")
        return step


async def test_clean_first_attempt_is_returned_as_is():
    success = _result(ReviewerStatus.success, findings=[])
    reviewer = ScriptedReviewer([success])

    result = await _run_reviewer_with_timeout(CATEGORY, reviewer, None, timeout_s=1)

    assert result is success
    assert reviewer.calls == 1


async def test_retryable_failure_then_success_notes_the_initial_failure():
    failure = _result(ReviewerStatus.api_error, error_detail="boom")
    success = _result(ReviewerStatus.success, findings=[])
    reviewer = ScriptedReviewer([failure, success])

    result = await _run_reviewer_with_timeout(CATEGORY, reviewer, None, timeout_s=1)

    assert result.status == ReviewerStatus.success
    assert "Succeeded on retry" in result.error_detail
    assert "boom" in result.error_detail
    assert reviewer.calls == 2


async def test_both_attempts_failing_is_terminal_api_error():
    failure1 = _result(ReviewerStatus.api_error, error_detail="first boom")
    failure2 = _result(ReviewerStatus.schema_error, error_detail="second boom")
    reviewer = ScriptedReviewer([failure1, failure2])

    result = await _run_reviewer_with_timeout(CATEGORY, reviewer, None, timeout_s=1)

    assert result.status == ReviewerStatus.api_error
    assert "first boom" in result.error_detail
    assert "second boom" in result.error_detail
    assert result.prompt_hash == reviewer.prompt_hash
    assert reviewer.calls == 2


async def test_first_attempt_timeout_is_terminal_with_no_retry():
    # PRD 4: timeout is terminal — a hung reviewer shouldn't eat double the budget.
    reviewer = ScriptedReviewer([TIMEOUT_S * 4])

    result = await _run_reviewer_with_timeout(CATEGORY, reviewer, None, timeout_s=TIMEOUT_S)

    assert result.status == ReviewerStatus.timeout
    assert reviewer.calls == 1
    assert result.prompt_hash == reviewer.prompt_hash


async def test_retry_timeout_notes_the_initial_failure():
    failure = _result(ReviewerStatus.api_error, error_detail="first boom")
    reviewer = ScriptedReviewer([failure, TIMEOUT_S * 4])

    result = await _run_reviewer_with_timeout(CATEGORY, reviewer, None, timeout_s=TIMEOUT_S)

    assert result.status == ReviewerStatus.timeout
    assert "first boom" in result.error_detail
    assert reviewer.calls == 2


async def test_prompt_hash_falls_back_to_none_for_a_reviewer_without_one():
    class NoHashReviewer:
        async def review(self, inp):
            await asyncio.sleep(TIMEOUT_S * 4)

    result = await _run_reviewer_with_timeout(
        CATEGORY, NoHashReviewer(), None, timeout_s=TIMEOUT_S
    )

    assert result.status == ReviewerStatus.timeout
    assert result.prompt_hash is None
