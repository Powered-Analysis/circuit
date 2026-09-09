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
    on completion." The column's declared values are `in_progress | complete
    | partial_failure | abandoned | rate_limited` (database_er_diagram.md,
    mirrored in schema.sql's `critique_status` enum).

Code gap: `app/dispatcher/dispatcher.py::dispatch`'s all-reviewers-failed
branch (`if not successful:`) yields the `review_failed` SSE event and
returns immediately — it never calls `finalize_critique_log` or writes any
other terminal status. `app/db/repos/critique_log.py` has exactly two
writers: `create_critique_log` (always inserts `'in_progress'`) and
`finalize_critique_log` (always hardcodes `status = 'complete'`, only called
from the success path). No code anywhere sets `partial_failure` or
`abandoned`, so a fully-failed review's row is left at `in_progress`
permanently — indistinguishable, from the database's perspective, from a
review that is still running.

Falsifying test below: kept failing per the SDET discrepancy protocol, not
weakened. `finalize_critique_log` is mocked at the repo-function boundary
(no real Postgres pool available to this suite), matching the convention in
test_rate_limit_dispatch.py.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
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
    must move to a terminal status, not stay at `in_progress` forever."""
    create_critique_log_mock = AsyncMock()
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
         patch.object(dispatcher_mod, "finalize_critique_log", finalize_critique_log_mock):
        chunks = [chunk async for chunk in dispatcher_mod.dispatch(_make_input(), pool=None)]

    events = _parse_sse_events(chunks)
    terminal_event, _ = events[-1]
    assert terminal_event == "review_failed", (
        f"expected PRD 4 Phase 3's deterministic review_failed terminal event, got {events}"
    )

    create_critique_log_mock.assert_awaited_once()
    assert finalize_critique_log_mock.await_count >= 1, (
        "critique_log's row is created at fan-out with status='in_progress' "
        "(PRD 4/PRD 9) but the all-reviewers-failed branch never calls "
        "finalize_critique_log or writes any other terminal status — the row "
        "is left at 'in_progress' forever, indistinguishable from a review "
        "that is still running. schema.sql's critique_status enum declares "
        "'partial_failure'/'abandoned' for exactly this case; no code path "
        "in the repo writes either value."
    )
