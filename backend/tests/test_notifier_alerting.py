"""
PRD 11 (Error Logging & Dev Notification) — the `Notifier` class in
`app/notifier.py`, tested independently of its implementation.

Governing spec: refs/circuit-prds/v1/prd11_error_logging_dev_notification.md

Governing issue: #19 ("C09: PRD 11 alerting") carries no checkbox-style
acceptance criteria of its own beyond "PRD: PRD 11" — it defers entirely to
the PRD, so expected behavior below is derived directly from PRD 11's
Functional Requirements / Edge Cases sections rather than from an issue
checklist. Governing PR: #168.

Quotes exercised below:
  - Failure Detection & Classification: "Explicit non-errors (never alert):
    reviewer_log.status = no_findings ... status = inconclusive ... a
    correct gate rejection, not a failure."
  - Severity Tiers: "Single-reviewer failure ... Normal-priority alert,
    subject to throttling." / "Submission-fatal failure ... High-priority
    alert, exempt from throttling (always delivered)." / "Systemic failure
    — the same reviewer category fails across multiple submissions within a
    short window ... The classifier additionally treats `api_error` firing
    across all reviewers simultaneously as a distinct systemic signature."
  - Notification Emission: "Emission is best-effort and non-blocking ... A
    notifier failure ... must never propagate into the review flow."
  - Alert Payload: "Each alert includes, at minimum: request_id, the
    failing surface (`category` for critique reviewers, or "context
    reviewer"), `status`, `error_detail` ..., attempt count, `model_version`
    / `reviewer_backend`, and a timestamp."
  - Throttling & Deduplication: "Normal-priority alerts are deduplicated by
    (surface, status) within a rolling window ... High-priority alerts
    ... bypass dedup and are always delivered."
  - Mute / Tuning Control: "An environment variable to globally mute
    alerts ..."
  - Self-Failure Logging: "It does not retry aggressively — best-effort,
    one retry at most."
  - PRD 4: "the dispatcher performs a single immediate retry" — a terminal
    reviewer/context failure is therefore always exactly 2 attempts.

Mocked at the `httpx.AsyncClient` boundary (PRD 11's own external-call
boundary, the equivalent of the `messages.create` convention for the
Anthropic SDK) — never deeper.

The systemic-pattern threshold constants (`_SYSTEMIC_CATEGORY_SUBMISSIONS`,
`_SYSTEMIC_TOTAL_FAILURES`) are v1-calibrated implementation numbers, not
spec'd values ("v1 starts with these recommended thresholds and calibrates
them against real failure rates once live") — tests parametrize off the
constants themselves so they assert the qualitative threshold *behavior*,
not a magic number that recalibration would break.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest

from app import notifier as notifier_mod
from app.notifier import FailureEvent, Notifier
from app.models.output import (
    ContextReviewerResult,
    ContextStatus,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
)

WEBHOOK = "https://hooks.example.test/services/T00/B00/xxx"


# ── Fake Slack transport (mocks at the httpx.AsyncClient boundary) ─────────

class _FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code


class _FakeAsyncClient:
    def __init__(self, recorder: "_Recorder"):
        self._recorder = recorder

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def post(self, url, json):
        self._recorder.posts.append(json["text"])
        outcome = self._recorder.outcomes.pop(0) if self._recorder.outcomes else 200
        if isinstance(outcome, BaseException):
            raise outcome
        return _FakeResponse(outcome)


class _Recorder:
    def __init__(self, outcomes=None):
        self.posts: list[str] = []
        self.outcomes = list(outcomes) if outcomes else []


def _install_fake_slack(monkeypatch, outcomes=None) -> _Recorder:
    recorder = _Recorder(outcomes)
    monkeypatch.setattr(notifier_mod.httpx, "AsyncClient", lambda timeout=None: _FakeAsyncClient(recorder))
    return recorder


async def _drain(n: Notifier) -> None:
    """Let already-scheduled, non-sleeping delivery tasks (PRD 11's
    fire-and-forget emission) run to completion, then cancel and reap any
    still-pending throttle-flush timers so a long `window_seconds` in a test
    doesn't hang or leave dangling tasks at teardown. Tests that care about
    the coalesced follow-up itself wait out the (short) window explicitly
    instead of calling this."""
    await asyncio.sleep(0.05)
    pending = [t for t in n._tasks if not t.done()]
    for t in pending:
        t.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)


def _capture_events(n: Notifier):
    """Wrap `n.notify` so the `FailureEvent` each convenience method builds
    can be inspected directly, instead of parsing rendered alert prose."""
    captured: list[FailureEvent] = []
    real_notify = n.notify

    def _wrapped(event):
        captured.append(event)
        return real_notify(event)

    return captured, _wrapped


# ── Fixtures ────────────────────────────────────────────────────────────────

def _reviewer_result(status: ReviewerStatus, *, error_detail: str | None = None, backend="claude-test") -> ReviewerResult:
    now = datetime.now(timezone.utc)
    return ReviewerResult(
        category=ReviewerCategory.outliers,
        status=status,
        error_detail=error_detail,
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend=backend,
    )


def _context_error_result(status: ContextStatus, error_detail: str, backend="claude-test") -> ContextReviewerResult:
    now = datetime.now(timezone.utc)
    return ContextReviewerResult(
        context_approved=False,
        reasoning_summary="stubbed for test",
        status=status,
        error_detail=error_detail,
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend=backend,
    )


# ── Unset / muted config (Technical Considerations, Mute/Tuning Control) ───

async def test_noop_when_webhook_url_unset(monkeypatch):
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url="", muted=False)
    n.reviewer_failed(uuid4(), ReviewerCategory.outliers, _reviewer_result(ReviewerStatus.timeout))
    await _drain(n)
    assert recorder.posts == [], "unset webhook must disable alerting entirely, per .env.example / config.py"


async def test_noop_when_muted_even_for_submission_fatal(monkeypatch):
    """Mute/Tuning Control: 'An environment variable to globally mute
    alerts.' Global must mean global — a muted operator during a load test
    should not get paged even by a submission-fatal event."""
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK, muted=True)
    n.context_failed(uuid4(), _context_error_result(ContextStatus.timeout, "context reviewer timed out"))
    await _drain(n)
    assert recorder.posts == []


# ── Explicit non-errors must never alert (release-blocker edge case) ──────

@pytest.mark.parametrize("status", ["no_findings", "inconclusive"])
async def test_healthy_outcomes_never_alert(monkeypatch, status):
    """Failure Detection & Classification / Edge Cases: a regression that
    alerts on a healthy outcome 'would erode trust in every alert and is a
    release blocker.'"""
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK)
    n.notify(FailureEvent(
        request_id=uuid4(),
        surface="measurement",
        status=status,
        error_detail=None,
        attempt_count=1,
        reviewer_backend="claude-test",
    ))
    await _drain(n)
    assert recorder.posts == []


