"""Context reviewer — PRD 4a gate + extraction via Anthropic structured outputs."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

import anthropic

from app.config import settings
from app.models.input import ACCEPTED_FIGURE_MIME_TYPES, RawSubmissionInput
from app.models.output import (
    ContextRejectionType,
    ContextReviewerResult,
    ContextStatus,
    ExtractedContext,
)
from app.reviewers._prompt_version import hash_prompt

_SYSTEM_PROMPT = """\
You are an expert statistical analyst acting as a context reviewer for an analysis critique tool.

Your job has two parts:
1. GATE: Decide whether the submission contains a reviewable quantitative or statistical analysis.
2. EXTRACT: If it passes, extract structured context that will guide seven downstream critique reviewers.

ACCEPT the submission if it contains an analysis report with quantitative findings — statistical tests,
model outputs, experimental results, A/B test summaries, regression analyses, or similar analytical work.

REJECT with the appropriate rejection_type if:
- raw_data: Raw data tables or spreadsheet dumps with no analysis narrative
- conversational_prompt: A question, request, or prompt rather than a completed analysis
- non_analytical: Qualitative writing, news articles, opinion pieces, or non-analytical content
- incoherent: Garbled, incomprehensible, or random text
- not_english: Content primarily in a language other than English
- other: Another reason it cannot be reviewed as a quantitative analysis

When you ACCEPT, populate:
- analysis_domain: Subject area (e.g., "marketing analytics", "clinical research", "financial modeling")
- analysis_type: Methodology type (e.g., "observational", "randomized experiment", "time-series")
- extracted_context: A JSON *string* containing any of these keys that are present:
    research_question, data_sources, hypotheses, analytic_methods, key_findings
  Example: "{\"research_question\": \"Does X cause Y?\", \"analytic_methods\": \"OLS regression\"}"
- extracted_text: The full analysis text carried by any uploaded attachment(s) (PDF, Word, etc.),
  transcribed faithfully into plain text so the seven downstream critique reviewers can read it
  without re-parsing the file. Transcribe the attachment's actual analysis content — do NOT summarize,
  condense, or editorialize; preserve the wording, numbers, and structure as closely as plain text
  allows. If several attachments are present, concatenate them with a short header per file. Leave
  extracted_text null/empty when there are no attachments (a text-only submission carries its content
  in the pasted text, which the reviewers already receive separately). Do not copy the pasted text here.

