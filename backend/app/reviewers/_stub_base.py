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
        remediation_outlook="[STUB] This finding can likely be addressed through revision.",
        not_fixable=False,
        evidence="[STUB] The analysis states a result without accounting for a key confounding factor.",
        plain_english_explanation=f"[STUB] Potential {category.value.replace('_', ' ')} issue detected in the submitted analysis.",
        next_step=f"[STUB] Ask your analytics tool: 'Does this analysis account for {category.value.replace('_', ' ')} concerns?'",
    )


class StubCritiqueReviewer:
    def __init__(self, category: ReviewerCategory, emit_finding: bool = True) -> None:
        self.category = category
        self.emit_finding = emit_finding

    async def review(self, inp: CritiqueReviewerInput) -> ReviewerResult:
        started = datetime.now(timezone.utc)
        # Stagger latency 0.3–2.0 s to simulate realistic async fan-out
        await asyncio.sleep(random.uniform(0.3, 2.0))
        completed = datetime.now(timezone.utc)

        findings = [_stub_finding(self.category)] if self.emit_finding else []
        status = ReviewerStatus.success if findings else ReviewerStatus.no_findings

        return ReviewerResult(
            category=self.category,
            status=status,
            findings=findings if findings else [],
            reasoning_summary=(
                f"[STUB] Reviewed for {self.category.value.replace('_', ' ')} issues. "
                f"{'One potential issue found.' if self.emit_finding else 'No issues detected.'}"
            ),
            started_at=started,
            completed_at=completed,
            latency_ms=int((completed - started).total_seconds() * 1000),
            reviewer_backend=_BACKEND,
        )
