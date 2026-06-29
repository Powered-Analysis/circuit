"""Measurement reviewer — Phase 2: replace stub with Anthropic call (PRD 5)."""
from app.reviewers._stub_base import StubCritiqueReviewer
from app.models.output import ReviewerCategory

MeasurementReviewer = lambda: StubCritiqueReviewer(ReviewerCategory.measurement, emit_finding=True)
