"""Context reviewer — Phase 1 stub. Replace with real Anthropic call in Phase 2 (PRD 4a)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.config import settings
from app.models.input import RawSubmissionInput
from app.models.output import (
    ContextRejectionType,
    ContextReviewerResult,
    ContextStatus,
    ExtractedContext,
)

_BACKEND = f"{settings.reviewer_model}-stub"


class ContextReviewer:
    async def review(self, inp: RawSubmissionInput) -> ContextReviewerResult:
        started = datetime.now(timezone.utc)
        # Simulate latency
        await asyncio.sleep(0.5)

        text = inp.pasted_text or ""

        # Stub rejection: anything too short
        if len(text.strip()) < 50 and not inp.attachments:
            completed = datetime.now(timezone.utc)
            return ContextReviewerResult(
                context_approved=False,
                rejection_type=ContextRejectionType.non_analytical,
                rejection_message="The submission does not appear to contain a reviewable analysis. Please paste or upload an analysis report.",
                reasoning_summary="Input was too short and contained no attachments; cannot be an analysis.",
                status=ContextStatus.success,
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=_BACKEND,
            )

        completed = datetime.now(timezone.utc)
        return ContextReviewerResult(
            context_approved=True,
            analysis_domain="marketing analytics",
            analysis_type="observational",
            extracted_text=text,  # passthrough in stub; real version parses PDFs here
            extracted_context=ExtractedContext(
                research_question="Does the marketing campaign drive incremental revenue?",
                data_sources="CRM export, Q3 2024 transactions",
                hypotheses="Treated customers show higher LTV than untreated",
                analytic_methods="Difference-in-differences on matched cohorts",
                key_findings="Campaign attributed to 12% revenue lift (p=0.03)",
            ),
            reasoning_summary=(
                "[STUB] Accepted: input contains pasted text resembling a marketing analysis. "
                "Domain inferred as marketing analytics. Methodology appears observational."
            ),
            status=ContextStatus.success,
            started_at=started,
            completed_at=completed,
            latency_ms=int((completed - started).total_seconds() * 1000),
            reviewer_backend=_BACKEND,
        )
