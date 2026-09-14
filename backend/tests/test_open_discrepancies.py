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
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.dispatcher import dispatcher as dispatcher_mod
from app.models.input import RawSubmissionInput

_SCHEMA_SQL = (Path(__file__).resolve().parents[1] / "app" / "db" / "schema.sql").read_text()


# -- PRD 9 / PRD 7 - the prompts provenance registry -------------------------

@pytest.mark.discrepancy
@pytest.mark.xfail(
    strict=True,
    reason="OPEN (PRD 9/PRD 7 + tech spec): a content-addressed `prompts` registry keyed "
    "by prompt_hash makes the exact prompt behind any logged result recoverable. The "
    "12-char prompt_hash on reviewer_log/context_log dereferences to nothing until this "
    "table exists; schema.sql declares no `prompts` table. Engineer to add it. Tracked in #214.",
)
def test_prompts_provenance_registry_is_declared_in_schema():
    """CLAUDE.md claims 'the exact prompt behind any logged result is recoverable',
    but that is only true once a content-addressed `prompts` table (prompt_hash PK,
    system_prompt_text, ...) exists and is written. Today the hash is a dangling
    12-char prefix."""
    tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", _SCHEMA_SQL))
    assert "prompts" in tables


# -- PRD 9 - the 90-day retention scrub (CPO decision 2, 2026-09-13) ----------

@pytest.mark.discrepancy
@pytest.mark.xfail(
    strict=True,
    reason="OPEN (CPO decision 2, 2026-09-13: 'if we promise a 90-day deletion we must "
    "incorporate a 90-day deletion'): PRD 9 - no rolling 90-day scrub exists in app/ or "
    "scripts/, yet the disclosure users acknowledge promises it. Engineer to build the "
    "scrub at the SDET-proposed entrypoint app.retention.scrub_expired_submissions "
    "(nulls submission_text/attachment/reasoning content past 90d; critique_log + prompts "
    "exempt); the SDET then replaces this with a DB behavioral test. Tracked in #213.",
)
def test_ninety_day_retention_scrub_entrypoint_exists():
    """PRD 9's disclosure promises a rolling 90-day content scrub. The audit verified
    no such scrub exists. This pin defines the contract the engineer implements to."""
    from app.retention import scrub_expired_submissions  # noqa: F401 -- SDET-proposed contract

    assert callable(scrub_expired_submissions)


# -- PRD 9 / PRD 10 - server-side consent record -----------------------------

@pytest.mark.discrepancy
@pytest.mark.xfail(
    strict=True,
    reason="OPEN (PRD 9/PRD 10): consent is only in browser localStorage; "
    "user_profiles.consent_granted/consent_timestamp keep their column defaults, so "
    "Circuit cannot prove a user saw the disclosure. Engineer to add a server-side write "
    "at the SDET-proposed entrypoint app.db.repos.user_profiles.record_consent. Tracked in #215.",
)
def test_server_side_consent_write_path_exists():
    """A defensible 'the user acknowledged the disclosure' claim needs a server-side
    write, not a value that only ever lives in the browser."""
    from app.db.repos.user_profiles import record_consent  # noqa: F401 -- SDET-proposed contract

    assert callable(record_consent)


# -- PRD 9 - Gate 1 rejection reasons must be persisted ----------------------

@pytest.mark.discrepancy
@pytest.mark.xfail(
    strict=True,
    reason="OPEN (PRD 9 submissions schema): a Gate 1 rejection must store rejection_type "
    "and rejection_message on the submissions row. mark_gate1_rejected() exists in the repo "
    "but the dispatcher never calls it - it only writes submission_validated=False - so the "
    "rejection reason is lost. Engineer to call it on the Gate 1 reject path. Tracked in #216.",
)
@pytest.mark.asyncio
async def test_gate1_rejection_persists_rejection_type_and_message():
    """PRD 9: 'A Gate 1 rejection stores rejection_type and rejection_message on the
    submission row.' A blank submission is a Gate 1 reject; the dispatcher must persist
    the reason, not just flip submission_validated. mark_gate1_rejected is patched with
    create=True because the dispatcher does not import it yet -- the pin asserts the fix
    will wire and call it."""
    mark_mock = AsyncMock()
    blank = RawSubmissionInput(request_id=uuid4(), user_id=None, pasted_text=None)

    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "mark_gate1_rejected", mark_mock, create=True):
        chunks = [c async for c in dispatcher_mod.dispatch(blank, pool=None)]

    # Sanity: a blank submission really did trip Gate 1 (the error event is first/only).
    assert chunks and chunks[0].startswith("event: error")
    mark_mock.assert_awaited_once()


# -- PRD 9 / PRD 11 - partial_failure must be written (real Postgres) ---------

@pytest.mark.db
@pytest.mark.discrepancy
@pytest.mark.xfail(
    strict=True,
    reason="OPEN (PRD 9 critique_log / PRD 11): critique_log.status must be partial_failure "
    "when a report ships with >=1 unavailable category. finalize_critique_log hardcodes "
    "status='complete', so partial_failure is never written and PRD 11 can't distinguish a "
    "degraded report. NOTE the coupled fix: list_user_reports filters status='complete', so "
    "once partial_failure is written it must also be un-hidden there. Engineer owns both. "
    "Tracked in #217.",
)
@pytest.mark.asyncio
async def test_finalize_writes_partial_failure_when_a_category_is_unavailable():
    """A report assembled with six clean categories and one failed one is a
    partial_failure per PRD 9/PRD 11, not a clean 'complete'. Exercised against a real
    critique_log row because the status derivation lives in the repo's SQL."""
    from app.db.repos.critique_log import create_critique_log, finalize_critique_log
    from app.db.repos.submissions import create_submission
    from app.dispatcher.aggregator import assemble_report
    from app.models.output import ALL_CATEGORIES, ReviewerCategory, ReviewerResult, ReviewerStatus
    from tests.conftest import pool_or_skip

    pool = await pool_or_skip()
    rid = uuid4()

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
    report = assemble_report(rid, str(rid), results, review_notices=[])
    assert report.unavailable_categories, "sanity: report should carry >=1 unavailable category"

    inp = RawSubmissionInput(request_id=rid, user_id=None, pasted_text="a genuine analysis body")
    try:
        await create_submission(pool, inp, validated=True, app_version="test")
        await create_critique_log(pool, rid)
        await finalize_critique_log(pool, report, 0, 0)
        status = await pool.fetchval("SELECT status::text FROM critique_log WHERE request_id = $1", rid)
    finally:
        await pool.execute("DELETE FROM critique_log WHERE request_id = $1", rid)
        await pool.execute("DELETE FROM submission_text WHERE request_id = $1", rid)
        await pool.execute("DELETE FROM submissions WHERE request_id = $1", rid)

    assert status == "partial_failure"