# ── Alert payload (PRD 11 Alert Payload, P0) ───────────────────────────────

async def test_alert_payload_contains_prd11_minimum_fields(monkeypatch):
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK)
    rid = uuid4()
    occurred_at = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    n.notify(FailureEvent(
        request_id=rid,
        surface="measurement",
        status="timeout",
        error_detail="Anthropic 529 overloaded",
        attempt_count=2,
        reviewer_backend="claude-sonnet-5",
        occurred_at=occurred_at,
    ))
    await _drain(n)

    assert len(recorder.posts) == 1
    text = recorder.posts[0]
    for expected in (str(rid), "measurement", "timeout", "Anthropic 529 overloaded", "claude-sonnet-5", "2"):
        assert expected in text, f"alert payload missing required field {expected!r}: {text!r}"


async def test_context_reviewer_surface_uses_prd_literal_label(monkeypatch):
    """PRD 11 names the context-reviewer surface literally as "context
    reviewer" in the Alert Payload bullet, distinct from a critique
    category's raw `category` value."""
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK)
    n.context_failed(uuid4(), _context_error_result(ContextStatus.api_error, "credential rejected"))
    await _drain(n)
    assert len(recorder.posts) == 1
    assert "context reviewer" in recorder.posts[0]


# ── PRD 4's single-retry contract implies exactly 2 attempts at terminal ──

async def test_attempt_count_is_two_for_reviewer_and_context_failures(monkeypatch):
    """PRD 4: 'the dispatcher performs a single immediate retry' before a
    category/context reviewer is marked terminal — by the time PRD 11 sees
    a terminal failure, it is always exactly 2 attempts."""
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK)
    captured, wrapped = _capture_events(n)
    with patch.object(n, "notify", side_effect=wrapped):
        n.reviewer_failed(uuid4(), ReviewerCategory.outliers, _reviewer_result(ReviewerStatus.timeout))
        n.context_failed(uuid4(), _context_error_result(ContextStatus.schema_error, "bad enum"))
    await _drain(n)

    assert captured[0].attempt_count == 2
    assert captured[0].submission_fatal is False
    assert captured[1].attempt_count == 2
    assert captured[1].submission_fatal is True


# ── Severity tiers / throttling (Throttling & Deduplication, P0) ──────────

async def test_submission_fatal_bypasses_dedup_always_delivered(monkeypatch):
    """'High-priority alerts (submission-fatal, systemic) bypass dedup and
    are always delivered' — two identical submission-fatal events in a row
    must both be delivered, unlike normal-priority ones."""
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK, window_seconds=300)
    result = _context_error_result(ContextStatus.timeout, "context reviewer timed out")
    n.context_failed(uuid4(), result)
    n.context_failed(uuid4(), result)
    await _drain(n)
    assert len(recorder.posts) == 2


