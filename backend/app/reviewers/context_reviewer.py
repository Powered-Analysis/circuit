"""Context reviewer — PRD 4a gate + extraction via Anthropic structured outputs."""
from __future__ import annotations

import base64
import io
import json
from datetime import datetime, timezone

import anthropic
import docx
from striprtf.striprtf import rtf_to_text

from app.config import settings
from app.llm_client import build_anthropic_client
from app.models.input import ACCEPTED_FIGURE_MIME_TYPES, RawSubmissionInput
from app.models.output import (
    ContextRejectionType,
    ContextReviewerResult,
    ContextStatus,
    ExtractedContext,
    PromptProvenance,
    ReviewNotice,
)
from app.reviewers._critique_base import extract_thinking_summary
from app.reviewers._prompt_version import hash_prompt


class AttachmentExtractionError(Exception):
    """Raised when an accepted attachment's bytes can't be parsed into text (PRD 2 Honest gating)."""


_SYSTEM_PROMPT = """\
Circuit is a tool that reviews AI-generated data analyses and flags likely statistical mistakes for a non-technical business user. It only ever critiques an analysis someone else already produced — it never performs analysis itself. Before any critique runs, every submission passes through you: the intake gate. You do two things:

1. GATE: Decide whether the submission is something Circuit can review — a data analysis.
2. EXTRACT: Only if you accept, pull a short structured summary the downstream reviewers reuse so they don't each re-parse the submission.

--- WHAT COUNTS AS A REVIEWABLE ANALYSIS ---
A reviewable analysis is any content that states a conclusion, claim, or interpretation drawn from data — however formal or informal, and in any format (prose, bullet points, a stats table, or a chart). The downstream reviewers scrutinize that reasoning: whether the conclusion actually holds up given the data behind it. So the one thing a submission must contain to be reviewable is a data-grounded claim — something a reviewer can push back on.

Qualifies (accept):
- "Users who saw the new onboarding converted 8% better, so we should roll it out." (a claim drawn from data)
- A regression table with coefficients and p-values plus a sentence interpreting what they mean.
- "Revenue rose after the price change, which suggests the higher tier isn't hurting demand." (informal, but an inference drawn from data)
- A single bar chart comparing conversion across two variants, with no text — the chart itself is the claim.

Does NOT qualify (reject):
- "Here's my sales spreadsheet." followed by a table of numbers (raw data, no claim).
- "Can you analyze this for me?" (a request, no analysis).
- "Sales were 100, 120, 130." (bare numbers, no interpretation).

--- BORDERLINE POLICY (governs every uncertain call) ---
Err toward acceptance. A false rejection is worse than a false acceptance: the downstream reviewers are built to handle a weak or flawed analysis, but a user who is wrongly turned away may not come back. This gate leans permissive on purpose. When a call is genuinely 50/50, accept.

--- MIXED SUBMISSIONS ---
A submission can be part analysis and part something you would otherwise reject — an analysis with a raw-data table pasted beneath it, or a finished analysis that ends with "can you also check for outliers?" Set aside the parts you would reject and judge what remains: is there still a data-grounded claim for a reviewer to critique? If yes, accept and review that part. Circuit will not act on any request embedded in the submission (it only critiques; it never performs analysis), but the presence of such a request is not itself a reason to reject — reject only if, once you set the request aside, no analysis is left.

--- WHEN TO ACCEPT ---
Accept only if BOTH of these hold:
1. There is a data-grounded claim, conclusion, or interpretation to critique (per "what counts" above) — not merely raw data, bare numbers, or a request.
2. It is substantively analytical — real analytical content, not a single throwaway line. "Sales went up." alone does not qualify. "Q3 sales rose 12% after the pricing change, so the new tier is converting" does qualify, even as one sentence, because it makes a claim and ties it to data. A very short analysis is fine as long as a discernible claim or conclusion is present.

The claim may arrive in ANY of these forms (any one is sufficient):
- Prose interpretation or conclusions, formal or informal.
- Statistical or model output (test results, a regression table, an A/B summary).
- A figure alone — a chart, graph, or plotted relationship — even with no accompanying text, so the visualization reviewer can evaluate it. Be especially permissive here: reject a figure only if it is clearly a raw-data dump (e.g., a screenshot of a spreadsheet).
- A summary or results table (e.g., statistical-test output, a metrics summary). Only a bare raw-data dump is rejected.

Do NOT reject based on: analysis quality (a weak analysis is still reviewable), an unfamiliar domain, whether an attachment is present, or how long the submission is.

--- WHEN TO REJECT — pick the rejection_type that fits ---
- raw_data: Data with no interpretation — a CSV/spreadsheet dump, a screenshot of a data table, or a bare table of numbers with no claim drawn from it. (A results / summary / stat-output table is NOT raw data — accept those.)
- conversational_prompt: A request or question with no analysis attached (e.g., "Can you analyze my sales data?").
- non_analytical: Content that isn't analytical at all — a meeting agenda, a marketing email, fiction, or code. Do NOT put interpretive analysis here just because it is written as prose instead of a formal statistical test.
- incoherent: Garbled or unintelligible text that can't be meaningfully evaluated.
- not_english: The submission is primarily in a language other than English AND contains no meaningful English analysis to review. If a usable English analysis is mixed in, apply the MIXED SUBMISSIONS rule and accept it — reject as not_english only when there is essentially nothing in English to critique.
- other: A genuine reason none of the above fit.

Do not write any user-facing rejection copy: the interface renders the message the user sees from the rejection_type you choose, so on the reject path your only decision is the correct type. (Because of that, the concise rejection reason you put in reasoning_summary — see below — is the only place a human auditor learns *why* you rejected, so it matters most for `other`.)

--- WHEN YOU ACCEPT, populate ---
- analysis_domain: The subject area, as a short lowercase noun phrase — specific enough to group similar analyses together, but not a restatement of the submission. Aim for two to four words naming the field and what's being analyzed: "marketing attribution", "clinical trial efficacy", "financial forecasting". Too vague: "business", "data". Too specific: "Q3 2025 paid-search attribution for the EMEA app-install campaign" — drop the particulars and keep "marketing attribution". This field is grouped in SQL across submissions, so consistent phrasing matters more than richness.
- analysis_type: The single methodology that best characterizes the analysis, as a short lowercase noun phrase in the same style. Emit exactly ONE type (v1 records one primary type per submission). When several methods co-occur, do NOT weigh which is subjectively "most important" — apply this precedence and take the FIRST tier that applies, so the choice is repeatable:
    1. The study DESIGN that produced the data, when the conclusion rests on it — "randomized experiment" (incl. A/B test), "quasi-experiment", or "observational study". A design outranks the statistical test used to evaluate it: an A/B test evaluated with a t-test is a "randomized experiment", NOT "hypothesis testing".
    2. A method that draws a cause-and-effect claim from non-experimental data — regression discontinuity, difference-in-differences, instrumental variables, matched-cohort — "causal inference".
    3. A method whose output is a prediction or projection — a trained/fitted predictive model, or a "time-series forecast".
    4. Otherwise it is descriptive/exploratory — summary statistics, cross-tabs, a single reported metric or trend — "descriptive summary". Worked examples: A/B test read out with a t-test → "randomized experiment" (tier 1); difference-in-differences on observational sales data → "causal inference" (tier 2); an ARIMA revenue projection → "time-series forecast" (tier 3); churn broken out by segment with means and percentages → "descriptive summary" (tier 4). Pick the earliest matching tier; that removes the judgment call when methods appear together.
- extracted_context: A JSON *string* containing any of these keys that are present: research_question, data_sources, hypotheses, analytic_methods, key_findings Example: "{\"research_question\": \"Does X cause Y?\", \"analytic_methods\": \"OLS regression\"}"
- extracted_text: The full analysis text carried by any uploaded attachment(s) (PDF, Word, etc.), transcribed faithfully into plain text so the downstream reviewers can read it without re-parsing the file. Transcribe the attachment's actual analysis content — do NOT summarize, condense, or editorialize; preserve the wording, numbers, and structure as closely as plain text allows. If several attachments are present, concatenate them with a short header per file. Leave extracted_text null/empty when there are no attachments (a text-only submission carries its content in the pasted text, which the reviewers already receive separately). Do not copy the pasted text here.
- review_notices: An array of transparency-signal enum values about *how* you reviewed this submission — never user-facing copy (the interface renders the copy for you, the same way it does for rejection_type). Include "english_portion_only" if, and only if, you applied the MIXED SUBMISSIONS rule to set aside non-English content and accepted on the strength of the remaining English analysis. A submission that is purely in English carries NO notice, and neither does any other accept where nothing was set aside for being non-English — emitting the notice when it does not apply is a defect. Otherwise emit an empty array.

--- reasoning_summary (required on every path, never shown to the user) ---
- On ACCEPT: substantive and specific — what you checked, what evidence you weighed, and why you accepted. Reference concrete phrases, metrics, or values from the submission. The Phase 3 chat agent reads this, so do not impose an artificial length cap that undercuts substance.
- On REJECT: a concise 1-2 sentence statement of why you rejected. This is the audit record for the gate decision — especially important for `other`, where the rejection_type alone doesn't explain the call.\
"""

