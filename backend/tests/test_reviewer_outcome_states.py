"""
Per-Category Outcome States (PRD 3 §Per-Category Outcome States) — falsifying
tests written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md,
lines 65-69:
  - "Every category resolves to exactly one of three outcomes, and each is
    surfaced to the user explicitly — never silently omitted."
  - "Insufficient information — the reviewer ran cleanly but could not assess
    the category ... (`reviewer_log.status = inconclusive`)."
  - "Technical failure — the reviewer errored or timed out (`reviewer_log.status`
    in `timeout` | `schema_error` | `api_error`)."
  - (The third outcome, a clean pass, is a `success`/`no_findings` category
    surfaced via `findings_by_category`, per PRD 10's "What did Circuit
    check?" section.)

Governing issue: #22 ("C12: Frontend 3 - report"), closed by PR #103, lists
"the three explicit null states (no finding / insufficient information /
technical failure - never silently omitted)" as an acceptance criterion. PR
#103 (`frontend/src/report/OutcomeStateNotice.tsx`, `WhatDidCircuitCheck.tsx`)
renders these three states purely by which list a category lands in
(`findings_by_category` / `inconclusive_categories` / `unavailable_categories`)
— see `OutcomeStateNotice`'s `kind: 'inconclusive' | 'unavailable'` prop and
`types.ts::ReportPayload`. None of that categorization logic is re-implemented
or testable from the frontend; it lives entirely in
`app/dispatcher/aggregator.py::assemble_report`, which has no prior test
coverage for this three-way split (the existing `test_verdict_and_finding_list.py`
only exercises `success`/`no_findings` categories). This file falsifies the
backend contract the new report UI depends on to render the three states
correctly and never drop a category silently.

`assemble_report` is a pure function — no mocking needed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.dispatcher.aggregator import assemble_report
from app.models.output import (
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
)


def _finding(category: ReviewerCategory) -> Finding:
    return Finding(
        error_category=category,
        severity=Severity.standard,
        not_fixable=False,
        remediation_outlook="minor tweak",
        evidence="the analysis states X",
        explanation="This matters because Y.",
        next_step="Do Z.",
    )


def _result(category: ReviewerCategory, status: ReviewerStatus, findings=None) -> ReviewerResult:
    now = datetime.now(timezone.utc)
    return ReviewerResult(
        category=category,
        status=status,
        findings=findings,
        reasoning_summary="ok",
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend="test",
    )


@pytest.mark.parametrize(
    "status",
    [ReviewerStatus.timeout, ReviewerStatus.schema_error, ReviewerStatus.api_error],
    ids=["timeout", "schema_error", "api_error"],
)
def test_technical_failure_statuses_land_in_unavailable_with_matching_reason(status):
    """PRD 3: 'Technical failure ... status in timeout | schema_error | api_error.'
    All three must be surfaced as unavailable, each carrying its own reason —
    not collapsed into a single generic failure string."""
    reviewer_results = {ReviewerCategory.measurement: _result(ReviewerCategory.measurement, status)}

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    assert len(report.unavailable_categories) == 1
    assert report.unavailable_categories[0].category == ReviewerCategory.measurement
    assert report.unavailable_categories[0].reason == status.value
    assert report.inconclusive_categories == []
    assert ReviewerCategory.measurement.value not in report.findings_by_category


def test_inconclusive_status_lands_in_inconclusive_not_unavailable():
    """PRD 3: 'Insufficient information ... status = inconclusive' is a
    distinct outcome from a technical failure — 'nothing errored,' so it must
    never be reported as unavailable (which prompts a resubmit affordance the
    inconclusive state explicitly must not show)."""
    reviewer_results = {
        ReviewerCategory.selection_bias: _result(ReviewerCategory.selection_bias, ReviewerStatus.inconclusive),
    }

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    assert report.inconclusive_categories == [ReviewerCategory.selection_bias]
    assert report.unavailable_categories == []
    assert ReviewerCategory.selection_bias.value not in report.findings_by_category


def test_no_category_is_silently_omitted_across_all_three_outcomes():
    """PRD 3: 'Every category resolves to exactly one of three outcomes ...
    never silently omitted.' Exercise all three simultaneously and assert each
    category surfaces in exactly one place, with none dropped."""
    reviewer_results = {
        ReviewerCategory.measurement: _result(ReviewerCategory.measurement, ReviewerStatus.no_findings),
        ReviewerCategory.selection_bias: _result(ReviewerCategory.selection_bias, ReviewerStatus.inconclusive),
        ReviewerCategory.outliers: _result(ReviewerCategory.outliers, ReviewerStatus.timeout),
        ReviewerCategory.missing_data: _result(
            ReviewerCategory.missing_data, ReviewerStatus.success, [_finding(ReviewerCategory.missing_data)]
        ),
    }

    report = assemble_report(uuid4(), "session-1", reviewer_results)

    # Clean pass (no findings) still gets an explicit slot, not an omission.
    assert ReviewerCategory.measurement.value in report.findings_by_category
    assert report.findings_by_category[ReviewerCategory.measurement.value] == []

    # Clean pass with findings.
    assert ReviewerCategory.missing_data.value in report.findings_by_category
    assert len(report.findings_by_category[ReviewerCategory.missing_data.value]) == 1

    # Insufficient information.
    assert report.inconclusive_categories == [ReviewerCategory.selection_bias]

    # Technical failure.
    assert len(report.unavailable_categories) == 1
    assert report.unavailable_categories[0].category == ReviewerCategory.outliers
    assert report.unavailable_categories[0].reason == ReviewerStatus.timeout.value

    # Every category accounted for exactly once, across the three surfaces.
    surfaced = (
        set(report.findings_by_category.keys())
        | {c.value for c in report.inconclusive_categories}
        | {u.category.value for u in report.unavailable_categories}
    )
    assert surfaced == {
        ReviewerCategory.measurement.value,
        ReviewerCategory.selection_bias.value,
        ReviewerCategory.outliers.value,
        ReviewerCategory.missing_data.value,
    }