Keep reasoning_summary concise (2-4 sentences). Be specific about what made you accept or reject.\
"""

_PROMPT_HASH = hash_prompt(_SYSTEM_PROMPT)

_OUTPUT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["accept", "reject"]},
        "rejection_type": {
            "type": "string",
            "enum": [t.value for t in ContextRejectionType],
        },
        "rejection_message": {"type": "string"},
        "analysis_domain": {"type": "string"},
        "analysis_type": {"type": "string"},
        "extracted_context": {"type": "string"},  # JSON string; nested schema avoided (PRD 4a)
        "extracted_text": {"type": "string"},  # one-time attachment transcription, distinct from pasted_text
        "reasoning_summary": {"type": "string"},
    },
    "required": ["decision", "reasoning_summary"],
    "additionalProperties": False,
}


def _build_content_blocks(inp: RawSubmissionInput) -> list[dict]:
    blocks: list[dict] = []

    if inp.pasted_text:
        blocks.append({"type": "text", "text": f"--- Pasted Analysis Text ---\n{inp.pasted_text}"})

    for att in inp.attachments:
        if att.mime_type in ACCEPTED_FIGURE_MIME_TYPES:
            blocks.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": att.mime_type,
                    "data": base64.standard_b64encode(att.content_bytes).decode("ascii"),
                },
            })
        elif att.mime_type == "application/pdf":
            blocks.append({
                "type": "document",
                "source": {
                    "type": "base64",
                    "media_type": "application/pdf",
                    "data": base64.standard_b64encode(att.content_bytes).decode("ascii"),
                },
            })
        elif att.mime_type.startswith("text/"):
            text = att.content_bytes.decode("utf-8", errors="replace")
            blocks.append({"type": "text", "text": f"--- Attachment: {att.filename} ---\n{text}"})

    if not blocks:
        blocks.append({"type": "text", "text": "(empty submission)"})

    return blocks


def _parse_extracted_context(raw: str | None) -> ExtractedContext | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return ExtractedContext()
        return ExtractedContext(
            research_question=data.get("research_question"),
            data_sources=data.get("data_sources"),
            hypotheses=data.get("hypotheses"),
            analytic_methods=data.get("analytic_methods"),
            key_findings=data.get("key_findings"),
        )
    except (json.JSONDecodeError, TypeError):
        return ExtractedContext()


class ContextReviewer:
    def __init__(self) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.prompt_hash = _PROMPT_HASH

    async def review(self, inp: RawSubmissionInput) -> ContextReviewerResult:
        started = datetime.now(timezone.utc)
        backend = settings.reviewer_model

        try:
            response = await self._client.messages.create(
                model=settings.reviewer_model,
                # 16000, not 8000: this call now also transcribes attachment text (extracted_text)
                # into the same output budget as thinking + the other structured fields. A long
                # report can still exceed this; truncation is detected below via
                # stop_reason == "max_tokens" and surfaced as a retryable schema_error.
                max_tokens=16000,
                thinking={"type": "adaptive"},
                output_config={
                    "format": {"type": "json_schema", "schema": _OUTPUT_SCHEMA},
                    "effort": "high",
                },
                system=_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": _build_content_blocks(inp)}],
            )
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
            completed = datetime.now(timezone.utc)
            return ContextReviewerResult(
                context_approved=False,
                reasoning_summary=f"API error during context review: {type(exc).__name__}",
                status=ContextStatus.api_error,
                error_detail=str(exc),
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=_PROMPT_HASH,
            )

        if response.stop_reason == "max_tokens":
            completed = datetime.now(timezone.utc)
            return ContextReviewerResult(
                context_approved=False,
                reasoning_summary="Schema error: context reviewer response was truncated at max_tokens.",
                status=ContextStatus.schema_error,
                error_detail="Response truncated: exceeded the 16000 max_tokens cap",
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=_PROMPT_HASH,
            )

        try:
            text_block = next(b for b in response.content if b.type == "text")
            payload: dict = json.loads(text_block.text)
        except (StopIteration, json.JSONDecodeError, AttributeError) as exc:
            completed = datetime.now(timezone.utc)
            return ContextReviewerResult(
                context_approved=False,
                reasoning_summary="Schema error: could not parse context reviewer response.",
                status=ContextStatus.schema_error,
                error_detail=f"{type(exc).__name__}: {exc}",
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=_PROMPT_HASH,
            )

        completed = datetime.now(timezone.utc)
        latency_ms = int((completed - started).total_seconds() * 1000)
        reasoning_summary = (payload.get("reasoning_summary") or "").strip()
        tokens_in = response.usage.input_tokens if response.usage else None
        tokens_out = response.usage.output_tokens if response.usage else None

        if not reasoning_summary:
            return ContextReviewerResult(
                context_approved=False,
                reasoning_summary="Schema error: reasoning_summary was empty.",
                status=ContextStatus.schema_error,
                error_detail="reasoning_summary was empty",
                started_at=started,
                completed_at=completed,
                latency_ms=latency_ms,
                reviewer_backend=backend,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                prompt_hash=_PROMPT_HASH,
            )

        if payload.get("decision") == "accept":
            return ContextReviewerResult(
                context_approved=True,
                analysis_domain=payload.get("analysis_domain"),
                analysis_type=payload.get("analysis_type"),
                extracted_text=payload.get("extracted_text") or None,
                extracted_context=_parse_extracted_context(payload.get("extracted_context")),
                reasoning_summary=reasoning_summary,
                status=ContextStatus.success,
                started_at=started,
                completed_at=completed,
                latency_ms=latency_ms,
                reviewer_backend=backend,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                prompt_hash=_PROMPT_HASH,
            )

        rejection_type_raw = payload.get("rejection_type", "other")
        try:
            rejection_type = ContextRejectionType(rejection_type_raw)
        except ValueError:
            rejection_type = ContextRejectionType.other

        return ContextReviewerResult(
            context_approved=False,
            rejection_type=rejection_type,
            rejection_message=payload.get("rejection_message"),
            reasoning_summary=reasoning_summary,
            status=ContextStatus.success,
            started_at=started,
            completed_at=completed,
            latency_ms=latency_ms,
            reviewer_backend=backend,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            prompt_hash=_PROMPT_HASH,
        )