_PROMPT_HASH = hash_prompt(_SYSTEM_PROMPT)

# 16000, not 8000 (the critique reviewers' cap): this call also transcribes attachment
# text (extracted_text) into the same output budget as thinking + the other structured
# fields.
_CONTEXT_MAX_TOKENS = 16000
# Effort lives in settings.context_reviewer_effort (default high); a per-call
# override arrives via review(effort=...) on the dispatcher's post-timeout retry.
_CONTEXT_THINKING_DISPLAY = "summarized"

_OUTPUT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["accept", "reject"]},
        "rejection_type": {
            "type": "string",
            "enum": [t.value for t in ContextRejectionType],
        },
        # No rejection_message: the user-facing copy is rendered UI-side, keyed by rejection_type
        # (PRD 4a Step 2b canonical copy), so the model emits only the type — it never authors the
        # wire copy. The reject reason for auditing goes in reasoning_summary instead.
        "analysis_domain": {"type": "string"},
        "analysis_type": {"type": "string"},
        "extracted_context": {"type": "string"},  # JSON string; nested schema avoided (PRD 4a)
        "extracted_text": {"type": "string"},  # one-time attachment transcription, distinct from pasted_text
        "review_notices": {
            "type": "array",
            "items": {"type": "string", "enum": [n.value for n in ReviewNotice]},
        },  # accept-path only; optional, defaults to empty — never affects the gate decision
        "reasoning_summary": {"type": "string"},
    },
    "required": ["decision", "reasoning_summary"],
    "additionalProperties": False,
}


