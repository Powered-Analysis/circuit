"""Shared base for all prose critique reviewers (PRD 5 / PRD 6)."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

import anthropic

from app.config import settings
from app.llm_client import build_anthropic_client
from app.models.output import (
    CritiqueReviewerInput,
    ExtractedContext,
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
)
from app.reviewers._prompt_version import hash_prompt

# Per-finding JSON schema — error_category is set in code (fixed per reviewer)
_FINDING_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "severity": {"type": "string", "enum": ["critical", "standard"]},
        "remediation_outlook": {"type": "string"},
        "not_fixable": {"type": "boolean"},
        "evidence": {"type": "string"},
        "explanation": {"type": "string"},
        "next_step": {"type": "string"},
    },
    "required": [
        "severity", "remediation_outlook", "not_fixable",
        "evidence", "explanation", "next_step",
    ],
    "additionalProperties": False,
}

OUTPUT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "findings": {"type": "array", "items": _FINDING_SCHEMA},
        "reasoning_summary": {"type": "string"},
        "could_not_assess": {"type": "boolean"},
    },
    "required": ["findings", "reasoning_summary", "could_not_assess"],
    "additionalProperties": False,
}

_COMMON_STYLE_FOOTER = """\

--- OUTPUT STYLE ---
Write explanation for non-technical business leaders (BizOps, RevOps, Chief of Staff). \
No statistical jargon. Explain why the finding matters in business terms.

Write evidence as a direct quote or close paraphrase of the exact passage that grounds the finding.

Write remediation_outlook as 1–2 plain-language sentences on how hard the finding is to fix.

Write next_step as 1–2 sentences of brief, concrete guidance on how to address the finding.

Write reasoning_summary to be substantive and specific to this submission: describe what you checked, \
what evidence you considered, why you reached your conclusion. Reference specific phrases, metrics, \
or values from the analysis. The chat agent uses this to answer user questions — write in plain English.

COULD_NOT_ASSESS: Set could_not_assess=true, with an empty findings array, only when the analysis text \
and provided context give you nothing to work with for this category — you genuinely cannot tell either \
way whether it applies. This is different from a clean pass, where you assessed the category and found \
nothing to flag — a clean pass is could_not_assess=false with an empty findings array. Not having the raw \
dataset is NOT grounds for could_not_assess=true — that is a standing v1 limitation you handle finding by \
finding, not an insufficient-information outcome. Never set could_not_assess=true alongside any findings.

PRECISION OVER RECALL: When in doubt, return an empty findings array. A false positive erodes trust \
faster than a missed finding the user never sees. Flag only when evidence is directly present in the text.\
"""

# Appended (before _COMMON_STYLE_FOOTER) by the four PRD 6 computation-native reviewers only.
# PRD 5's three prose-native reviewers ship at full confidence and do not use this footer.
_LIMITATION_AWARE_FOOTER = """

--- LIMITATION-AWARE FRAMING (v1 constraint) ---
You do not have access to the underlying dataset — only the analysis text (and, for Data Visualization, \
an uploaded figure when one is provided). For every finding, state what you could not verify without the \
raw data, and tell the user what to check against it or ask their AI tool \
(e.g., "Ask your AI tool how many records were affected and how missingness was handled"). \
This is a confidence limitation, not a fixability judgment: never set not_fixable=true merely because \
you personally could not verify something from text alone — that flag is about whether the user's \
underlying analysis can be salvaged, not about what you could check. In reasoning_summary, explicitly \
note what you could verify from the text versus what would need the raw data to confirm.\
"""


def _format_context(ctx: ExtractedContext) -> str:
    parts = []
    if ctx.research_question:
        parts.append(f"Research question: {ctx.research_question}")
    if ctx.data_sources:
        parts.append(f"Data sources: {ctx.data_sources}")
    if ctx.hypotheses:
        parts.append(f"Hypotheses: {ctx.hypotheses}")
    if ctx.analytic_methods:
        parts.append(f"Analytic methods: {ctx.analytic_methods}")
    if ctx.key_findings:
        parts.append(f"Key findings: {ctx.key_findings}")
    return "\n".join(parts) if parts else "(none extracted)"


def _build_analysis_text(inp: CritiqueReviewerInput) -> str:
    """Combines pasted text and attachment-extracted text rather than picking one — a user may paste
    supplementary notes/instructions alongside an uploaded report, and neither should be dropped."""
    pasted = inp.pasted_text
    extracted = inp.extracted_text
    if pasted and extracted:
        return (
            f"[User-provided text]\n{pasted}\n\n"
            f"[Attachment analysis text]\n{extracted}"
        )
    if extracted:
        return extracted
    if pasted:
        return pasted
    return "(no analysis text provided)"


