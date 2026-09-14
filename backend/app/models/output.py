"""Output models: findings, reviewer results, and assembled reports (PRD 3)."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, field_validator


class ReviewerCategory(str, Enum):
    measurement = "measurement"
    dgp = "dgp"
    causality = "causality"
    size_and_variance = "size_and_variance"
    missing_data = "missing_data"
    outliers = "outliers"
    data_visualization = "data_visualization"


ALL_CATEGORIES = list(ReviewerCategory)


class Severity(str, Enum):
    critical = "critical"
    standard = "standard"


class Finding(BaseModel):
    error_category: ReviewerCategory
    severity: Severity
    # Reviewer-generated short label that uniquely identifies a finding when category+severity repeats (issue #190)
    title: str
    remediation_outlook: str
    not_fixable: bool = False
    evidence: str
    explanation: str
    next_step: str


class ReviewerStatus(str, Enum):
    success = "success"
    timeout = "timeout"
    schema_error = "schema_error"
    api_error = "api_error"
    no_findings = "no_findings"
    inconclusive = "inconclusive"


class ReviewerResult(BaseModel):
    category: ReviewerCategory
    status: ReviewerStatus
    findings: list[Finding] | None = None
    reasoning_summary: str | None = None
    # PRD 4b — summarized reasoning *process*, loaded on demand by the chat agent (distinct from reasoning_summary)
    thinking_summary: str | None = None
    error_detail: str | None = None
    started_at: datetime
    completed_at: datetime
    latency_ms: int
    reviewer_backend: str
    tokens_in: int | None = None
    tokens_out: int | None = None
    prompt_hash: str | None = None  # sha256(system_prompt)[:12] — pins the exact prompt text used


class PromptProvenance(BaseModel):
    """Content-addressed provenance for one assembled reviewer prompt, written to the
    `prompts` registry (PRD 9 / PRD 7) so prompt_hash on reviewer_log/context_log
    dereferences to recoverable text."""
    prompt_hash: str
    reviewer_category: str  # a ReviewerCategory value, or "context"
    system_prompt_text: str
    user_template_hash: str | None = None
    user_template_text: str | None = None
    model: str
    effort: str
    thinking_display: str
    max_tokens: int
    output_schema: dict


# ── Context reviewer ──────────────────────────────────────────────────────────

class ExtractedContext(BaseModel):
    research_question: str | None = None
    data_sources: str | None = None
    hypotheses: str | None = None
    analytic_methods: str | None = None
    key_findings: str | None = None


class ContextRejectionType(str, Enum):
    raw_data = "raw_data"
    conversational_prompt = "conversational_prompt"
    non_analytical = "non_analytical"
    incoherent = "incoherent"
    not_english = "not_english"
    other = "other"


class ReviewNotice(str, Enum):
    english_portion_only = "english_portion_only"


class ContextStatus(str, Enum):
    success = "success"
    timeout = "timeout"
    schema_error = "schema_error"
    api_error = "api_error"
    extraction_error = "extraction_error"


class ContextReviewerResult(BaseModel):
    context_approved: bool
    rejection_type: ContextRejectionType | None = None
    rejection_message: str | None = None
    analysis_domain: str | None = None
    analysis_type: str | None = None
    extracted_text: str | None = None  # one-time attachment transcription; distinct from pasted_text, not a copy of it
    extracted_context: ExtractedContext | None = None
    review_notices: list[ReviewNotice] | None = None  # null on reject; [] on a clean accept
    reasoning_summary: str  # required, non-empty
    # PRD 4b — summarized reasoning *process*, loaded on demand by the chat agent (distinct from reasoning_summary)
    thinking_summary: str | None = None
    status: ContextStatus
    error_detail: str | None = None
    started_at: datetime
    completed_at: datetime
    latency_ms: int
    reviewer_backend: str
    tokens_in: int | None = None
    tokens_out: int | None = None
    prompt_hash: str | None = None  # sha256(system_prompt)[:12] — pins the exact prompt text used

    @field_validator("reasoning_summary")
    @classmethod
    def summary_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("reasoning_summary must not be empty")
        return v


# ── Input passed to critique reviewers ───────────────────────────────────────

class CritiqueFigure(BaseModel):
    content_bytes: bytes
    mime_type: str
    position: int  # submission_attachments.position (0-based index in submission order) — the PRD 6 evidence reference key
    filename: str

    model_config = {"arbitrary_types_allowed": True}


class CritiqueReviewerInput(BaseModel):
    request_id: UUID
    pasted_text: str | None = None
    extracted_text: str | None = None  # attachment transcription from the context reviewer; combined with pasted_text, not a substitute for it
    figures: list[CritiqueFigure] = []  # data_visualization reviewer only; every uploaded figure, in submission order
    analysis_domain: str
    analysis_type: str
    extracted_context: ExtractedContext

    model_config = {"arbitrary_types_allowed": True}


# ── Assembled report ──────────────────────────────────────────────────────────

class Verdict(str, Enum):
    # Member name and wire/stored value are both `good_to_go` per Nicky's canonical
    # PR #155 review (supersedes PRD 3/9's `usable` wording) — issue #158.
    good_to_go = "good_to_go"
    needs_revision = "needs_revision"
    walk_away = "walk_away"


class UnavailableCategory(BaseModel):
    category: ReviewerCategory
    reason: str  # "timeout" | "api_error" | "schema_error"


RAW_DATA_DISCLAIMER = (
    "Circuit does not yet analyze raw datasets. These results are limited to what can be "
    "read from your analysis text and figures — treat them as a starting point, not a full "
    "data audit."
)


class AssembledReport(BaseModel):
    request_id: UUID
    session_id: str
    verdict: Verdict
    finding_count: int
    highest_severity: Severity | None
    findings: list[Finding]  # PRD 3 Finding List: the authoritative flat render order, globally sorted (severity desc → not_fixable first → canonical category order). findings_by_category is retained for the chat agent / per-category outcome surfacing.
    findings_by_category: dict[str, list[Finding]]
    inconclusive_categories: list[ReviewerCategory] = []
    unavailable_categories: list[UnavailableCategory]
    review_notices: list[ReviewNotice] = []
    permalink: str
    disclaimer: str = RAW_DATA_DISCLAIMER
