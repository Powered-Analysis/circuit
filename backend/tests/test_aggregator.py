"""Tier 1 — dispatcher/aggregator.py: derive_verdict + assemble_report (PRD 3).

The most important file in the suite: verdict derivation is the one piece of logic
PRD 3 calls out as deterministic and load-bearing (Walk Away is the costliest verdict
error). See prd3_report_output_format_severity_taxonomy.md for the source rules.
"""
from __future__ import annotations

from uuid import uuid4

from app.dispatcher.aggregator import assemble_report, derive_verdict
from app.models.output import ReviewerCategory, ReviewerStatus, Severity, Verdict

from conftest import make_finding, make_reviewer_result


class TestDeriveVerdict:
    def test_no_findings_is_usable(self):
        assert derive_verdict([]) == Verdict.usable

    def test_critical_not_fixable_is_walk_away(self):
        f = make_finding(severity=Severity.critical, not_fixable=True)
        assert derive_verdict([f]) == Verdict.walk_away

    def test_standard_not_fixable_does_not_walk_away(self):
        # PRD 3, explicit edge case: a Standard finding marked Not Fixable does NOT
        # destroy the analysis, so it must not trigger Walk Away.
        f = make_finding(severity=Severity.standard, not_fixable=True)
        assert derive_verdict([f]) == Verdict.needs_revision

    def test_critical_fixable_is_needs_revision_not_walk_away(self):
        f = make_finding(severity=Severity.critical, not_fixable=False)
        assert derive_verdict([f]) == Verdict.needs_revision

    def test_standard_only_is_needs_revision(self):
        # Pins current behavior. PRD 3 leaves the exact Usable/NeedsRevision threshold
        # as an open, deferred decision (Q3-1) — changing this intentionally later is
        # a legitimate spec update, not a regression.
        f = make_finding(severity=Severity.standard)
        assert derive_verdict([f]) == Verdict.needs_revision

    def test_walk_away_wins_regardless_of_position_in_the_list(self):
        findings = [
            make_finding(severity=Severity.standard),
            make_finding(severity=Severity.critical, not_fixable=False),
            make_finding(severity=Severity.critical, not_fixable=True),
        ]
        assert derive_verdict(findings) == Verdict.walk_away


class TestAssembleReport:
    def test_groups_findings_by_category_and_counts_total(self):
        f1 = make_finding(category=ReviewerCategory.measurement, severity=Severity.standard)
        f2 = make_finding(category=ReviewerCategory.measurement, severity=Severity.critical)
        results = {
            ReviewerCategory.measurement: make_reviewer_result(
                ReviewerCategory.measurement, status=ReviewerStatus.success, findings=[f1, f2]
            ),
        }

        report = assemble_report(uuid4(), "sess-1", results)

        assert report.finding_count == 2
        assert report.findings_by_category["measurement"] == [f1, f2]
        assert report.verdict == Verdict.needs_revision
        assert report.highest_severity == Severity.critical

    def test_terminal_failure_marks_unavailable_and_excludes_from_findings(self):
        results = {
            ReviewerCategory.outliers: make_reviewer_result(
                ReviewerCategory.outliers, status=ReviewerStatus.timeout, findings=None
            ),
        }

        report = assemble_report(uuid4(), "sess-2", results)

        assert len(report.unavailable_categories) == 1
        assert report.unavailable_categories[0].category == ReviewerCategory.outliers
        assert report.unavailable_categories[0].reason == "timeout"
        assert "outliers" not in report.findings_by_category

    def test_api_error_status_is_also_terminal(self):
        results = {
            ReviewerCategory.missing_data: make_reviewer_result(
                ReviewerCategory.missing_data, status=ReviewerStatus.api_error, findings=None
            ),
        }

        report = assemble_report(uuid4(), "sess-3", results)

        assert report.unavailable_categories[0].reason == "api_error"

    def test_no_findings_status_is_not_silently_omitted(self):
        # PRD 5/6: a clean category renders an explicit empty list, never a gap.
        results = {
            ReviewerCategory.selection_bias: make_reviewer_result(
                ReviewerCategory.selection_bias, status=ReviewerStatus.no_findings, findings=[]
            ),
        }

        report = assemble_report(uuid4(), "sess-4", results)

        assert report.findings_by_category["selection_bias"] == []
        assert report.unavailable_categories == []

    def test_highest_severity_is_none_when_no_findings_anywhere(self):
        results = {
            ReviewerCategory.measurement: make_reviewer_result(
                ReviewerCategory.measurement, status=ReviewerStatus.no_findings, findings=[]
            ),
        }

        report = assemble_report(uuid4(), "sess-5", results)

        assert report.highest_severity is None
        assert report.verdict == Verdict.usable

    def test_highest_severity_is_standard_when_no_critical_findings_present(self):
        f = make_finding(severity=Severity.standard)
        results = {
            ReviewerCategory.measurement: make_reviewer_result(
                ReviewerCategory.measurement, status=ReviewerStatus.success, findings=[f]
            ),
        }

        report = assemble_report(uuid4(), "sess-6", results)

        assert report.highest_severity == Severity.standard

    def test_permalink_shape(self):
        request_id = uuid4()

        report = assemble_report(request_id, "sess-7", {})

        assert report.permalink == f"/r/{request_id}"
