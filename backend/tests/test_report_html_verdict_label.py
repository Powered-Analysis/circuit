"""
Pre-rendered report HTML verdict display (PRD 3 §Report-Level Schema) —
falsifying test written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md,
§Report-Level Schema: "Overall Verdict — Good to Go ... / Needs Revision ...
/ Walk Away ... These are display labels; the stored/wire enum values are
`usable` / `needs_revision` / `walk_away` (PRD 9, technical architecture
spec) — 'Good to Go' is the presentation of the `usable` value, not a schema
change." (PRD prose still says `usable`; the wire value itself was renamed
`usable` -> `good_to_go` by PR #164/issue #158, tracked separately as a
conformance gap in issue #161 — not re-litigated here. The point this test
pins is orthogonal and still holds under the rename: the *rendered* verdict
must be the human display label, never the raw wire enum string.)

Governing issue: #156 ("Stored HTML report renders the raw `usable` enum,
not the 'Good to Go' verdict label"), filed as a conformance follow-up to
PR #155 ("relabel verdict Usable as Good to Go"). Issue #156's own body
states the acceptance bar directly: "the live React report shows 'Good to
Go' ... while the pre-rendered HTML for the *same* report ... still shows
`Verdict: usable`" and "No backend test currently pins the rendered verdict
text ... so this is safe for the SDET to spec against." The three display
labels asserted below (Good to Go / Needs Revision / Walk Away) are also the
exact strings `frontend/src/report/constants.ts` maps each wire value to,
confirming these are the ratified labels, not this test's own invention.

`render_report_html` (app/report_html.py) is a pure function over an
`AssembledReport` — no mocking needed, no network/DB boundary crossed.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from app.models.output import AssembledReport, Verdict
from app.report_html import render_report_html


def _report(verdict: Verdict) -> AssembledReport:
    return AssembledReport(
        request_id=uuid4(),
        session_id="session-1",
        verdict=verdict,
        finding_count=0,
        highest_severity=None,
        findings=[],
        findings_by_category={},
        inconclusive_categories=[],
        unavailable_categories=[],
        permalink="/r/abc123",
    )


@pytest.mark.parametrize(
    "verdict,display_label",
    [
        (Verdict.good_to_go, "Good to Go"),
        (Verdict.needs_revision, "Needs Revision"),
        (Verdict.walk_away, "Walk Away"),
    ],
    ids=["good_to_go", "needs_revision", "walk_away"],
)
def test_rendered_html_shows_display_label_not_raw_wire_enum(verdict, display_label):
    """PRD 3: the wire enum value (e.g. `good_to_go`) is a stored/transport
    value, never the string a user reads. The permalink/share HTML surface
    (issue #156) must show the same display label the live React report
    shows for the same verdict, not `report.verdict.value` verbatim."""
    html_out = render_report_html(_report(verdict))

    assert display_label in html_out, (
        f"expected the PRD 3 display label {display_label!r} somewhere in the "
        f"rendered report HTML for Verdict.{verdict.name}, found none — the "
        f"permalink/share HTML surface must show the same human label PRD 3 "
        f"and the live React report use, not the raw wire enum"
    )
    assert verdict.value not in html_out, (
        f"rendered report HTML leaks the raw wire enum {verdict.value!r} instead "
        f"of translating it to its PRD 3 display label {display_label!r} — this is "
        f"issue #156's exact discrepancy: report_html.py:100 renders "
        f"`report.verdict.value` directly with no wire-enum -> display-label map"
    )
