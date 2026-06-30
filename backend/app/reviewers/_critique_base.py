"""Shared base for all prose critique reviewers (PRD 5 / PRD 6)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import anthropic

from app.config import settings
from app.models.output import (
    CritiqueReviewerInput,
    ExtractedContext,
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
)

# Per-finding JSON schema — error_category is set in code (fixed per reviewer)
_FINDING_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "severity": {"type": "string", "enum": ["critical", "standard"]},
        "remediation_outlook": {"type": "string"},
        "not_fixable": {"type": "boolean"},
        "evidence": {"type": "string"},
        "plain_english_explanation": {"type": "string"},
        "next_step": {"type": "string"},
    },
    "required": [
        "severity", "remediation_outlook", "not_fixable",
        "evidence", "plain_english_explanation", "next_step",
    ],
    "additionalProperties": False,
}

OUTPUT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "findings": {"type": "array", "items": _FINDING_SCHEMA},
        "reasoning_summary": {"type": "string"},
    },
    "required": ["findings", "reasoning_summary"],
    "additionalProperties": False,
}

_COMMON_STYLE_FOOTER = """\

--- OUTPUT STYLE ---
Write plain_english_explanation for non-technical business leaders (BizOps, RevOps, Chief of Staff). \
No statistical jargon. Explain why the finding matters in business terms.

Write evidence as a direct quote or close paraphrase of the exact passage that grounds the finding.

Write remediation_outlook as 1–2 plain-language sentences on how hard the finding is to fix.

Write next_step as 1–2 sentences of brief, concrete guidance on how to address the finding.

Write reasoning_summary to be substantive and specific to this submission: describe what you checked, \
what evidence you considered, why you reached your conclusion. Reference specific phrases, metrics, \
or values from the analysis. The chat agent uses this to answer user questions — write in plain English.

PRECISION OVER RECALL: When in doubt, return an empty findings array. A false positive erodes trust \
faster than a missed finding the user never sees. Flag only when evidence is directly present in the text.\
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


def build_user_message(inp: CritiqueReviewerInput) -> str:
    analysis_text = inp.extracted_text or inp.pasted_text or "(no analysis text provided)"
    return (
        f"--- Analysis Context ---\n"
        f"Domain: {inp.analysis_domain}\n"
        f"Type: {inp.analysis_type}\n\n"
        f"{_format_context(inp.extracted_context)}\n\n"
        f"--- Analysis Text ---\n"
        f"{analysis_text}"
    )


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
            plain_english_explanation=item.get("plain_english_explanation", ""),
            next_step=item.get("next_step", ""),
        ))
    return findings


class BaseCritiqueReviewer:
    """Template base — subclasses set category and system_prompt as class attributes."""
    category: ReviewerCategory
    system_prompt: str

    def __init__(self) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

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
                messages=[{"role": "user", "content": build_user_message(inp)}],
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
            )

        findings = _parse_findings(payload, self.category)
        tokens_in = response.usage.input_tokens if response.usage else None
        tokens_out = response.usage.output_tokens if response.usage else None

        return ReviewerResult(
            category=self.category,
            status=ReviewerStatus.success if findings else ReviewerStatus.no_findings,
            findings=findings,
            reasoning_summary=reasoning_summary,
            started_at=started,
            completed_at=completed,
            latency_ms=latency_ms,
            reviewer_backend=backend,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
        )
