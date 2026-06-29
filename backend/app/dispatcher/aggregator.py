"""Verdict derivation and report assembly (PRD 3 / PRD 4)."""
from __future__ import annotations

from uuid import UUID

from app.models.output import (
    AssembledReport,
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
    UnavailableCategory,
    Verdict,
)


def derive_verdict(findings: list[Finding]) -> Verdict:
    """
    walk_away  — any finding is both critical severity AND not_fixable=True
    needs_revision — any critical finding (fixable), or any standard finding
    usable     — no findings
    """
    if not findings:
        return Verdict.usable
    for f in findings:
        if f.severity == Severity.critical and f.not_fixable:
            return Verdict.walk_away
    for f in findings:
        if f.severity == Severity.critical:
            return Verdict.needs_revision
    return Verdict.needs_revision


def assemble_report(
    request_id: UUID,
    session_id: str,
    reviewer_results: dict[ReviewerCategory, ReviewerResult],
) -> AssembledReport:
    all_findings: list[Finding] = []
    findings_by_category: dict[str, list[Finding]] = {}
    unavailable: list[UnavailableCategory] = []

    terminal_failure_statuses = {ReviewerStatus.timeout, ReviewerStatus.api_error, ReviewerStatus.schema_error}

    for category, result in reviewer_results.items():
        if result.status in terminal_failure_statuses:
            unavailable.append(UnavailableCategory(category=category, reason=result.status.value))
        elif result.findings:
            findings_by_category[category.value] = result.findings
            all_findings.extend(result.findings)
        else:
            findings_by_category[category.value] = []

    verdict = derive_verdict(all_findings)

    highest: Severity | None = None
    if all_findings:
        if any(f.severity == Severity.critical for f in all_findings):
            highest = Severity.critical
        else:
            highest = Severity.standard

    return AssembledReport(
        request_id=request_id,
        session_id=session_id,
        verdict=verdict,
        finding_count=len(all_findings),
        highest_severity=highest,
        findings_by_category=findings_by_category,
        unavailable_categories=unavailable,
        permalink=f"/r/{request_id}",
    )
