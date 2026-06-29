"""Data visualization reviewer — Phase 2: replace stub (PRD 6). Gets figure_bytes in production."""
from app.reviewers._stub_base import StubCritiqueReviewer
from app.models.output import ReviewerCategory

DataVisualizationReviewer = lambda: StubCritiqueReviewer(ReviewerCategory.data_visualization, emit_finding=False)