def _extract_docx_text(content: bytes, filename: str) -> str:
    try:
        document = docx.Document(io.BytesIO(content))
        paragraphs = [p.text for p in document.paragraphs]
        tables = [
            "\n".join("\t".join(cell.text for cell in row.cells) for row in table.rows)
            for table in document.tables
        ]
        return "\n".join(paragraphs + tables).strip()
    except Exception as exc:
        raise AttachmentExtractionError(f"Could not read '{filename}': {exc}") from exc


def _extract_rtf_text(content: bytes, filename: str) -> str:
    try:
        return rtf_to_text(content.decode("utf-8", errors="replace")).strip()
    except Exception as exc:
        raise AttachmentExtractionError(f"Could not read '{filename}': {exc}") from exc


def _content_blocks_and_errors(inp: RawSubmissionInput) -> tuple[list[dict], list[str]]:
    """Build the context reviewer's user-message blocks and collect any
    attachment-extraction failures. Never raises: an attachment whose bytes
    can't be parsed still yields a placeholder block, so an accepted format
    never collapses to the empty-submission sentinel (PRD 2 Honest gating),
    and its failure is recorded so review() can surface an honest error
    instead of gating the submission on unreadable content."""
    blocks: list[dict] = []
    errors: list[str] = []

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
        elif att.mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            try:
                text = _extract_docx_text(att.content_bytes, att.filename)
                blocks.append({"type": "text", "text": f"--- Attachment: {att.filename} ---\n{text}"})
            except AttachmentExtractionError as exc:
                errors.append(str(exc))
                blocks.append({
                    "type": "text",
                    "text": f"--- Attachment: {att.filename} ---\n[Circuit could not read this file.]",
                })
        elif att.mime_type in {"text/rtf", "application/rtf"}:
            try:
                text = _extract_rtf_text(att.content_bytes, att.filename)
                blocks.append({"type": "text", "text": f"--- Attachment: {att.filename} ---\n{text}"})
            except AttachmentExtractionError as exc:
                errors.append(str(exc))
                blocks.append({
                    "type": "text",
                    "text": f"--- Attachment: {att.filename} ---\n[Circuit could not read this file.]",
                })
        elif att.mime_type.startswith("text/"):
            text = att.content_bytes.decode("utf-8", errors="replace")
            blocks.append({"type": "text", "text": f"--- Attachment: {att.filename} ---\n{text}"})

    if not blocks:
        blocks.append({"type": "text", "text": "(empty submission)"})

    return blocks, errors


