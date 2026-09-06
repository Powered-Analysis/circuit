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
    walk_away      — any finding is both critical severity AND not_fixable=True
    needs_revision — any critical finding (all critical findings are necessarily
                     fixable at this point, since walk_away already took priority)
    usable         — no critical findings: an empty finding set, or any number of
                     standard findings (including standard findings marked
                     not_fixable, which do not destroy the analysis)
    """
    if not findings:
        return Verdict.usable
    for f in findings:
        if f.severity == Severity.critical and f.not_fixable:
            return Verdict.walk_away
    for f in findings:
        if f.severity == Severity.critical:
            return Verdict.needs_revision
    return Verdict.usable


_SEVERITY_RANK = {Severity.critical: 0, Severity.standard: 1}


def _sort_findings(findings: list[Finding]) -> list[Finding]:
    """PRD 3 Finding List sort: Severity descending, then Not Fixable first within a tier.

    Called per category (below), not over a merged list: PRD 3 defines the report as
    "seven independently-sorted finding objects," not one aggregated object, so this is
    the report's single authoritative sort — nothing re-sorts findings globally downstream.
    """
    return sorted(findings, key=lambda f: (_SEVERITY_RANK[f.severity], not f.not_fixable))


def assemble_report(
    request_id: UUID,
    session_id: str,
    reviewer_results: dict[ReviewerCategory, ReviewerResult],
) -> AssembledReport:
    all_findings: list[Finding] = []
    findings_by_category: dict[str, list[Finding]] = {}
    inconclusive: list[ReviewerCategory] = []
    unavailable: list[UnavailableCategory] = []

    terminal_failure_statuses = {ReviewerStatus.timeout, ReviewerStatus.api_error, ReviewerStatus.schema_error}

    for category, result in reviewer_results.items():
        if result.status in terminal_failure_statuses:
            unavailable.append(UnavailableCategory(category=category, reason=result.status.value))
        elif result.status == ReviewerStatus.inconclusive:
            inconclusive.append(category)
        elif result.findings:
            sorted_findings = _sort_findings(result.findings)
            findings_by_category[category.value] = sorted_findings
            all_findings.extend(sorted_findings)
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
        inconclusive_categories=inconclusive,
        unavailable_categories=unavailable,
        permalink=f"/r/{request_id}",
    )
