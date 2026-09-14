"""
BaseCritiqueReviewer.review() mechanics (PRD 5 / PRD 6) — falsifying tests
written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd5_prose_reviewers.md, "Structured
Output Contract":
  - "An empty `findings` array paired with a substantive `reasoning_summary`
    is the explicit no-findings signal ... The `reasoning_summary` is
    persisted to `reviewer_log.reasoning_summary`; an empty value is a
    Pydantic validation failure handled by the standard single-retry path
    (PRD 4)."
  - "On API error (5xx/timeout), `stop_reason: refusal`, or Pydantic
    validation failure ... log as `api_error`" / schema-shaped failures are
    the dispatcher's retry trigger.

Governing spec: refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md
per-category outcome states — "insufficient information" (`status =
inconclusive`) is distinct from a clean pass (`no_findings`) and from a
technical failure (`schema_error` / `api_error`).

Governing spec: refs/circuit-prds/v1/prd6_computation_reviewers.md,
"Data Visualization is multimodal — the dispatcher additionally passes the
uploaded figure image bytes as image content blocks. Other three are
text-only," and "evidence may reference an uploaded figure by
`submission_attachments.position`."

This is a backfill item from the standing test-debt backlog (issue #43, item
4: "the seven critique reviewers ... success/schema_error/api_error paths
via `BaseCritiqueReviewer.review()` ... `data_visualization`'s multimodal
image block"). `app/reviewers/_critique_base.py`'s `review()` method and
`build_user_content()` had zero prior test coverage — existing coverage
(`test_reviewer_shared_preamble.py`) only exercises the assembled system
prompt text, never the API-call/parsing mechanics all seven reviewers share.

Mocked at the `messages.create` boundary (the convention established in PR
#8), never deeper.
"""
from __future__ import annotations

import base64
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import anthropic
import httpx
import pytest

from app.models.output import (
    CritiqueFigure,
    CritiqueReviewerInput,
    ExtractedContext,
    ReviewerCategory,
    ReviewerStatus,
)
from app.config import settings
from app.reviewers import _critique_base as base_mod
from app.reviewers._critique_base import BaseCritiqueReviewer, build_user_content


class _FakeTextReviewer(BaseCritiqueReviewer):
    category = ReviewerCategory.measurement
    system_prompt = "you are a fake text-only reviewer"


class _FakeMultimodalReviewer(BaseCritiqueReviewer):
    category = ReviewerCategory.data_visualization
    system_prompt = "you are a fake multimodal reviewer"
    multimodal = True


def _fake_client(response) -> SimpleNamespace:
    return SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))


def _text_response(payload: dict, tokens_in: int = 10, tokens_out: int = 20) -> SimpleNamespace:
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))],
        usage=SimpleNamespace(input_tokens=tokens_in, output_tokens=tokens_out),
    )


def _reviewer(cls, client) -> BaseCritiqueReviewer:
    with patch.object(base_mod, "build_anthropic_client", lambda: client):
        return cls()


def _input(**figures_kwargs) -> CritiqueReviewerInput:
    return CritiqueReviewerInput(
        request_id=uuid4(),
        pasted_text="Revenue rose 8% after the price change.",
        analysis_domain="marketing attribution",
        analysis_type="descriptive summary",
        extracted_context=ExtractedContext(research_question="Did the price change drive revenue?"),
        **figures_kwargs,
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


# ── Status derivation from findings / could_not_assess ──────────────────────

@pytest.mark.asyncio
async def test_findings_present_yields_success_status():
    payload = {
        "findings": [_finding_payload()],
        "reasoning_summary": "checked the operationalization and found a mismatch",
        "could_not_assess": False,
    }
    reviewer = _reviewer(_FakeTextReviewer, _fake_client(_text_response(payload)))

    result = await reviewer.review(_input())

    assert result.status == ReviewerStatus.success
    assert len(result.findings) == 1
    assert result.findings[0].error_category == ReviewerCategory.measurement


@pytest.mark.asyncio
async def test_empty_findings_and_could_not_assess_false_yields_no_findings():
    """PRD 5: 'An empty findings array paired with a substantive reasoning_summary
    is the explicit no-findings signal' — distinct from inconclusive."""
    payload = {
        "findings": [],
        "reasoning_summary": "checked the measurement design end to end; no issues found",
        "could_not_assess": False,
    }
    reviewer = _reviewer(_FakeTextReviewer, _fake_client(_text_response(payload)))

    result = await reviewer.review(_input())

    assert result.status == ReviewerStatus.no_findings
    assert result.findings == []


@pytest.mark.asyncio
async def test_could_not_assess_true_with_no_findings_yields_inconclusive():
    """PRD 3 per-category outcome states: 'insufficient information' is its
    own outcome, distinct from a clean pass."""
    payload = {
        "findings": [],
        "reasoning_summary": "the submission gives nothing to assess for this category",
        "could_not_assess": True,
    }
    reviewer = _reviewer(_FakeTextReviewer, _fake_client(_text_response(payload)))

    result = await reviewer.review(_input())

    assert result.status == ReviewerStatus.inconclusive


# ── reasoning_summary required, non-empty (schema_error path) ───────────────

@pytest.mark.parametrize("reasoning_summary", ["", "   ", None])
@pytest.mark.asyncio
async def test_missing_or_blank_reasoning_summary_is_schema_error(reasoning_summary):
    """PRD 5: reasoning_summary is required and non-empty; 'an empty value is
    a Pydantic validation failure handled by the standard single-retry path.'"""
    payload = {
        "findings": [],
        "reasoning_summary": reasoning_summary,
        "could_not_assess": False,
    }
    reviewer = _reviewer(_FakeTextReviewer, _fake_client(_text_response(payload)))

    result = await reviewer.review(_input())

    assert result.status == ReviewerStatus.schema_error
    assert result.findings is None


# ── Malformed model output → schema_error ───────────────────────────────────

@pytest.mark.asyncio
async def test_no_text_content_block_is_schema_error():
    """A response with no text block (e.g. thinking-only) cannot be parsed as
    the structured JSON payload the schema promises."""
    response = SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking="internal reasoning only")],
        usage=SimpleNamespace(input_tokens=5, output_tokens=0),
    )
    reviewer = _reviewer(_FakeTextReviewer, _fake_client(response))

    result = await reviewer.review(_input())

    assert result.status == ReviewerStatus.schema_error
    assert result.error_detail


