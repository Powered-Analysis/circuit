"""
Reviewer semantic-validation safety net (PRD 4 Structured Output Contract,
PRD 5 "Structured Output Contract") — falsifying tests written from spec,
independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd4_async_agent_dispatch_layer.md,
"Structured Output Contract":
  "The dispatcher validates every result against a Pydantic model
  (`ReviewerResult`) as a semantic layer: structured outputs guarantees
  *structure*, Pydantic enforces *values* (e.g., enum membership, severity
  within the PRD 3 taxonomy)."
  "On API error (5xx/timeout), `stop_reason: refusal`, or Pydantic
  validation failure, the dispatcher performs a single immediate retry."

Governing spec: refs/circuit-prds/v1/prd5_prose_reviewers.md, "Structured
Output Contract": "On API error (5xx/timeout), `stop_reason: refusal`, or
Pydantic validation failure (enum membership, severity range), the
dispatcher performs a single immediate retry (PRD 4). On second failure,
log as `api_error`." / "Semantic validation error rate >1% per reviewer
(wrong enum value, out-of-range severity) signals a prompt quality issue" —
a metric that only means anything if violations actually surface as
`schema_error` instead of being silently repaired.

Governing spec: refs/circuit-prds/v1/technical_architecture_spec.md, status
enum note: "The residual failure modes are an API error/timeout, a
`stop_reason: refusal`, or a Pydantic semantic-validation failure; each
triggers a single immediate retry, and on a second failure the result is
logged with status = api_error (or schema_error for a validation failure)
and error_detail describing the condition."

Closing issue #39 acceptance criteria (per Nicky's 2026-08-27 grooming
comment, which narrowed the issue body's original four-bullet list to the
first three): "semantic violations produce `schema_error` + the standard
single retry; refusals detected via stop_reason and labeled distinctly" —
covering items 1 and 2 of the issue's gap list:
  1. "Severity enum violations are silently coerced, not retried" /
     "`:156-164` defaults missing `evidence`/`remediation_outlook` etc. to
     `\"\"` instead of failing validation."
  2. "`stop_reason: refusal` is never checked ... A refusal usually has no
     text block -> StopIteration -> mislabeled schema_error (retried by
     accident); a refusal *with* a text block isn't detected at all," and
     Nicky's follow-up scope note: "Whoever picks this up should cover both
     `_critique_base.py` and `context_reviewer.py`."

Public interfaces under test: `BaseCritiqueReviewer.review()`
(`app/reviewers/_critique_base.py`) and `ContextReviewer.review()`
(`app/reviewers/context_reviewer.py`), both returning a `status` +
`error_detail` pair from `app/models/output.py`'s `ReviewerStatus` /
`ContextStatus` enums.

Mocked at the `messages.create` boundary (the convention established in PR
#8), never deeper.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.models.input import RawSubmissionInput
from app.models.output import (
    ContextStatus,
    CritiqueReviewerInput,
    ExtractedContext,
    ReviewerCategory,
    ReviewerStatus,
)
from app.reviewers import _critique_base as base_mod
from app.reviewers import context_reviewer as ctx_mod
from app.reviewers._critique_base import BaseCritiqueReviewer


class _FakeReviewer(BaseCritiqueReviewer):
    category = ReviewerCategory.measurement
    system_prompt = "you are a fake reviewer"


def _critique_response(payload: dict | None, stop_reason: str = "end_turn") -> SimpleNamespace:
    content = [] if payload is None else [SimpleNamespace(type="text", text=json.dumps(payload))]
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=10, output_tokens=20),
    )


def _critique_reviewer(response) -> BaseCritiqueReviewer:
    client = SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))
    with patch.object(base_mod, "build_anthropic_client", lambda: client):
        return _FakeReviewer()


def _critique_input() -> CritiqueReviewerInput:
    return CritiqueReviewerInput(
        request_id=uuid4(),
        pasted_text="Revenue rose 8% after the price change.",
        analysis_domain="marketing attribution",
        analysis_type="descriptive summary",
        extracted_context=ExtractedContext(research_question="Did the price change drive revenue?"),
    )


def _finding_payload(**overrides) -> dict:
    finding = {
        "title": "Placeholder finding title",
        "severity": "standard",
        "remediation_outlook": "minor tweak",
        "not_fixable": False,
        "evidence": "the analysis states X",
        "explanation": "This matters because Y.",
        "next_step": "Do Z.",
    }
    finding.update(overrides)
    return finding


def _context_response(payload: dict | None, stop_reason: str = "end_turn") -> SimpleNamespace:
    content = [] if payload is None else [SimpleNamespace(type="text", text=json.dumps(payload))]
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=10, output_tokens=20),
    )


def _context_reviewer(response) -> ctx_mod.ContextReviewer:
    client = SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))
    with patch.object(ctx_mod, "build_anthropic_client", lambda: client):
        return ctx_mod.ContextReviewer()


# ── Item 1: semantic (Pydantic) validation of findings ──────────────────────

@pytest.mark.asyncio
async def test_off_enum_severity_is_schema_error_not_silently_coerced():
    """PRD 5: 'Pydantic validation failure (enum membership, severity
    range)' is a retry trigger. An off-enum `severity` must fail validation
    -- it must not be silently coerced to a valid value and shipped as a
    fabricated 'success' finding."""
    payload = {
        "findings": [_finding_payload(severity="catastrophic")],
        "reasoning_summary": "checked the operationalization and found a mismatch",
        "could_not_assess": False,
    }
    reviewer = _critique_reviewer(_critique_response(payload))

    result = await reviewer.review(_critique_input())

    assert result.status == ReviewerStatus.schema_error, (
        f"an off-enum severity value must fail Pydantic validation and surface as "
        f"schema_error (PRD 5's retry trigger + >1%% semantic-validation-rate metric), "
        f"got status={result.status!r} with findings={result.findings!r}"
    )


@pytest.mark.asyncio
async def test_missing_required_finding_field_is_schema_error_not_defaulted():
    """PRD 4: Pydantic 'enforces values' -- a finding missing a required
    field (e.g. `evidence`) must fail validation, not be silently defaulted
    to an empty string and shipped as a real finding."""
    finding = _finding_payload()
    del finding["evidence"]
    payload = {
        "findings": [finding],
        "reasoning_summary": "checked the operationalization and found a mismatch",
        "could_not_assess": False,
    }
    reviewer = _critique_reviewer(_critique_response(payload))

    result = await reviewer.review(_critique_input())

    assert result.status == ReviewerStatus.schema_error, (
        f"a finding missing a required field must fail Pydantic validation and "
        f"surface as schema_error, not be defaulted to an empty string and shipped "
        f"as success, got status={result.status!r} with findings={result.findings!r}"
    )


# ── Item 2: stop_reason: refusal detection ───────────────────────────────────

@pytest.mark.asyncio
async def test_critique_reviewer_refusal_with_no_text_block_is_api_error():
    """Issue #39 item 2: 'A refusal usually has no text block -> StopIteration
    -> mislabeled schema_error (retried by accident).' A refusal must be
    detected via stop_reason and labeled api_error, not misclassified as a
    parse failure."""
    reviewer = _critique_reviewer(_critique_response(None, stop_reason="refusal"))

    result = await reviewer.review(_critique_input())

    assert result.status == ReviewerStatus.api_error, (
        f"a stop_reason='refusal' response with no text block must be classified "
        f"api_error via an explicit stop_reason check, not schema_error from an "
        f"accidental StopIteration, got status={result.status!r}"
    )
    assert result.error_detail and "refus" in result.error_detail.lower(), (
        f"PRD 4a's acceptance criterion is that refusals are 'labeled distinctly' "
        f"-- error_detail must name the refusal, got {result.error_detail!r}"
    )


@pytest.mark.asyncio
async def test_critique_reviewer_refusal_with_text_block_is_still_api_error():
    """Issue #39 item 2: 'a refusal *with* a text block isn't detected at
    all' -- even a refusal response carrying a well-formed JSON text block
    must still be classified as a refusal, not parsed as a normal success."""
    payload = {
        "findings": [_finding_payload()],
        "reasoning_summary": "some partial reasoning before the refusal",
        "could_not_assess": False,
    }
    reviewer = _critique_reviewer(_critique_response(payload, stop_reason="refusal"))

    result = await reviewer.review(_critique_input())

    assert result.status == ReviewerStatus.api_error, (
        f"stop_reason='refusal' must be checked before attempting to parse the "
        f"response body -- a refusal that happens to carry a text block must not "
        f"be treated as a successful structured output, got status={result.status!r}"
    )


@pytest.mark.asyncio
async def test_context_reviewer_refusal_with_no_text_block_is_api_error():
    """Nicky's 2026-08-28 scope note on issue #39: refusal detection applies
    to the Phase 1 context reviewer too, not just the seven critique
    reviewers -- 'PRD 4's retry contract names stop_reason: refusal as a
    retry trigger ... Phase 1 included.'"""
    reviewer = _context_reviewer(_context_response(None, stop_reason="refusal"))

    result = await reviewer.review(RawSubmissionInput(pasted_text="some analysis text"))

    assert result.status == ContextStatus.api_error, (
        f"the context reviewer must classify stop_reason='refusal' as api_error, "
        f"not schema_error from an accidental StopIteration, got status={result.status!r}"
    )
    assert result.error_detail and "refus" in result.error_detail.lower(), (
        f"refusals must be labeled distinctly, got {result.error_detail!r}"
    )
    assert result.context_approved is False


@pytest.mark.asyncio
async def test_context_reviewer_refusal_with_text_block_is_still_api_error():
    """Mirrors the critique-reviewer case: a refusal response that happens to
    carry a well-formed context payload must still be classified as a
    refusal, not accepted as a normal context extraction."""
    payload = {
        "context_approved": True,
        "analysis_domain": "marketing",
        "analysis_type": "descriptive",
        "reasoning_summary": "some partial reasoning before the refusal",
    }
    reviewer = _context_reviewer(_context_response(payload, stop_reason="refusal"))

    result = await reviewer.review(RawSubmissionInput(pasted_text="some analysis text"))

    assert result.status == ContextStatus.api_error, (
        f"stop_reason='refusal' must be checked before the response body is parsed "
        f"or accepted, got status={result.status!r}, context_approved={result.context_approved!r}"
    )
    assert result.context_approved is False
