"""Outliers reviewer — Phase 2: replace stub (PRD 6)."""
from app.reviewers._stub_base import StubCritiqueReviewer
from app.models.output import ReviewerCategory

OutliersReviewer = lambda: StubCritiqueReviewer(ReviewerCategory.outliers, finding_count=1)
