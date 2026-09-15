"""
The pre-rendered report HTML (`app.report_html.render_report_html`) is the
durable, recoverable report artifact — there is no `final_report` blob (XC-1);
the stored HTML page keyed by the hashed `request_id` is what a permalink or a
share link serves (PRD 3 §Persistence / PRD 9b / XC-10, PRD 10 §Report
Recovery). These are spec-first, falsifying tests over that renderer.

Governing spec: refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md
  - §Report-Level Schema / Flat dataset disclaimer: every report carries the
    single flat disclaimer once — "Circuit does not yet analyze raw datasets.
    These results are limited to what can be read from your analysis text and
    figures — treat them as a starting point, not a full data audit."
  - §Finding List: "a single report-level array spanning all categories ...
    never grouped by reviewer category", grouped under severity tiers (Critical
    before Standard) with Not Fixable marked.
  - §Per-Category Outcome States: every category resolves to exactly one of
    No finding / Insufficient information (inconclusive) / Technical failure
    (timeout|schema_error|api_error), and is "never silently omitted".
And refs/circuit-prds/v1/prd9_data_logging_privacy.md §XC-9 / report_html
docstring: the snapshot is built from user-submitted analysis text, so every
dynamic string is HTML-escaped.

Coverage gap (V&V audit): `test_report_html_verdict_label.py` pins the verdict
display label and `test_review_notices_english_portion.py` pins review-notice
rendering and `test_finding_title_field.py` pins the title; nothing else about
the durable recovery artifact was asserted. `render_report_html` is a pure
function — no mocking, no boundary crossed.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from app.models.output import (
    AssembledReport,
    Finding,
    ReviewerCategory,
    Severity,
    UnavailableCategory,
    Verdict,
)
from app.report_html import render_report_html

# PRD 3 §Report-Level Schema flat dataset disclaimer — pinned to the PRD literal,
# not to the app's RAW_DATA_DISCLAIMER constant, so a copy edit that drifts from
# the spec fails here instead of silently agreeing with itself.
_DISCLAIMER_LITERAL = (
    "Circuit does not yet analyze raw datasets. These results are limited to what "
    "can be read from your analysis text and figures — treat them as a starting "
    "point, not a full data audit."
)


def _finding(
    category: ReviewerCategory = ReviewerCategory.measurement,
    severity: Severity = Severity.standard,
    not_fixable: bool = False,
    *,
    title: str = "Vague success metric",
    remediation_outlook: str = "Clarify the definition.",
    evidence: str = "the analysis states X",
    explanation: str = "This matters because Y.",
    next_step: str = "Do Z.",
) -> Finding:
    return Finding(
        error_category=category,
        severity=severity,
        title=title,
        remediation_outlook=remediation_outlook,
        not_fixable=not_fixable,
        evidence=evidence,
        explanation=explanation,
        next_step=next_step,
    )


def _report(
    findings: list[Finding] | None = None,
    *,
    findings_by_category: dict[str, list[Finding]] | None = None,
    inconclusive: list[ReviewerCategory] | None = None,
    unavailable: list[UnavailableCategory] | None = None,
    verdict: Verdict = Verdict.good_to_go,
    highest: Severity | None = None,
) -> AssembledReport:
    findings = findings or []
    return AssembledReport(
        request_id=uuid4(),
        session_id="session-1",
        verdict=verdict,
        finding_count=len(findings),
        highest_severity=highest,
        findings=findings,
        findings_by_category=findings_by_category or {},
        inconclusive_categories=inconclusive or [],
        unavailable_categories=unavailable or [],
        permalink="/r/abc",
    )


# ── Flat dataset disclaimer (PRD 3 §Report-Level Schema) ─────────────────────

def test_report_html_renders_the_flat_dataset_disclaimer_once():
    """Every report carries the single flat v1 disclaimer — the recovery snapshot
    must not drop it. Pinned to the PRD literal and asserted to appear exactly once."""
    html = render_report_html(_report([_finding()]))
    assert _DISCLAIMER_LITERAL in html
    assert html.count(_DISCLAIMER_LITERAL) == 1


def test_report_html_renders_the_disclaimer_even_on_a_zero_finding_report():
    """The disclaimer is report-level, not per-finding — a clean report still carries it."""
    html = render_report_html(_report([]))
    assert _DISCLAIMER_LITERAL in html


# ── Finding list grouped by severity tier, not category (PRD 3 §Finding List) ─

def test_report_html_groups_findings_under_severity_tiers_critical_before_standard():
    """PRD 3: one list across all categories, grouped under severity-tier headers
    with Critical before Standard — never grouped by reviewer category."""
    findings = [
        _finding(ReviewerCategory.dgp, Severity.standard, title="Standard one"),
        _finding(ReviewerCategory.measurement, Severity.critical, title="Critical one"),
    ]
    html = render_report_html(_report(findings, verdict=Verdict.needs_revision, highest=Severity.critical))

    assert "<h2>Critical findings</h2>" in html
    assert "<h2>Standard findings</h2>" in html
    # Critical tier is rendered above the Standard tier.
    assert html.index("<h2>Critical findings</h2>") < html.index("<h2>Standard findings</h2>")
    # Both categories' findings appear in the single flat render (spanning categories).
    assert "Critical one" in html and "Standard one" in html
    # Not grouped by category: no reviewer-category display label is used as a section header.
    assert "<h2>Measurement" not in html
    assert "<h2>DGP" not in html


def test_report_html_omits_a_severity_tier_header_when_that_tier_is_empty():
    """A standard-only report has no 'Critical findings' header (and vice versa) —
    the tier header only appears when that tier has findings."""
    html = render_report_html(_report([_finding(severity=Severity.standard)], highest=Severity.standard))
    assert "<h2>Standard findings</h2>" in html
    assert "Critical findings" not in html


def test_report_html_marks_a_not_fixable_finding_and_leaves_fixable_ones_unmarked():
    """not_fixable is surfaced on the card; a fully-fixable report carries no such mark."""
    unfixable = render_report_html(
        _report(
            [_finding(severity=Severity.critical, not_fixable=True)],
            verdict=Verdict.walk_away,
            highest=Severity.critical,
        )
    )
    assert "not fixable" in unfixable

    fixable = render_report_html(_report([_finding(severity=Severity.standard, not_fixable=False)]))
    assert "not fixable" not in fixable


# ── Per-category outcome states never silently omitted (PRD 3 §Outcome States) ─

def test_report_html_surfaces_categories_with_no_findings():
    """A category that ran clean (no_findings -> empty list in findings_by_category)
    must be listed by name, not silently dropped from the snapshot."""
    html = render_report_html(
        _report(findings_by_category={ReviewerCategory.outliers.value: []})
    )
    assert "Categories with no findings" in html
    assert "Outliers" in html


def test_report_html_surfaces_inconclusive_categories():
    """The insufficient-information outcome state is surfaced explicitly."""
    html = render_report_html(_report(inconclusive=[ReviewerCategory.missing_data]))
    assert "Inconclusive categories" in html
    assert "Missing Data" in html


@pytest.mark.parametrize("reason", ["timeout", "schema_error", "api_error"])
def test_report_html_surfaces_unavailable_categories_with_their_reason(reason):
    """The technical-failure outcome state (timeout|schema_error|api_error) is
    surfaced explicitly with its reason, never silently omitted."""
    html = render_report_html(
        _report(unavailable=[UnavailableCategory(category=ReviewerCategory.causality, reason=reason)])
    )
    assert "Unavailable categories" in html
    assert "Causality" in html
    assert reason in html


# ── User-content escaping (PRD 9b — snapshot is built from submitted text) ────

def test_report_html_escapes_user_supplied_finding_fields():
    """Evidence/explanation/next_step quote user-submitted analysis text, so an
    injected tag must be HTML-escaped, never emitted raw into the stored page."""
    injected = "<script>alert('xss')</script>"
    html = render_report_html(
        _report(
            [
                _finding(
                    evidence=injected,
                    explanation=injected,
                    next_step=injected,
                    remediation_outlook=injected,
                )
            ]
        )
    )
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
