"""Shared stub machinery for Phase 1 critique reviewers."""
from __future__ import annotations

import asyncio
import random
from datetime import datetime, timezone

from app.config import settings
from app.models.output import (
    CritiqueReviewerInput,
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
)

_BACKEND = f"{settings.reviewer_model}-stub"


def _stub_finding(category: ReviewerCategory, severity: Severity = Severity.standard) -> Finding:
    return Finding(
        error_category=category,
        severity=severity,
        title=f"[STUB] Possible {category.value.replace('_', ' ')} issue",
        remediation_outlook="[STUB] This finding can likely be addressed through revision.",
        not_fixable=False,
        evidence="[STUB] The analysis states a result without accounting for a key confounding factor.",
        explanation=f"[STUB] Potential {category.value.replace('_', ' ')} issue detected in the submitted analysis.",
        next_step=f"[STUB] Ask your analytics tool: 'Does this analysis account for {category.value.replace('_', ' ')} concerns?'",
    )


class StubCritiqueReviewer:
    def __init__(self, category: ReviewerCategory, finding_count: int = 1) -> None:
        self.category = category
        self.finding_count = finding_count

    async def review(self, inp: CritiqueReviewerInput) -> ReviewerResult:
        started = datetime.now(timezone.utc)
        # Stagger latency 0.3–2.0 s to simulate realistic async fan-out
        await asyncio.sleep(random.uniform(0.3, 2.0))
        completed = datetime.now(timezone.utc)

        findings = [_stub_finding(self.category) for _ in range(self.finding_count)]
        status = ReviewerStatus.success if findings else ReviewerStatus.no_findings

        finding_label = (
            "No issues detected." if not findings
            else f"{len(findings)} potential issue{'s' if len(findings) > 1 else ''} found."
        )

        return ReviewerResult(
            category=self.category,
            status=status,
            findings=findings,
            reasoning_summary=(
                f"[STUB] Reviewed for {self.category.value.replace('_', ' ')} issues. "
                f"{finding_label}"
            ),
            started_at=started,
            completed_at=completed,
            latency_ms=int((completed - started).total_seconds() * 1000),
            reviewer_backend=_BACKEND,
        )
