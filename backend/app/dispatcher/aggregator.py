"""Verdict derivation and report assembly (PRD 3 / PRD 4)."""
from __future__ import annotations

from uuid import UUID

from app.models.output import (
    ALL_CATEGORIES,
    AssembledReport,
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    ReviewNotice,
    Severity,
    UnavailableCategory,
    Verdict,
)


def derive_verdict(findings: list[Finding]) -> Verdict:
    """
    walk_away      — any finding is both critical severity AND not_fixable=True
    needs_revision — any critical finding (all critical findings are necessarily
                     fixable at this point, since walk_away already took priority)
    good_to_go     — no critical findings: an empty finding set, or any number of
                     standard findings (including standard findings marked
                     not_fixable, which do not destroy the analysis)
    """
    if not findings:
        return Verdict.good_to_go
    for f in findings:
        if f.severity == Severity.critical and f.not_fixable:
            return Verdict.walk_away
    for f in findings:
        if f.severity == Severity.critical:
            return Verdict.needs_revision
    return Verdict.good_to_go


_SEVERITY_RANK = {Severity.critical: 0, Severity.standard: 1}
_CATEGORY_RANK = {cat: i for i, cat in enumerate(ALL_CATEGORIES)}


def _sort_findings(findings: list[Finding]) -> list[Finding]:
    """PRD 3 Finding List sort: Severity descending, then Not Fixable first within a
    severity tier, then canonical ReviewerCategory order as a deterministic tie-break.

    Used both for the authoritative flat report.findings list (all three keys matter)
    and for each findings_by_category list (where the category key is constant, so the
    first two keys do all the ordering). Severity is the report's organizing principle;
    category is a per-finding tie-break, never a grouping level that outranks severity.
    """
    return sorted(
        findings,
        key=lambda f: (_SEVERITY_RANK[f.severity], not f.not_fixable, _CATEGORY_RANK[f.error_category]),
    )


def assemble_report(
    request_id: UUID,
    session_id: str,
    reviewer_results: dict[ReviewerCategory, ReviewerResult],
    review_notices: list[ReviewNotice] | None = None,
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

    # PRD 3 Finding List: canonical ReviewerCategory order is the deterministic
    # cross-finding tie-break, so the per-category grouping is keyed in that order
    # too — not the dispatcher's nondeterministic completion order (reviewer_results
    # is filled by asyncio.as_completed). Re-key here rather than in the loop so only
    # categories that actually reported (success/no_findings) appear, exactly as
    # before; failed/inconclusive ones stay in their own lists below.
    findings_by_category = {
        cat.value: findings_by_category[cat.value]
        for cat in ALL_CATEGORIES
        if cat.value in findings_by_category
    }

    flat_findings = _sort_findings(all_findings)
    verdict = derive_verdict(flat_findings)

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
        findings=flat_findings,
        findings_by_category=findings_by_category,
        inconclusive_categories=inconclusive,
        unavailable_categories=unavailable,
        review_notices=review_notices or [],
        permalink=f"/r/{request_id}",
    )