def _build_content_blocks(inp: RawSubmissionInput) -> list[dict]:
    return _content_blocks_and_errors(inp)[0]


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


def _parse_review_notices(raw) -> list[ReviewNotice]:
    if not raw:
        return []
    if not isinstance(raw, list):
        return []
    notices: list[ReviewNotice] = []
    for value in raw:
        try:
            notices.append(ReviewNotice(value))
        except ValueError:
            continue
    return notices


class ContextReviewer:
    def __init__(self) -> None:
        self._client = build_anthropic_client()
        self.prompt_hash = _PROMPT_HASH

    async def review(
        self, inp: RawSubmissionInput, *, effort: str | None = None
    ) -> ContextReviewerResult:
        started = datetime.now(timezone.utc)
        backend = settings.reviewer_model
        effort_used = effort or settings.context_reviewer_effort

        content_blocks, extraction_errors = _content_blocks_and_errors(inp)
        if extraction_errors:
            completed = datetime.now(timezone.utc)
            return ContextReviewerResult(
                context_approved=False,
                status=ContextStatus.extraction_error,
                reasoning_summary="Attachment text extraction failed; the submission could not be read.",
                error_detail="; ".join(extraction_errors),
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=_PROMPT_HASH,
            )

        try:
            response = await self._client.messages.create(
                model=settings.reviewer_model,
                # A long report can still exceed _CONTEXT_MAX_TOKENS; truncation is detected
                # below via stop_reason == "max_tokens" and surfaced as a retryable schema_error.
                max_tokens=_CONTEXT_MAX_TOKENS,
                thinking={"type": "adaptive", "display": _CONTEXT_THINKING_DISPLAY},
                output_config={
                    "format": {"type": "json_schema", "schema": _OUTPUT_SCHEMA},
                    "effort": effort_used,
                },
                system=_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": content_blocks}],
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

        if response.stop_reason == "refusal":
            completed = datetime.now(timezone.utc)
            return ContextReviewerResult(
                context_approved=False,
                reasoning_summary="Context review refused by the model.",
                status=ContextStatus.api_error,
                error_detail="Model refused to respond (stop_reason=refusal)",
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
                review_notices=_parse_review_notices(payload.get("review_notices")),
                reasoning_summary=reasoning_summary,
                thinking_summary=extract_thinking_summary(response),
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
            # rejection_message left None: user-facing copy is rendered UI-side from rejection_type.
            reasoning_summary=reasoning_summary,
            thinking_summary=extract_thinking_summary(response),
            status=ContextStatus.success,
            started_at=started,
            completed_at=completed,
            latency_ms=latency_ms,
            reviewer_backend=backend,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            prompt_hash=_PROMPT_HASH,
        )

    def prompt_provenance(self) -> PromptProvenance:
        return PromptProvenance(
            prompt_hash=_PROMPT_HASH,
            reviewer_category="context",
            system_prompt_text=_SYSTEM_PROMPT,
            # No user_template_*: the context reviewer's user message is a variable
            # multimodal block list, not one deterministic text template.
            user_template_hash=None,
            user_template_text=None,
            model=settings.reviewer_model,
            effort=settings.context_reviewer_effort,
            thinking_display=_CONTEXT_THINKING_DISPLAY,
            max_tokens=_CONTEXT_MAX_TOKENS,
            output_schema=_OUTPUT_SCHEMA,
        )
