"""
Non-blocking "reviewed English portion only" review notice — falsifying
tests written from spec and issue, independent of the implementation.

Governing spec:
  - PRD 4a (refs/circuit-prds/v1/prd4a_context_reviewer.md):
    - "`review_notices` (array of enum) — the reviewer's non-blocking
      accept-path output ... v1 defines one value, `english_portion_only` ...
      Empty array on a clean accept (the common case); null on reject."
    - Rejection Criteria / `not_english`: "content in another language is
      set aside like any other rejection-criteria content: if a usable
      English analysis remains, the reviewer accepts it, reviews the
      English portion, and emits the `english_portion_only` review notice
      ... so the partial review is transparent rather than silent."
    - Step 2a canonical copy: "Only the English portion of this submission
      was reviewed. Circuit reviews analyses in English only, so content in
      other languages was set aside and isn't reflected in these findings."
  - PRD 9 (prd9_data_logging_privacy.md), `context_log.review_notices`:
    "text[] (enum values) ... Empty array on a clean accept; null on
    rejection."
  - PRD 10 (prd10_web_application_ui.md), "Review notice (non-blocking)":
    render each `review_notices` value "as a single informational notice at
    the top of the report, above the report-level summary" using the PRD 4a
    Step 2a canonical copy; "Absent entirely when the array is empty."
  - Technical Architecture Spec: the `report` SSE event carries
    `review_notices:[enum]`.

Governing issue: #47 ("Add a non-blocking 'reviewed English portion only'
notice for mixed-language submissions"). Acceptance criteria:
  - "A submission that is mostly non-English but contains a usable English
    analysis is accepted, and the returned result carries a machine-readable
    notice that only the English portion was reviewed."
  - "The notice renders inline, non-blocking, above the critique report."
  - "Purely-English submissions carry no such notice."

Per the SDET independence rule, these tests are derived from PRD 4a/9/10 and
issue #47 only, never from any PR's description or rationale. The context
reviewer is mocked at the `messages.create` boundary (the convention
established in PR #8); `write_context_log` is exercised directly against a
fake `asyncpg` pool (no live Postgres needed to pin the null-vs-empty-array
persistence contract).
"""
from __future__ import annotations

import html
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.dispatcher.aggregator import assemble_report
from app.db.repos.context_log import write_context_log
from app.models.input import RawSubmissionInput
from app.models.output import AssembledReport, ReviewNotice
from app.report_html import render_report_html
from app.reviewers import context_reviewer as ctx_mod

_CANONICAL_COPY = (
    "Only the English portion of this submission was reviewed. Circuit reviews analyses in "
    "English only, so content in other languages was set aside and isn't reflected in these "
    "findings."
)


def _fake_client(payload: dict, stop_reason: str = "end_turn"):
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))],
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=10, output_tokens=20),
    )
    return SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))


def _reviewer(payload: dict, stop_reason: str = "end_turn") -> ctx_mod.ContextReviewer:
    fake_client = _fake_client(payload, stop_reason)
    with patch.object(ctx_mod, "build_anthropic_client", lambda: fake_client):
        return ctx_mod.ContextReviewer()


def _input(pasted_text: str | None = "some analysis text") -> RawSubmissionInput:
    return RawSubmissionInput(pasted_text=pasted_text)


# ── Context reviewer: emitting / withholding the notice ─────────────────────

@pytest.mark.asyncio
async def test_mixed_language_accept_carries_a_machine_readable_notice():
    """Issue #47 acceptance criterion: a mixed-language submission that is
    accepted on the strength of its English portion must carry a
    machine-readable `english_portion_only` notice."""
    reviewer = _reviewer({
        "decision": "accept",
        "analysis_domain": "marketing attribution",
        "analysis_type": "descriptive summary",
        "review_notices": ["english_portion_only"],
        "reasoning_summary": "accepted: English analysis present alongside French commentary",
    })

    result = await reviewer.review(_input(pasted_text="Les ventes... Revenue rose 8% after the change."))

    assert result.context_approved is True
    assert result.review_notices == [ReviewNotice.english_portion_only]


@pytest.mark.asyncio
async def test_purely_english_accept_has_empty_not_null_review_notices():
    """Issue #47 acceptance criterion: 'Purely-English submissions carry no
    such notice.' PRD 4a: 'Empty array on a clean accept (the common
    case)' — the common path must be `[]`, not `None`, since `None` is
    reserved for the reject path (PRD 9)."""
    reviewer = _reviewer({
        "decision": "accept",
        "analysis_domain": "marketing attribution",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: a plain English claim, nothing set aside",
    })

    result = await reviewer.review(_input(pasted_text="Revenue rose 8% after the price change."))

    assert result.context_approved is True
    assert result.review_notices == []
    assert result.review_notices is not None


@pytest.mark.asyncio
async def test_reject_leaves_review_notices_null():
    """PRD 4a / PRD 9: 'null on reject.' `review_notices` is an accept-path
    output only — a rejected submission must not carry an empty list either,
    since PRD 9 distinguishes `NULL` (rejection) from `{}` (clean accept) at
    the `context_log` layer."""
    reviewer = _reviewer({
        "decision": "reject",
        "rejection_type": "not_english",
        "reasoning_summary": "rejected: entirely in French, no salvageable English analysis",
    })

    result = await reviewer.review(_input(pasted_text="Les ventes ont augmenté de 8%."))

    assert result.context_approved is False
    assert result.review_notices is None


