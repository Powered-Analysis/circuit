"""Correlation vs. causation reviewer — Phase 2: replace stub (PRD 5)."""
from app.reviewers._stub_base import StubCritiqueReviewer
from app.models.output import ReviewerCategory

CorrelationCausationReviewer = lambda: StubCritiqueReviewer(ReviewerCategory.correlation_causation, emit_finding=False)
