"""
Verdict wire/stored value regression — PR #155 renamed the `usable` verdict's
*stored/wire* enum value to `good_to_go` in both `app/models/output.py` and
`app/db/schema.sql`, alongside a frontend-only display-label rename ("Usable"
-> "Good to Go"). The two changes are independent per spec, and only the
display label was in scope.

Governing spec (independent of PR #155's own rationale, which is out of
bounds per docs/team/sdet.md's independence rules):
  - refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md:
    "These are display labels; the stored/wire enum values are `usable` /
    `needs_revision` / `walk_away` ... 'Good to Go' is the presentation of
    the `usable` value, not a schema change."
  - refs/circuit-prds/v1/prd9_data_logging_privacy.md: `critique_log.verdict`
    is `usable | needs_revision | walk_away`.
  - refs/circuit-prds/v1/prd4_async_agent_dispatch_layer.md: "... Good to Go
    (stored enum `usable`) otherwise".
  - refs/circuit-prds/v1/technical_architecture_spec.md: the SSE `report`
    event's `verdict` field is `"usable"|"needs_revision"|"walk_away"`.

Governing issue #104 ("C39: Verdict display label 'Usable' -> 'Good to Go'
(display only, enum unchanged)"), closed by PR #155:
  - "Explicitly out of scope: Display label only. The `usable` enum value is
    unchanged everywhere it is load-bearing: the DB `verdict` enum /
    `critique_log` column (PRD 9), `derive_verdict` in the aggregator, and
    the SSE `report` payload (`verdict: "usable"|"needs_revision"|"walk_away"`,
    tech spec). No migration, no API change."
  - Acceptance criteria: "Wire/DB values unchanged (`verdict` in the SSE
    payload and `critique_log` still `usable`)."

PR #155 changed the *Python enum member's value* (`Verdict.usable = "usable"`
-> `Verdict.usable = "good_to_go"`) while keeping the member name `usable`,
and changed `schema.sql`'s `verdict_enum` to match. Existing tests
(test_verdict_and_finding_list.py, test_enum_sync.py) only compare against
the `Verdict.usable` *member* or cross-check output.py against schema.sql for
internal self-consistency — neither observes the actual wire string, so both
stayed green through this regression. These tests assert the wire value
directly against the spec text and issue #104's explicit acceptance
criteria, independent of what either side of the codebase currently says.

This is a discrepancy, not a design judgment call for this suite to make:
these tests are expected to fail against current `main` and must not be
weakened to match the observed `good_to_go` value (docs/team/sdet.md's
discrepancy protocol).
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


def test_verdict_usable_member_wire_value_is_usable_not_good_to_go():
    """PRD 3: "the stored/wire enum values are `usable` / `needs_revision` /
    `walk_away` ... 'Good to Go' is the presentation of the `usable` value,
    not a schema change." Issue #104 explicitly scopes the "Usable" ->
    "Good to Go" rename to the *display* label only."""
    assert Verdict.usable.value == "usable", (
        "Verdict.usable's wire value must stay 'usable' per PRD 3/9 and issue "
        f"#104's 'enum unchanged' acceptance criterion, got {Verdict.usable.value!r}"
    )
    assert Verdict("usable") is Verdict.usable


def test_verdict_json_serialization_emits_usable_not_good_to_go():
    """Any consumer that round-trips `Verdict.usable` through Pydantic's `str,
    Enum` JSON encoding (the SSE `report` event, `critique_log.verdict`
    writes, the persisted report HTML) must see the literal string `usable`
    on the wire, per the tech spec's SSE payload contract and PRD 9's
    `critique_log` schema."""
    payload = json.loads(json.dumps({"verdict": Verdict.usable.value}))
    assert payload["verdict"] == "usable"


def test_schema_sql_verdict_enum_declares_usable_not_good_to_go():
    """PRD 9's `critique_log.verdict` column is typed `usable | needs_revision
    | walk_away` — schema.sql's `verdict_enum` must declare that exact set,
    independent of whatever app/models/output.py currently says (a
    cross-file self-consistency check, like test_enum_sync.py's, would stay
    green even if both sides drifted from spec together)."""
    text = SCHEMA_SQL_PATH.read_text()
    match = re.search(
        r"CREATE TYPE verdict_enum AS ENUM \((.*?)\)\s*;",
        text,
        re.DOTALL,
    )
    assert match, f"no `CREATE TYPE verdict_enum AS ENUM (...)` found in {SCHEMA_SQL_PATH}"
    sql_values = set(re.findall(r"'([^']*)'", match.group(1)))
    assert sql_values == {"usable", "needs_revision", "walk_away"}, (
        f"schema.sql verdict_enum {sorted(sql_values)} must match PRD 9's "
        "wire contract {'usable', 'needs_revision', 'walk_away'}"
    )


def test_derive_verdict_wire_value_for_no_critical_findings_is_usable():
    """PRD 4: "the verdict is ... Good to Go (stored enum `usable`)" for a
    finding set with no Critical findings — behavioral counterpart to the
    static enum-value check above, exercised through the actual aggregator
    function every review's SSE report event and critique_log row flow
    through."""
    assert derive_verdict([]).value == "usable"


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
async def test_dispatch_report_event_verdict_field_is_usable_for_good_to_go_report():
    """End-to-end: a run where every critique reviewer reports no findings is
    exactly the "Good to Go" case (PRD 3's verdict truth table). Issue #104's
    acceptance criterion is explicit: "Wire/DB values unchanged (`verdict` in
    the SSE payload and `critique_log` still `usable`)." This drives the real
    `dispatch()` generator (mocking only the DB/network boundary, per
    docs/team/sdet.md step 4) and inspects the actual SSE `report` event."""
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
    assert data["verdict"] == "usable", (
        "SSE report event's verdict field must be the wire value 'usable' for a "
        f"no-critical-findings report per PRD 3/9 and issue #104, got {data['verdict']!r}"
    )