def build_user_message(inp: CritiqueReviewerInput) -> str:
    analysis_text = _build_analysis_text(inp)
    return (
        f"--- Analysis Context ---\n"
        f"Domain: {inp.analysis_domain}\n"
        f"Type: {inp.analysis_type}\n\n"
        f"{_format_context(inp.extracted_context)}\n\n"
        f"--- Analysis Text ---\n"
        f"{analysis_text}"
    )


def build_user_content(inp: CritiqueReviewerInput, multimodal: bool) -> str | list[dict]:
    """Text-only for most reviewers; adds an image block per uploaded figure for the Data
    Visualization reviewer (PRD 6), each labeled with its submission position."""
    text = build_user_message(inp)
    if not multimodal or not inp.figures:
        return text
    content: list[dict] = [{"type": "text", "text": text}]
    for fig in inp.figures:
        content.append({
            "type": "text",
            "text": f"--- Uploaded figure (submission position {fig.position}, file: {fig.filename}) ---",
        })
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": fig.mime_type or "image/png",
                "data": base64.standard_b64encode(fig.content_bytes).decode("ascii"),
            },
        })
    return content


def _parse_findings(payload: dict, category: ReviewerCategory) -> list[Finding]:
    findings = []
    for item in payload.get("findings", []):
        try:
            severity = Severity(item.get("severity", "standard"))
        except ValueError:
            severity = Severity.standard
        findings.append(Finding(
            error_category=category,
            severity=severity,
            remediation_outlook=item.get("remediation_outlook", ""),
            not_fixable=bool(item.get("not_fixable", False)),
            evidence=item.get("evidence", ""),
            explanation=item.get("explanation", ""),
            next_step=item.get("next_step", ""),
        ))
    return findings


class BaseCritiqueReviewer:
    """Template base — subclasses set category and system_prompt as class attributes."""
    category: ReviewerCategory
    system_prompt: str
    multimodal: bool = False  # True only for the Data Visualization reviewer (PRD 6)

    def __init__(self) -> None:
        self._client = build_anthropic_client()
        self.prompt_hash = hash_prompt(self.system_prompt)

    async def review(self, inp: CritiqueReviewerInput) -> ReviewerResult:
        started = datetime.now(timezone.utc)
        backend = settings.reviewer_model

        try:
            response = await self._client.messages.create(
                model=settings.reviewer_model,
                max_tokens=8000,
                thinking={"type": "adaptive"},
                output_config={
                    "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
                    "effort": "high",
                },
                system=self.system_prompt,
                messages=[{"role": "user", "content": build_user_content(inp, self.multimodal)}],
            )
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
            completed = datetime.now(timezone.utc)
            return ReviewerResult(
                category=self.category,
                status=ReviewerStatus.api_error,
                error_detail=str(exc),
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=self.prompt_hash,
            )

        try:
            text_block = next(b for b in response.content if b.type == "text")
            payload: dict = json.loads(text_block.text)
        except (StopIteration, json.JSONDecodeError, AttributeError) as exc:
            completed = datetime.now(timezone.utc)
            return ReviewerResult(
                category=self.category,
                status=ReviewerStatus.schema_error,
                error_detail=f"{type(exc).__name__}: {exc}",
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=self.prompt_hash,
            )

        completed = datetime.now(timezone.utc)
        latency_ms = int((completed - started).total_seconds() * 1000)
        reasoning_summary = (payload.get("reasoning_summary") or "").strip()

        if not reasoning_summary:
            return ReviewerResult(
                category=self.category,
                status=ReviewerStatus.schema_error,
                error_detail="reasoning_summary was empty",
                started_at=started,
                completed_at=completed,
                latency_ms=latency_ms,
                reviewer_backend=backend,
                prompt_hash=self.prompt_hash,
            )

        findings = _parse_findings(payload, self.category)
        tokens_in = response.usage.input_tokens if response.usage else None
        tokens_out = response.usage.output_tokens if response.usage else None

        if findings:
            status = ReviewerStatus.success
        elif bool(payload.get("could_not_assess", False)):
            status = ReviewerStatus.inconclusive
        else:
            status = ReviewerStatus.no_findings

        return ReviewerResult(
            category=self.category,
            status=status,
            findings=findings,
            reasoning_summary=reasoning_summary,
            started_at=started,
            completed_at=completed,
            latency_ms=latency_ms,
            reviewer_backend=backend,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            prompt_hash=self.prompt_hash,
        )
