"""Missing data reviewer — Phase 2: replace stub (PRD 6)."""
from app.reviewers._stub_base import StubCritiqueReviewer
from app.models.output import ReviewerCategory

MissingDataReviewer = lambda: StubCritiqueReviewer(ReviewerCategory.missing_data, emit_finding=False)
