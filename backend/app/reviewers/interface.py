"""Stable reviewer interface — the dispatcher only ever sees this contract."""
from __future__ import annotations

from typing import Protocol

from app.models.input import RawSubmissionInput
from app.models.output import ContextReviewerResult, CritiqueReviewerInput, ReviewerResult


class ContextReviewerProtocol(Protocol):
    async def review(self, inp: RawSubmissionInput) -> ContextReviewerResult:
        ...


class CritiqueReviewerProtocol(Protocol):
    async def review(self, inp: CritiqueReviewerInput) -> ReviewerResult:
        ...
