"""Small sample / high variance reviewer — Phase 2: replace stub (PRD 6)."""
from app.reviewers._stub_base import StubCritiqueReviewer
from app.models.output import ReviewerCategory

SmallSampleReviewer = lambda: StubCritiqueReviewer(ReviewerCategory.small_sample_high_variance, emit_finding=True)
