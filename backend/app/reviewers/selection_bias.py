"""Selection bias reviewer — Phase 2: replace stub with Anthropic call (PRD 5)."""
from app.reviewers._stub_base import StubCritiqueReviewer
from app.models.output import ReviewerCategory

SelectionBiasReviewer = lambda: StubCritiqueReviewer(ReviewerCategory.selection_bias, emit_finding=True)