async def test_normal_priority_alert_is_deduped_then_coalesced_into_followup(monkeypatch):
    """'Normal-priority alerts are deduplicated by (surface, status) within
    a rolling window ... the first failure alerts immediately; subsequent
    identical failures in the window are coalesced into a running count
    delivered as a single follow-up, not N separate messages.'"""
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK, window_seconds=1)
    n.reviewer_failed(uuid4(), ReviewerCategory.outliers, _reviewer_result(ReviewerStatus.timeout))
    n.reviewer_failed(uuid4(), ReviewerCategory.outliers, _reviewer_result(ReviewerStatus.timeout))
    await asyncio.sleep(0.05)
    assert len(recorder.posts) == 1, "the second identical failure must not alert immediately"

    await asyncio.sleep(1.2)  # let the 1s dedup window close and its flush timer fire
    assert len(recorder.posts) == 2, (
        "expected exactly one immediate alert plus one coalesced follow-up for two "
        f"identical failures inside the dedup window, got {len(recorder.posts)} message(s)"
    )
    await _drain(n)


async def test_distinct_surfaces_are_not_deduped_together(monkeypatch):
    """Dedup key is `(surface, status)` — two different critique categories
    failing must not suppress each other."""
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK, window_seconds=300)
    n.reviewer_failed(uuid4(), ReviewerCategory.outliers, _reviewer_result(ReviewerStatus.timeout))
    n.reviewer_failed(uuid4(), ReviewerCategory.missing_data, _reviewer_result(ReviewerStatus.timeout))
    await _drain(n)
    assert len(recorder.posts) == 2


# ── Self-failure logging (P1): never raise, retry at most once ────────────

async def test_delivery_never_raises_and_retries_at_most_once_on_failure(monkeypatch):
    """'It does not retry aggressively — best-effort, one retry at most.'
    A permanently-down channel must still never raise into the caller."""
    recorder = _install_fake_slack(monkeypatch, outcomes=[
        httpx.ConnectError("connection refused"),
        httpx.ConnectError("connection refused"),
        httpx.ConnectError("connection refused"),
    ])
    n = Notifier(webhook_url=WEBHOOK)
    n.reviewer_failed(uuid4(), ReviewerCategory.outliers, _reviewer_result(ReviewerStatus.timeout))
    await _drain(n)  # must not raise
    assert 1 <= len(recorder.posts) <= 2, (
        f"expected at most one retry (<=2 delivery attempts) per PRD 11 Self-Failure "
        f"Logging, got {len(recorder.posts)}"
    )


# ── Systemic detection (Severity Tiers, P0) ────────────────────────────────

async def test_all_reviewers_failed_flags_all_api_error_signature(monkeypatch):
    """'The classifier additionally treats `api_error` firing across all
    reviewers simultaneously as a distinct systemic signature — the
    Anthropic credential / model-version failure case ... the highest-value
    alert.'"""
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK)
    captured, wrapped = _capture_events(n)
    all_api_error = {
        ReviewerCategory.outliers: _reviewer_result(ReviewerStatus.api_error),
        ReviewerCategory.missing_data: _reviewer_result(ReviewerStatus.api_error),
    }
    mixed = {
        ReviewerCategory.outliers: _reviewer_result(ReviewerStatus.api_error),
        ReviewerCategory.missing_data: _reviewer_result(ReviewerStatus.timeout),
    }
    with patch.object(n, "notify", side_effect=wrapped):
        n.all_reviewers_failed(uuid4(), all_api_error)
        n.all_reviewers_failed(uuid4(), mixed)
    await _drain(n)

    assert captured[0].all_api_error is True
    assert captured[1].all_api_error is False


async def test_systemic_alert_fires_when_one_category_fails_across_many_submissions(monkeypatch):
    """'The same reviewer category fails across multiple submissions within
    a short window' triggers a systemic, high-priority alert distinct from
    the per-submission normal-priority ones."""
    threshold = notifier_mod._SYSTEMIC_CATEGORY_SUBMISSIONS
    recorder = _install_fake_slack(monkeypatch)
    n = Notifier(webhook_url=WEBHOOK, window_seconds=300)

    # One failure per distinct submission avoids the (surface, status) dedup
    # window (which only suppresses identical repeats), isolating the
    # systemic-pattern check from the normal-priority throttle.
    for _ in range(threshold - 1):
        n.reviewer_failed(uuid4(), ReviewerCategory.outliers, _reviewer_result(ReviewerStatus.timeout))
    await _drain(n)
    posts_before = len(recorder.posts)

    n.reviewer_failed(uuid4(), ReviewerCategory.outliers, _reviewer_result(ReviewerStatus.timeout))
    await _drain(n)

    assert len(recorder.posts) > posts_before, (
        f"expected an additional systemic-pattern alert once the same category failed "
        f"across >= {threshold} distinct submissions"
    )
