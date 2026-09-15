"""
The open spec-vs-code discrepancy register, as code.

The external V&V audit (2026-09-13) found ~24 known divergences sitting in
GitHub issues and prose with no test between them -- its #1 process finding was
that the discrepancy protocol had "no mechanical form," so a green suite hid
them. This file is that mechanical form: each open divergence is one
`xfail(strict=True)` test asserting the RESOLVED / desired behavior. It fails
today and self-clears the moment the engineer's fix lands (xpass -> strict
failure), which forces the pin to be removed and, where relevant, replaced with
a plain passing test. `pytest -m discrepancy -ra` prints the live register.

Each pin's `reason=` names the governing spec plus the CPO decision or issue
that settles the direction. Where a divergence needs a production entrypoint
that does not exist yet, the pin imports the SDET-proposed contract (recorded
in the engineer handoff) so the falsifying test defines the interface the fix
must satisfy -- spec-first, per docs/team/sdet.md.

Five pins from the original audit batch have since been resolved and removed
from this register (their fixes landed, and each self-cleared as an xpass
per the mechanism above): #213 (90-day retention scrub) -> its own real-DB
behavioral suite in test_retention_scrub.py; #215 (server-side consent) ->
test_account_consent.py; #216 (Gate 1 rejection persistence) ->
test_gate1_rejection_persistence.py; #217 (critique_log partial_failure) ->
the DB-backed tests appended to test_critique_log_lifecycle.py; #214
(prompts provenance registry) -> its own real-DB behavioral suite in
test_prompts_provenance.py.

One pin is currently open: PR #270's extraction_error refund vs. PRD 4a's
user-fault classification (below). The next divergence found adds another.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.dispatcher import dispatcher as dispatcher_mod
from app.db.repos.rate_limits import RateLimitStatus
from app.models.input import RawSubmissionInput
from app.models.output import ContextReviewerResult, ContextStatus


# -- PRD 4a / issue #266 - extraction_error must not refund the rate-limit slot --

@pytest.mark.discrepancy
@pytest.mark.xfail(
    strict=True,
    reason="OPEN (PRD 4a, Sec. on server-side-extracted formats: 'This is user-supplied bad "
    "input, not a system failure, and never alerts the operator (PRD 11)'): PR #270's "
    "server-side-failure refund (issue #266) also calls release_increment on "
    "ContextStatus.extraction_error, but PRD 4a explicitly classifies extraction_error as "
    "user-fault (a corrupt/unreadable file), not a system failure -- the same class as a "
    "context_rejected content rejection, which keeps the charge. Engineer to exclude "
    "extraction_error from dispatch()'s refund branch. Tracked as a #266 follow-up.",
)
@pytest.mark.asyncio
async def test_extraction_error_does_not_refund_the_rate_limit_slot():
    """PRD 4a frames extraction_error as the user's own corrupt/unreadable file, not a
    system failure -- the same category PRD 8 keeps charged for a content rejection.
    release_increment must not be called on this path."""
    release_mock = AsyncMock()
    reserved_status = RateLimitStatus(
        limit=10, used=4, remaining=6,
        resets_at=datetime(2026, 9, 7, tzinfo=timezone.utc),
        last_reset=date(2026, 9, 6),
    )
    context_result = ContextReviewerResult(
        context_approved=False,
        reasoning_summary="Attachment text extraction failed; the submission could not be read.",
        status=ContextStatus.extraction_error,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )
    inp = RawSubmissionInput(
        request_id=uuid4(),
        user_id=uuid4(),
        pasted_text="A perfectly ordinary pasted analysis, well over the minimum length.",
    )

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "check_and_increment", AsyncMock(return_value=reserved_status)), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_context_reviewer_with_timeout", AsyncMock(return_value=context_result)), \
         patch.object(dispatcher_mod, "release_increment", release_mock):
        chunks = [c async for c in dispatcher_mod.dispatch(inp, pool=None)]

    assert chunks and "context_review_failed" in chunks[0]
    release_mock.assert_not_awaited()
