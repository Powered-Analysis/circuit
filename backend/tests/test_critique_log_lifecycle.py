"""
critique_log status lifecycle when every critique reviewer fails — a
cross-cutting invariant adjacent to backlog item 6 (issue #43): the
`critique_status` enum in schema.sql declares terminal values that no code
path in this repo ever writes.

Governing spec:
  - PRD 4 (refs/circuit-prds/v1/prd4_async_agent_dispatch_layer.md), Phase 3:
    "If not a single critique reviewer finishes successfully, the dispatcher
    does not return an empty report and does not activate the chat agent. It
    deterministically builds a 'review failed' message instead (no chat
    session, no empty findings set)."
  - PRD 4, Phase 2: "Create the `critique_log` row at fan-out time with
    `status = in_progress`; update it when aggregation completes."
  - PRD 9 (refs/circuit-prds/v1/prd9_data_logging_privacy.md), critique_log:
    "Created at fan-out with `status = in_progress`; populated by aggregator
    on completion."

Originally filed as a discrepancy: `app/dispatcher/dispatcher.py::dispatch`'s
all-reviewers-failed branch yielded the `review_failed` SSE event and
returned without ever writing a terminal status, leaving the row stuck at
`in_progress` forever. Resolved on `main` by PR #140 (issue #138, Nicky's
ratified decision): the dead `abandoned` enum value was renamed to `failed`,
and a new `fail_critique_log` writer (sibling to `log_rate_limited`) is
called on the all-reviewers-failed path. This test was revised, per
docs/team/sdet.md's revision procedure, to assert against that actual fix
(`fail_critique_log`) rather than the `finalize_critique_log` call this test
originally expected before the fix landed — mocking `finalize_critique_log`
alone now under-mocks the dispatcher and the real `fail_critique_log` blows
up on `pool=None`. The invariant under test — the row must leave
`in_progress` on this path — is unchanged.

`fail_critique_log` is mocked at the repo-function boundary (no real
Postgres pool available to this suite), matching the convention in
test_rate_limit_dispatch.py.

The two DB-backed tests at the bottom of this file are a second, unrelated
critique_log-lifecycle fix in the same spirit: PRD 9 critique_log.status must
be `partial_failure` (not `complete`) when the assembled report ships with
>=1 unavailable category, and the coupled half -- `list_user_reports` must
not filter those rows back out of a user's history. Originally filed as a
discrepancy (issue #217, PRD 9 §critique_log / PRD 11 §Severity Tiers) and
pinned in test_open_discrepancies.py; resolved on `main` by PR #222, and
moved here -- their natural home -- as plain passing/regression tests, per
that file's own "replaced with a plain passing test" convention. These two
need a real Postgres (`pool_or_skip`) since the status derivation lives in
`finalize_critique_log`'s SQL and `list_user_reports`'s WHERE clause, not in
any Python branch a mock could stand in for.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.db.repos.critique_log import create_critique_log, finalize_critique_log, list_user_reports
from app.db.repos.submissions import create_submission
from app.dispatcher import dispatcher as dispatcher_mod
from app.dispatcher.aggregator import assemble_report
from app.models.input import RawSubmissionInput
from app.models.output import (
    ALL_CATEGORIES,
    ContextReviewerResult,
    ContextStatus,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
)
from tests.conftest import pool_or_skip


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


@pytest.mark.asyncio
async def test_all_reviewers_failing_moves_critique_log_off_in_progress():
    """PRD 9: critique_log is 'populated by aggregator on completion'. PRD 4
    treats every-reviewer-failed as a completion (it deterministically
    builds the terminal review_failed response, doesn't leave the request
    hanging) — so the row `create_critique_log` inserted at fan-out time
    must move to a terminal status, not stay at `in_progress` forever.

    Fixed on main by PR #140: the all-reviewers-failed branch now calls
    `fail_critique_log`, which writes the `failed` terminal status."""
    create_critique_log_mock = AsyncMock()
    fail_critique_log_mock = AsyncMock()
    finalize_critique_log_mock = AsyncMock()

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_approved_context_result()),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", create_critique_log_mock), \
         patch.object(dispatcher_mod, "write_reviewer_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", _always_failing_reviewer), \
         patch.object(dispatcher_mod, "fail_critique_log", fail_critique_log_mock), \
         patch.object(dispatcher_mod, "finalize_critique_log", finalize_critique_log_mock):
        chunks = [chunk async for chunk in dispatcher_mod.dispatch(_make_input(), pool=None)]

    events = _parse_sse_events(chunks)
    terminal_event, _ = events[-1]
    assert terminal_event == "review_failed", (
        f"expected PRD 4 Phase 3's deterministic review_failed terminal event, got {events}"
    )

    create_critique_log_mock.assert_awaited_once()
    assert fail_critique_log_mock.await_count >= 1, (
        "critique_log's row is created at fan-out with status='in_progress' "
        "(PRD 4/PRD 9) but the all-reviewers-failed branch must move it to a "
        "terminal status rather than leaving it at 'in_progress' forever, "
        "indistinguishable from a review that is still running."
    )
    finalize_critique_log_mock.assert_not_awaited()


# ── partial_failure status derivation + report-history visibility (real DB) ──

def _clean_and_degraded_results():
    def _res(cat, status):
        now = datetime.now(timezone.utc)
        clean = status == ReviewerStatus.no_findings
        return ReviewerResult(
            category=cat,
            status=status,
            findings=[] if clean else None,
            reasoning_summary="ok" if clean else None,
            error_detail=None if clean else "stubbed double failure",
            started_at=now,
            completed_at=now,
            latency_ms=1,
            reviewer_backend="test",
        )

    results = {c: _res(c, ReviewerStatus.no_findings) for c in ALL_CATEGORIES}
    results[ReviewerCategory.outliers] = _res(ReviewerCategory.outliers, ReviewerStatus.api_error)
    return results


@pytest.mark.db
@pytest.mark.asyncio
async def test_finalize_writes_partial_failure_when_a_category_is_unavailable():
    """A report assembled with six clean categories and one failed one is a
    partial_failure per PRD 9/PRD 11, not a clean 'complete'."""
    pool = await pool_or_skip()
    rid = uuid4()

    report = assemble_report(rid, str(rid), _clean_and_degraded_results(), review_notices=[])
    assert report.unavailable_categories, "sanity: report should carry >=1 unavailable category"

    inp = RawSubmissionInput(request_id=rid, user_id=None, pasted_text="a genuine analysis body")
    try:
        await create_submission(pool, inp, validated=True, app_version="test")
        await create_critique_log(pool, rid)
        await finalize_critique_log(pool, report, 0, 0)
        status = await pool.fetchval("SELECT status::text FROM critique_log WHERE request_id = $1", rid)
    finally:
        await pool.execute("DELETE FROM submissions WHERE request_id = $1", rid)

    assert status == "partial_failure"


@pytest.mark.db
@pytest.mark.asyncio
async def test_list_user_reports_includes_partial_failure_rows():
    """The coupled half of the same fix (issue #217): once partial_failure is
    written, list_user_reports must not filter it back out -- a degraded
    report still belongs in the user's history, not silently vanish."""
    pool = await pool_or_skip()
    rid = uuid4()
    user_id = uuid4()

    report = assemble_report(rid, str(rid), _clean_and_degraded_results(), review_notices=[])

    inp = RawSubmissionInput(request_id=rid, user_id=user_id, pasted_text="a genuine analysis body")
    try:
        await create_submission(pool, inp, validated=True, app_version="test")
        await create_critique_log(pool, rid)
        await finalize_critique_log(pool, report, 0, 0)

        rows = await list_user_reports(pool, user_id)
    finally:
        await pool.execute("DELETE FROM submissions WHERE request_id = $1", rid)

    assert any(row["request_id"] == rid for row in rows), (
        "a partial_failure report must still surface in the user's report history"
    )
