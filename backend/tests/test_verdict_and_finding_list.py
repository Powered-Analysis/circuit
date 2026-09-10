"""
Verdict derivation and the report-level Finding List (PRD 3) — falsifying
tests written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md
  - "Report-Level Schema / Verdict Derivation Logic": Walk Away iff at least
    one finding is both Critical and Not Fixable; else Needs Revision iff at
    least one Critical finding is present (all necessarily fixable at that
    point); else Usable. "Standard findings never move the verdict: any
    number of them — including Standard findings marked Not Fixable, which do
    not destroy the analysis — leaves a report Usable."
  - "Report-Level Schema / Finding List": "a single report-level array
    spanning all categories, sorted by Severity (descending), then by Not
    Fixable (unfixable findings first) within a severity tier, then by
    canonical category order (the Error Category list above) as a
    deterministic tie-break ... the most important and most consequential
    problems first, regardless of which reviewer raised them."
  - Technical Considerations: "assembly flattens the rows' findings into the
    single severity-sorted Finding List (see Report-Level Schema); the merged
    list exists only in the assembled report."

Governing issues:
  - #56 ("Conformance: derive_verdict returns needs_revision for standard-only
    findings"), closed by PR #90.
  - #63 ("Report contract: expose one globally severity-sorted findings
    list"), closed by PR #92 — adds `AssembledReport.findings`, the flat,
    globally-sorted list, kept alongside the per-category dict.
  - #94 ("Pre-existing test failure: findings_by_category keys follow
    dispatch order, not canonical category order"), closed by PR #95 — keys
    `findings_by_category` in canonical `ReviewerCategory` order.

`derive_verdict` and `assemble_report` (app/dispatcher/aggregator.py) are
pure functions — no mocking needed, no network/DB boundary crossed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.dispatcher.aggregator import assemble_report, derive_verdict
from app.models.output import (
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
    Verdict,
)


def _finding(
    category: ReviewerCategory = ReviewerCategory.measurement,
    severity: Severity = Severity.standard,
    not_fixable: bool = False,
) -> Finding:
    return Finding(
        error_category=category,
        severity=severity,
        not_fixable=not_fixable,
        remediation_outlook="minor tweak",
        evidence="the analysis states X",
        explanation="This matters because Y.",
        next_step="Do Z.",
    )


def _result(category: ReviewerCategory, findings: list[Finding]) -> ReviewerResult:
    now = datetime.now(timezone.utc)
    return ReviewerResult(
        category=category,
        status=ReviewerStatus.success if findings else ReviewerStatus.no_findings,
        findings=findings,
        reasoning_summary="ok",
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend="test",
    )


# ── Verdict Derivation Logic (issue #56 acceptance criterion, fixed by #90) ──

@pytest.mark.parametrize(
    "findings,expected",
    [
        ([], Verdict.good_to_go),
        ([_finding(severity=Severity.standard, not_fixable=False)], Verdict.good_to_go),
        ([_finding(severity=Severity.standard, not_fixable=True)], Verdict.good_to_go),
        (
            [
                _finding(severity=Severity.standard, not_fixable=False),
                _finding(severity=Severity.standard, not_fixable=True),
            ],
            Verdict.good_to_go,
        ),
        ([_finding(severity=Severity.critical, not_fixable=False)], Verdict.needs_revision),
        (
            [
                _finding(severity=Severity.critical, not_fixable=False),
                _finding(severity=Severity.standard, not_fixable=True),
            ],
            Verdict.needs_revision,
        ),
        ([_finding(severity=Severity.critical, not_fixable=True)], Verdict.walk_away),
        (
            [
                _finding(severity=Severity.standard, not_fixable=True),
                _finding(severity=Severity.critical, not_fixable=True),
            ],
            Verdict.walk_away,
        ),
    ],
    ids=[
        "no-findings",
        "one-standard-fixable",
        "one-standard-not-fixable",
        "several-standard-mixed-fixability",
        "one-critical-fixable",
        "critical-fixable-plus-standard-not-fixable",
        "one-critical-not-fixable",
        "standard-not-fixable-plus-critical-not-fixable",
    ],
)
def test_derive_verdict_matches_prd3_truth_table(findings, expected):
    assert derive_verdict(findings) == expected


def test_standard_only_report_is_good_to_go_not_needs_revision():
    """Issue #56's exact acceptance criterion — the bug PR #90 fixed: a report
    with findings, none of them Critical, must derive `good_to_go`, not
    `needs_revision`."""
    findings = [
        _finding(severity=Severity.standard, not_fixable=False),
        _finding(severity=Severity.standard, not_fixable=False),
    ]
    assert derive_verdict(findings) == Verdict.good_to_go


def test_fixable_critical_is_needs_revision_not_walk_away():
    """PRD 3: 'a Critical finding that is fixable routes to Needs Revision, not
    Walk Away' — Walk Away requires Critical AND Not Fixable together on the
    same finding."""
    result = derive_verdict([_finding(severity=Severity.critical, not_fixable=False)])
    assert result == Verdict.needs_revision


# ── Finding List (PRD 3 Report-Level Schema) ─────────────────────────────────
#
# SPEC-VS-CODE DISCREPANCY: PRD 3 requires the Finding List to be "a single
# report-level array spanning all categories," with ties (same severity, same
# not_fixable) broken by "canonical category order (the Error Category list
# above)" — deterministic "regardless of which reviewer raised them."
# `AssembledReport` has no such array: it exposes `findings_by_category`, a
# dict whose key order is whatever order the dispatcher's `reviewer_results`
# happened to iterate in, not canonical ReviewerCategory declaration order.
# `_sort_findings` is also only ever called per-category (see
# app/dispatcher/aggregator.py), so the category tie-break is never applied
# at all. The docstring justifying this ("PRD 3 defines the report as 'seven
# independently-sorted finding objects,' not one aggregated object") quotes
# text that does not appear anywhere in
# refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md — the
# PRD says the opposite. Do not weaken this test to match dict-insertion-order
# behavior; the fix is to build the cross-category array PRD 3 specifies.
def test_findings_by_category_follows_canonical_category_order_not_dispatch_order():
    # Two categories, each with a single Standard, fixable finding: same
    # severity/not_fixable tier, so PRD 3's tie-break is canonical
    # ReviewerCategory declaration order — measurement (declared first) must
    # precede data_visualization (declared last), regardless of which order
    # the dispatcher's reviewer_results dict iterates in.
    reviewer_results = {
        ReviewerCategory.data_visualization: _result(
            ReviewerCategory.data_visualization, [_finding(ReviewerCategory.data_visualization)]
        ),
        ReviewerCategory.measurement: _result(
            ReviewerCategory.measurement, [_finding(ReviewerCategory.measurement)]
        ),
    }

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    assert list(report.findings_by_category.keys()) == [
        ReviewerCategory.measurement.value,
        ReviewerCategory.data_visualization.value,
    ], (
        "PRD 3's Finding List must tie-break same-severity/same-fixability findings by "
        "canonical category order regardless of dispatch order, but assemble_report's "
        "findings_by_category preserves reviewer_results iteration order instead"
    )


def test_findings_by_category_keeps_canonical_order_including_no_findings_categories():
    """Issue #94's fix re-keys findings_by_category into canonical order. Falsify it
    against a category that reported `no_findings` (an empty list) interleaved among
    populated ones out of canonical order — the empty category must keep its own
    canonical slot, not be dropped or pushed to either end."""
    reviewer_results = {
        ReviewerCategory.outliers: _result(
            ReviewerCategory.outliers, [_finding(ReviewerCategory.outliers)]
        ),
        ReviewerCategory.measurement: _result(ReviewerCategory.measurement, []),
        ReviewerCategory.selection_bias: _result(
            ReviewerCategory.selection_bias, [_finding(ReviewerCategory.selection_bias)]
        ),
    }

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    assert list(report.findings_by_category.keys()) == [
        ReviewerCategory.measurement.value,
        ReviewerCategory.selection_bias.value,
        ReviewerCategory.outliers.value,
    ]
    assert report.findings_by_category[ReviewerCategory.measurement.value] == []


# ── Report-level flat Finding List (PRD 3 Report-Level Schema, issue #63,
#    fixed by PR #92 / commit f00f02f) ───────────────────────────────────────

def test_report_findings_is_flat_list_spanning_all_categories():
    """Acceptance criterion: AssembledReport exposes a flat findings list, not just
    the per-category dict."""
    reviewer_results = {
        ReviewerCategory.measurement: _result(
            ReviewerCategory.measurement,
            [_finding(ReviewerCategory.measurement, Severity.critical, True)],
        ),
        ReviewerCategory.outliers: _result(
            ReviewerCategory.outliers,
            [_finding(ReviewerCategory.outliers, Severity.standard, False)],
        ),
    }

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    assert len(report.findings) == 2
    assert {f.error_category for f in report.findings} == {
        ReviewerCategory.measurement,
        ReviewerCategory.outliers,
    }


def test_report_findings_sorted_by_severity_then_not_fixable_then_category():
    """PRD 3 Finding List: 'sorted by Severity (descending), then by Not Fixable
    (unfixable findings first) within a severity tier, then by canonical category
    order ... as a deterministic tie-break.' Exercise all three keys together,
    built out of both severity and dispatch order to falsify any single-key sort."""
    reviewer_results = {
        ReviewerCategory.outliers: _result(
            ReviewerCategory.outliers,
            [_finding(ReviewerCategory.outliers, Severity.critical, False)],
        ),
        ReviewerCategory.measurement: _result(
            ReviewerCategory.measurement,
            [_finding(ReviewerCategory.measurement, Severity.critical, True)],
        ),
        ReviewerCategory.selection_bias: _result(
            ReviewerCategory.selection_bias,
            [_finding(ReviewerCategory.selection_bias, Severity.standard, True)],
        ),
        ReviewerCategory.correlation_causation: _result(
            ReviewerCategory.correlation_causation,
            [_finding(ReviewerCategory.correlation_causation, Severity.standard, False)],
        ),
    }

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    assert [f.error_category for f in report.findings] == [
        ReviewerCategory.measurement,  # critical, not fixable
        ReviewerCategory.outliers,  # critical, fixable
        ReviewerCategory.selection_bias,  # standard, not fixable
        ReviewerCategory.correlation_causation,  # standard, fixable
    ]


def test_report_findings_ties_broken_by_canonical_category_order():
    """Same severity/fixability tier across three categories, dispatched out of
    canonical order — the flat list (not just findings_by_category's keys) must
    tie-break by canonical ReviewerCategory declaration order."""
    reviewer_results = {
        ReviewerCategory.data_visualization: _result(
            ReviewerCategory.data_visualization,
            [_finding(ReviewerCategory.data_visualization, Severity.standard, False)],
        ),
        ReviewerCategory.outliers: _result(
            ReviewerCategory.outliers,
            [_finding(ReviewerCategory.outliers, Severity.standard, False)],
        ),
        ReviewerCategory.measurement: _result(
            ReviewerCategory.measurement,
            [_finding(ReviewerCategory.measurement, Severity.standard, False)],
        ),
    }

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    assert [f.error_category for f in report.findings] == [
        ReviewerCategory.measurement,
        ReviewerCategory.outliers,
        ReviewerCategory.data_visualization,
    ]


def test_findings_by_category_retained_alongside_flat_findings():
    """Acceptance criterion: 'Keeping findings_by_category alongside it is fine
    ... the flat list is the authoritative render order.' Both must agree on the
    same (sorted) findings for a single-category report."""
    reviewer_results = {
        ReviewerCategory.measurement: _result(
            ReviewerCategory.measurement, [_finding(ReviewerCategory.measurement)]
        ),
    }

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    assert report.findings_by_category[ReviewerCategory.measurement.value] == report.findings
