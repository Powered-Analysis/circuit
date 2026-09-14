"""Stable reviewer interface — the dispatcher only ever sees this contract."""
from __future__ import annotations

from typing import Protocol

from app.models.input import RawSubmissionInput
from app.models.output import ContextReviewerResult, CritiqueReviewerInput, ReviewerResult


class ContextReviewerProtocol(Protocol):
    async def review(
        self, inp: RawSubmissionInput, *, effort: str | None = None
    ) -> ContextReviewerResult:
        """`effort` overrides the configured adaptive-thinking effort for this one
        call; the dispatcher passes it only on the reduced-effort retry after a
        timeout (PRD 4). None means "use the configured default"."""
        ...


class CritiqueReviewerProtocol(Protocol):
    async def review(
        self, inp: CritiqueReviewerInput, *, effort: str | None = None
    ) -> ReviewerResult:
        """`effort` overrides the configured adaptive-thinking effort for this one
        call; the dispatcher passes it only on the reduced-effort retry after a
        timeout (PRD 4). None means "use the configured default"."""
        ...