# ── Aggregator: review_notices carried onto the assembled report ────────────

def test_assemble_report_carries_review_notices_through():
    """Technical Architecture Spec: the `report` SSE event carries
    `review_notices:[enum]` — `assemble_report` must pass through whatever
    the context reviewer emitted onto the `AssembledReport` it builds for
    that event."""
    report = assemble_report(
        uuid4(), "session-1", reviewer_results={}, review_notices=[ReviewNotice.english_portion_only]
    )
    assert report.review_notices == [ReviewNotice.english_portion_only]


def test_assemble_report_defaults_review_notices_to_empty_list():
    """PRD 4a: 'Empty array on a clean accept (the common case).' The
    dispatcher only calls `assemble_report` on the accept path, where
    `context_result.review_notices` is a list (never `None`) per the
    context-reviewer contract above — `assemble_report` must still default
    safely to `[]` rather than propagate `None` onto `AssembledReport`,
    which would break the SSE payload's `[n.value for n in report.review_notices]`
    serialization."""
    report = assemble_report(uuid4(), "session-1", reviewer_results={})
    assert report.review_notices == []


# ── report_html: PRD 10 rendering rules ──────────────────────────────────────

def _report(review_notices: list[ReviewNotice]) -> AssembledReport:
    from app.models.output import Verdict

    return AssembledReport(
        request_id=uuid4(),
        session_id="session-1",
        verdict=Verdict.good_to_go,
        finding_count=0,
        highest_severity=None,
        findings=[],
        findings_by_category={},
        inconclusive_categories=[],
        unavailable_categories=[],
        review_notices=review_notices,
        permalink="/r/abc123",
    )


def test_review_notice_renders_canonical_copy_above_the_report_summary():
    """PRD 10: render the notice 'at the top of the report, above the
    report-level summary,' using the PRD 4a Step 2a canonical copy verbatim
    ('the frontend renders, does not reword')."""
    html_out = render_report_html(_report([ReviewNotice.english_portion_only]))

    escaped_copy = html.escape(_CANONICAL_COPY)
    assert escaped_copy in html_out
    notice_pos = html_out.index(escaped_copy)
    summary_pos = html_out.index("Circuit review report")
    assert notice_pos < summary_pos, (
        "review notice must render above the report-level summary (PRD 10), "
        f"but the canonical copy appears at offset {notice_pos}, after the "
        f"summary heading at offset {summary_pos}"
    )


def test_no_review_notice_banner_when_review_notices_is_empty():
    """PRD 10: 'Absent entirely when the array is empty — the common
    case.' A purely-English submission (empty `review_notices`) must render
    no notice banner and none of its copy."""
    html_out = render_report_html(_report([]))

    assert html.escape(_CANONICAL_COPY) not in html_out
    # The `.review-notice` CSS rule is always present in the static stylesheet;
    # what must be absent is an actual rendered notice element.
    assert '<div class="review-notice">' not in html_out


# ── context_log persistence: PRD 9's null vs. empty-array contract ─────────

class _FakeConn:
    def __init__(self) -> None:
        self.execute = AsyncMock()


class _FakeAcquire:
    def __init__(self, conn: _FakeConn) -> None:
        self._conn = conn

    async def __aenter__(self) -> _FakeConn:
        return self._conn

    async def __aexit__(self, *exc) -> bool:
        return False


class _FakePool:
    def __init__(self) -> None:
        self.conn = _FakeConn()

    def acquire(self) -> _FakeAcquire:
        return _FakeAcquire(self.conn)


def _context_result(review_notices):
    from datetime import datetime, timezone

    from app.models.output import ContextReviewerResult, ContextStatus

    now = datetime.now(timezone.utc)
    return ContextReviewerResult(
        context_approved=review_notices is not None,
        review_notices=review_notices,
        reasoning_summary="test reasoning",
        status=ContextStatus.success,
        started_at=now,
        completed_at=now,
        latency_ms=10,
        reviewer_backend="test-model",
    )


@pytest.mark.asyncio
async def test_write_context_log_persists_null_for_rejection():
    """PRD 9: 'null on rejection.' `ContextReviewerResult.review_notices is
    None` (the reject-path default) must reach the `review_notices` column
    as SQL NULL, not an empty array."""
    pool = _FakePool()
    await write_context_log(pool, _context_result(None), uuid4())

    params = pool.conn.execute.call_args.args
    # `review_notices` is the 8th column in write_context_log's INSERT list
    # (request_id, context_approved, rejection_type, rejection_message,
    # analysis_domain, analysis_type, extracted_context, review_notices, ...).
    assert params[8] is None


@pytest.mark.asyncio
async def test_write_context_log_persists_empty_array_for_clean_accept():
    """PRD 9: 'Empty array on a clean accept.' A clean accept's `[]` must
    reach the column as an empty array, distinguishable from the reject
    path's SQL NULL."""
    pool = _FakePool()
    await write_context_log(pool, _context_result([]), uuid4())

    params = pool.conn.execute.call_args.args
    assert params[8] == []


@pytest.mark.asyncio
async def test_write_context_log_persists_the_english_portion_only_value():
    """PRD 9: the mixed-language accept persists `review_notices` carrying
    the emitted enum value, serialized to its plain string form for the
    `text[]` column."""
    pool = _FakePool()
    await write_context_log(pool, _context_result([ReviewNotice.english_portion_only]), uuid4())

    params = pool.conn.execute.call_args.args
    assert params[8] == ["english_portion_only"]