@pytest.mark.asyncio
async def test_invalid_json_text_block_is_schema_error():
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="not valid json{{{")],
        usage=SimpleNamespace(input_tokens=5, output_tokens=1),
    )
    reviewer = _reviewer(_FakeTextReviewer, _fake_client(response))

    result = await reviewer.review(_input())

    assert result.status == ReviewerStatus.schema_error


# ── API failure paths → api_error ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_api_status_error_yields_api_error_status_with_detail():
    """PRD 5: 'On API error (5xx/timeout) ... log as api_error and mark
    unavailable' (after the dispatcher's retry is exhausted; this test
    exercises a single attempt's outcome)."""
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx.Response(status_code=529, request=request)
    client = SimpleNamespace(messages=SimpleNamespace(
        create=AsyncMock(side_effect=anthropic.APIStatusError("overloaded", response=response, body=None))
    ))
    reviewer = _reviewer(_FakeTextReviewer, client)

    result = await reviewer.review(_input())

    assert result.status == ReviewerStatus.api_error
    assert "overloaded" in result.error_detail
    assert result.findings is None


@pytest.mark.asyncio
async def test_api_connection_error_yields_api_error_status():
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    client = SimpleNamespace(messages=SimpleNamespace(
        create=AsyncMock(side_effect=anthropic.APIConnectionError(request=request))
    ))
    reviewer = _reviewer(_FakeTextReviewer, client)

    result = await reviewer.review(_input())

    assert result.status == ReviewerStatus.api_error


# ── prompt_hash / token accounting carried on every outcome ─────────────────

@pytest.mark.asyncio
async def test_prompt_hash_is_stamped_on_success_and_on_failure():
    """CLAUDE.md: 'every LLM call records sha256(system_prompt)[:12] ... pins
    the exact prompt behind any logged result' — must be present regardless
    of which branch review() returns through."""
    expected = hashlib.sha256(_FakeTextReviewer.system_prompt.encode("utf-8")).hexdigest()[:12]

    ok_payload = {"findings": [], "reasoning_summary": "clean", "could_not_assess": False}
    ok_reviewer = _reviewer(_FakeTextReviewer, _fake_client(_text_response(ok_payload)))
    ok_result = await ok_reviewer.review(_input())

    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err_client = SimpleNamespace(messages=SimpleNamespace(
        create=AsyncMock(side_effect=anthropic.APIConnectionError(request=request))
    ))
    err_reviewer = _reviewer(_FakeTextReviewer, err_client)
    err_result = await err_reviewer.review(_input())

    assert ok_result.prompt_hash == expected
    assert err_result.prompt_hash == expected


@pytest.mark.asyncio
async def test_token_usage_recorded_on_success():
    payload = {"findings": [], "reasoning_summary": "clean pass", "could_not_assess": False}
    reviewer = _reviewer(_FakeTextReviewer, _fake_client(_text_response(payload, tokens_in=123, tokens_out=45)))

    result = await reviewer.review(_input())

    assert result.tokens_in == 123
    assert result.tokens_out == 45


# ── The Anthropic request itself (PRD 4 Structured Output Contract, XC-4) ────

