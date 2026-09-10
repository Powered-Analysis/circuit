"""
Verdict wire/stored value regression — confirms the `usable` verdict's
*stored/wire* enum value is `good_to_go` in both `app/models/output.py` and
`app/db/schema.sql`.

History (why this file doesn't say what it used to): this suite originally
asserted the wire value must stay `usable`, per PRD 3/4/9's text and issue
#104's "explicitly out of scope: wire/DB values unchanged" acceptance
criterion (see git history for that version, `test_verdict_wire_value_
unchanged.py`, PR #159's first revision). Those 5 tests failed against
`main` as an intentional discrepancy finding per docs/team/sdet.md.

Nicky arbitrated the discrepancy directly on PR #155's review thread:
"Change all backend references to the enum value `usable` to `good_to_go`
... Treat my decision as canonical and superseding any current PRDs."
The engineer's PR #155 revision (`5d08c10`) made that change; `main` has
carried `Verdict.usable`'s *value* (member name unchanged, see issue #158)
as `"good_to_go"` since. Per docs/team/sdet.md's revision procedure, a
comment that turns out to be a genuine spec ambiguity Nicky arbitrated may
be resolved by adjusting the assertion *because* Nicky arbitrated it — this
file now pins the arbitrated value as a regression guard instead of
re-asserting stale PRD text.

PRD 3/4/9 and technical_architecture_spec.md still read "usable" as of this
revision; reconciling them is circuit-prds/PM work, tracked separately (see
the PR comment map for the tracking issue), not something this suite can or
should paper over by asserting spec text known to be superseded.

The Python enum *member name* (`Verdict.usable`) is intentionally left
alone here — renaming it is production code (issue #158), out of scope for
this loop (docs/team/sdet.md's "own `backend/tests/` outright" boundary is
about test authorship, not license to drive a production rename via test
assertions).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.dispatcher import dispatcher as dispatcher_mod
from app.dispatcher.aggregator import assemble_report, derive_verdict
from app.models.input import RawSubmissionInput
from app.models.output import (
    ContextReviewerResult,
    ContextStatus,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Verdict,
)

SCHEMA_SQL_PATH = Path(__file__).resolve().parent.parent / "app" / "db" / "schema.sql"


def test_verdict_usable_member_wire_value_is_good_to_go():
    """Nicky's PR #155 review, treated as canonical and superseding PRD
    3/4/9's then-current text: the wire/stored value for this member is
    `good_to_go`. The Python member name itself stays `usable` (issue
    #158 tracks that separate, production-code rename)."""
    assert Verdict.usable.value == "good_to_go", (
        "Verdict.usable's wire value must be 'good_to_go' per Nicky's canonical "
        f"ruling on PR #155, got {Verdict.usable.value!r}"
    )
    assert Verdict("good_to_go") is Verdict.usable


def test_verdict_json_serialization_emits_good_to_go():
    """Any consumer that round-trips `Verdict.usable` through Pydantic's `str,
    Enum` JSON encoding (the SSE `report` event, `critique_log.verdict`
    writes, the persisted report HTML) must see the literal string
    `good_to_go` on the wire, per Nicky's PR #155 ruling."""
    payload = json.loads(json.dumps({"verdict": Verdict.usable.value}))
    assert payload["verdict"] == "good_to_go"


def test_schema_sql_verdict_enum_declares_good_to_go():
    """`schema.sql`'s `verdict_enum` must declare `good_to_go` (not
    `usable`), independent of whatever `output.py` currently says (a
    cross-file self-consistency check, like `test_enum_sync.py`'s, would
    stay green even if both sides drifted from the arbitrated value
    together)."""
    text = SCHEMA_SQL_PATH.read_text()
    match = re.search(
        r"CREATE TYPE verdict_enum AS ENUM \((.*?)\)\s*;",
        text,
        re.DOTALL,
    )
    assert match, f"no `CREATE TYPE verdict_enum AS ENUM (...)` found in {SCHEMA_SQL_PATH}"
    sql_values = set(re.findall(r"'([^']*)'", match.group(1)))
    assert sql_values == {"good_to_go", "needs_revision", "walk_away"}, (
        f"schema.sql verdict_enum {sorted(sql_values)} must match the arbitrated wire "
        "contract {'good_to_go', 'needs_revision', 'walk_away'}"
    )


def test_derive_verdict_wire_value_for_no_critical_findings_is_good_to_go():
    """Behavioral counterpart to the static enum-value check above,
    exercised through the actual aggregator function every review's SSE
    report event and critique_log row flow through."""
    assert derive_verdict([]).value == "good_to_go"


def _make_input() -> RawSubmissionInput:
    return RawSubmissionInput(
        request_id=uuid4(),
        user_id=None,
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


async def _no_findings_reviewer(category, reviewer, inp, timeout_s) -> ReviewerResult:
    return ReviewerResult(
        category=category,
        status=ReviewerStatus.no_findings,
        findings=[],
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
async def test_dispatch_report_event_verdict_field_is_good_to_go_for_good_to_go_report():
    """End-to-end: a run where every critique reviewer reports no findings is
    exactly the "Good to Go" case (PRD 3's verdict truth table). This drives
    the real `dispatch()` generator (mocking only the DB/network boundary,
    per docs/team/sdet.md step 4) and inspects the actual SSE `report`
    event's wire value."""
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_approved_context_result()),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "write_reviewer_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", _no_findings_reviewer), \
         patch.object(dispatcher_mod, "finalize_critique_log", AsyncMock()):
        chunks = [chunk async for chunk in dispatcher_mod.dispatch(_make_input(), pool=None)]

    events = _parse_sse_events(chunks)
    terminal_event, data = events[-1]
    assert terminal_event == "report", f"expected a terminal 'report' event, got {events}"
    assert data["verdict"] == "good_to_go", (
        "SSE report event's verdict field must be the arbitrated wire value "
        f"'good_to_go' for a no-critical-findings report, got {data['verdict']!r}"
    )