@pytest.mark.asyncio
async def test_review_sends_the_prd4_anthropic_request_contract():
    """Gap B: no test inspected the outbound Anthropic request on any surface.
    PRD 4 / tech spec XC-4 pin the reviewer call — Opus (settings.reviewer_model),
    the configured effort (settings.reviewer_effort, medium since the 2026-09-14
    smoke test showed high sitting at the 120 s timeout), adaptive thinking with
    summarized display, a json_schema output_config
    whose schema forbids extra keys (additionalProperties:false), and NO temperature
    (adaptive thinking governs its own sampling). A silent model downgrade, a dropped
    display:summarized (which would null every thinking_summary and empty
    get_reviewer_thinking), or a stray temperature all pass every other test — this one
    fails."""
    payload = {"findings": [], "reasoning_summary": "clean", "could_not_assess": False}
    client = _fake_client(_text_response(payload))
    reviewer = _reviewer(_FakeTextReviewer, client)

    await reviewer.review(_input())

    kwargs = client.messages.create.call_args.kwargs
    assert kwargs["model"] == settings.reviewer_model
    assert kwargs["thinking"] == {"type": "adaptive", "display": "summarized"}
    fmt = kwargs["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["schema"] is base_mod.OUTPUT_SCHEMA
    assert fmt["schema"]["additionalProperties"] is False
    assert kwargs["output_config"]["effort"] == settings.reviewer_effort == "medium"
    assert "temperature" not in kwargs
    # The reviewer's own system prompt drives the call; the submission rides the user turn.
    assert kwargs["system"] == _FakeTextReviewer.system_prompt


@pytest.mark.asyncio
async def test_review_effort_override_reaches_the_request_and_provenance_keeps_the_default():
    """The dispatcher's post-timeout retry calls review(effort=<fallback>) (PRD 4
    retry policy, issue #253). The override must reach output_config.effort for
    that one call only — and the prompt registry row (prompt_provenance) must keep
    describing the configured default, since it records the prompt, not one call."""
    payload = {"findings": [], "reasoning_summary": "clean", "could_not_assess": False}
    client = _fake_client(_text_response(payload))
    reviewer = _reviewer(_FakeTextReviewer, client)

    await reviewer.review(_input(), effort="low")
    assert client.messages.create.call_args.kwargs["output_config"]["effort"] == "low"

    await reviewer.review(_input())
    assert client.messages.create.call_args.kwargs["output_config"]["effort"] == settings.reviewer_effort

    assert reviewer.prompt_provenance().effort == settings.reviewer_effort


# ── Multimodal image block construction (PRD 6, Data Visualization only) ────

def test_multimodal_reviewer_adds_one_image_block_per_figure_labeled_by_position():
    inp = _input(figures=[
        CritiqueFigure(content_bytes=b"fake-png-bytes", mime_type="image/png", position=0, filename="fig1.png"),
        CritiqueFigure(content_bytes=b"fake-jpeg-bytes", mime_type="image/jpeg", position=1, filename="fig2.jpg"),
    ])

    content = build_user_content(inp, multimodal=True)

    assert isinstance(content, list)
    image_blocks = [b for b in content if b["type"] == "image"]
    assert len(image_blocks) == 2
    assert image_blocks[0]["source"]["media_type"] == "image/png"
    assert image_blocks[0]["source"]["data"] == base64.standard_b64encode(b"fake-png-bytes").decode("ascii")
    assert image_blocks[1]["source"]["media_type"] == "image/jpeg"

    # PRD 6: "evidence may reference an uploaded figure by submission_attachments.position"
    # — the position and filename must be recoverable from the content sent to the model.
    label_texts = " ".join(b["text"] for b in content if b["type"] == "text")
    assert "position 0" in label_texts and "fig1.png" in label_texts
    assert "position 1" in label_texts and "fig2.jpg" in label_texts


def test_non_multimodal_reviewer_stays_text_only_even_if_figures_are_present():
    """PRD 6: 'Other three [reviewers] are text-only.' Only the Data
    Visualization reviewer may be called with multimodal=True in the
    dispatcher, but this falsifies the content-builder's own behavior in case
    it's ever called for a text-only reviewer with figures attached."""
    inp = _input(figures=[
        CritiqueFigure(content_bytes=b"fake-png-bytes", mime_type="image/png", position=0, filename="fig1.png"),
    ])

    content = build_user_content(inp, multimodal=False)

    assert isinstance(content, str)


def test_multimodal_reviewer_with_no_figures_stays_text_only():
    """PRD 6: Data Visualization 'runs text-only ... when no figure was
    uploaded and a chart is only described in prose' — multimodal=True with
    zero figures must not emit an empty image-block list."""
    inp = _input()

    content = build_user_content(inp, multimodal=True)

    assert isinstance(content, str)
