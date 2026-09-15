"""
Context reviewer (PRD 4a) — falsifying tests written from spec, independent of
the implementation.

Governing spec: refs/circuit-prds/v1/prd4a_context_reviewer.md.

  - "Structured Output Contract" (P0): "Accept-only fields (`analysis_domain`,
    `analysis_type`, `extracted_context`) are null on reject; `rejection_type`
    is null on accept, and the reviewer never emits `rejection_message`
    (user-facing copy is rendered UI-side from `rejection_type`...)."
  - "Structured Output Schema" (P0), `extracted_text`: "the one-time
    transcription of attachment content... Not persisted... Do not copy the
    pasted text here" — this is the standing test-debt backlog's (#43, item 3)
    "extracted_text provenance" regression target: the field must come from
    the LLM's own output, never derived from `RawSubmissionInput.pasted_text`
    by the surrounding code.
  - "Structured Output Schema" (P0), `reasoning_summary`: "required, non-empty
    schema field."
  - "Rejection Criteria" (P0) enumerates the six `rejection_type` values
    (`raw_data`, `conversational_prompt`, `non_analytical`, `incoherent`,
    `not_english`, `other`) and Step 2b names the canonical copy keyed by each.

This is a backfill item from the standing test-debt backlog (issue #43, item
3: "PRD 4a — context reviewer. Gate 2 accept/reject paths, `not_english`
rejection, structured-context extraction, `extracted_text` provenance...").
`app/reviewers/context_reviewer.py` had zero prior test coverage.

Per the SDET independence rule, these tests are derived from PRD 4a only,
never from any PR's description or rationale. Mocked at the `messages.create`
boundary (the convention established in PR #8), never deeper.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.config import settings
from app.models.input import RawSubmissionInput
from app.models.output import ContextRejectionType, ContextStatus
from app.reviewers import context_reviewer as ctx_mod


def _fake_client(payload: dict, stop_reason: str = "end_turn"):
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))],
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=10, output_tokens=20),
    )
    return SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))


def _reviewer(payload: dict, stop_reason: str = "end_turn") -> ctx_mod.ContextReviewer:
    fake_client = _fake_client(payload, stop_reason)
    with patch.object(ctx_mod, "build_anthropic_client", lambda: fake_client):
        return ctx_mod.ContextReviewer()


def _input(pasted_text: str | None = "some analysis text") -> RawSubmissionInput:
    return RawSubmissionInput(pasted_text=pasted_text)


# ── The Anthropic request itself (PRD 4a Gate-2 surface / PRD 4 XC-4) ───────

@pytest.mark.asyncio
async def test_context_review_sends_the_prd4_anthropic_request_contract():
    """Gap B on the Gate-2 surface: the context reviewer's request must pin Opus
    (settings.reviewer_model), the configured effort (settings.context_reviewer_effort,
    medium since 2026-09-14), adaptive thinking with summarized display,
    a json_schema output_config whose schema forbids extra keys, and NO temperature.
    A silent model downgrade or a dropped display:summarized (which would null the
    context thinking_summary) would pass every other context-reviewer test."""
    reviewer = _reviewer({
        "decision": "accept",
        "analysis_domain": "marketing attribution",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: contains a data-grounded claim",
    })

    await reviewer.review(_input())

    kwargs = reviewer._client.messages.create.call_args.kwargs
    assert kwargs["model"] == settings.reviewer_model
    assert kwargs["thinking"] == {"type": "adaptive", "display": "summarized"}
    fmt = kwargs["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["schema"] is ctx_mod._OUTPUT_SCHEMA
    assert fmt["schema"]["additionalProperties"] is False
    assert kwargs["output_config"]["effort"] == settings.context_reviewer_effort == "medium"
    assert "temperature" not in kwargs
    assert kwargs["system"] == ctx_mod._SYSTEM_PROMPT


@pytest.mark.asyncio
async def test_context_review_effort_override_reaches_the_request():
    """Twin of the critique-base override test: the dispatcher's post-timeout retry
    calls review(effort=<fallback>) on the context reviewer too (PRD 4a applies
    PRD 4's retry policy to the gate). The override must reach output_config.effort
    for that call only; the configured default returns on the next plain call."""
    reviewer = _reviewer({
        "decision": "accept",
        "analysis_domain": "marketing attribution",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: contains a data-grounded claim",
    })

    await reviewer.review(_input(), effort="low")
    assert reviewer._client.messages.create.call_args.kwargs["output_config"]["effort"] == "low"

    await reviewer.review(_input())
    assert reviewer._client.messages.create.call_args.kwargs["output_config"]["effort"] == settings.context_reviewer_effort
    assert reviewer.prompt_provenance().effort == settings.context_reviewer_effort


# ── Structured Output Contract: accept/reject field nulling ─────────────────

@pytest.mark.asyncio
async def test_accept_leaves_rejection_type_and_message_null():
    """PRD 4a Structured Output Contract: '`rejection_type` is null on
    accept, and the reviewer never emits `rejection_message`.'"""
    reviewer = _reviewer({
        "decision": "accept",
        "analysis_domain": "marketing attribution",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: contains a data-grounded claim",
    })

    result = await reviewer.review(_input())

    assert result.context_approved is True
    assert result.rejection_type is None
    assert result.rejection_message is None


@pytest.mark.asyncio
async def test_reject_nulls_all_accept_only_fields():
    """PRD 4a Structured Output Contract: 'Accept-only fields
    (`analysis_domain`, `analysis_type`, `extracted_context`) are null on
    reject.' (`extracted_text` is listed under the same accept-path
    population instructions in §Technical Considerations.)"""
    reviewer = _reviewer({
        "decision": "reject",
        "rejection_type": "raw_data",
        # A well-behaved model wouldn't emit these on reject, but the code
        # must not surface them even if present in a rogue payload.
        "analysis_domain": "should not appear",
        "analysis_type": "should not appear",
        "extracted_context": '{"research_question": "should not appear"}',
        "extracted_text": "should not appear",
        "reasoning_summary": "rejected: bare numbers with no interpretation",
    })

    result = await reviewer.review(_input())

    assert result.context_approved is False
    assert result.analysis_domain is None
    assert result.analysis_type is None
    assert result.extracted_context is None
    assert result.extracted_text is None


@pytest.mark.asyncio
async def test_reject_never_emits_a_rejection_message():
    """PRD 4a: 'the reviewer emits no user-facing rejection text: the
    `rejection_message` field is retained in the schema and `context_log`
    but is always null.' Even a rogue payload smuggling the key must not
    surface it — the code has no read path for it at all."""
    reviewer = _reviewer({
        "decision": "reject",
        "rejection_type": "non_analytical",
        "rejection_message": "a user-facing string the model should never author",
        "reasoning_summary": "rejected: a marketing email with no analysis",
    })

    result = await reviewer.review(_input())

    assert result.rejection_message is None


# ── Rejection Criteria: the six canonical rejection_type values ─────────────

@pytest.mark.parametrize("rejection_type", [t.value for t in ContextRejectionType])
@pytest.mark.asyncio
async def test_each_canonical_rejection_type_round_trips(rejection_type):
    """PRD 4a §Rejection Criteria / Step 2b name exactly six rejection types
    (raw_data, conversational_prompt, non_analytical, incoherent,
    not_english, other), each keying distinct canonical copy. Every one must
    survive the reviewer's parse into `ContextRejectionType` unchanged."""
    reviewer = _reviewer({
        "decision": "reject",
        "rejection_type": rejection_type,
        "reasoning_summary": f"rejected as {rejection_type}",
    })

    result = await reviewer.review(_input())

    assert result.rejection_type == ContextRejectionType(rejection_type)


@pytest.mark.asyncio
async def test_not_english_rejection_is_reachable():
    """PRD 4a Step 2b names a `not_english` canonical message ('Circuit
    currently reviews analyses in English only...'), and §Rejection Criteria
    lists `not_english` as a P0 rejection path distinct from the other five.
    A non-English submission with no salvageable English analysis must reject
    with exactly this type."""
    reviewer = _reviewer({
        "decision": "reject",
        "rejection_type": "not_english",
        "reasoning_summary": "rejected: submission is entirely in French",
    })

    result = await reviewer.review(_input(pasted_text="Les ventes ont augmenté de 8%."))

    assert result.context_approved is False
    assert result.rejection_type == ContextRejectionType.not_english


# ── extracted_text provenance regression (backlog #43 item 3 / PR #7) ───────

@pytest.mark.asyncio
async def test_extracted_text_comes_from_the_model_output_not_pasted_text():
    """PRD 4a §Structured Output Schema, `extracted_text`: 'the one-time
    transcription of attachment content... Do not copy the pasted text
    here.' The reviewer's output field must be sourced from the LLM's own
    `extracted_text` output, never derived from
    `RawSubmissionInput.pasted_text` by the surrounding code — regression
    target for the provenance bug fixed in PR #7."""
    reviewer = _reviewer({
        "decision": "accept",
        "analysis_domain": "financial forecasting",
        "analysis_type": "time-series forecast",
        "extracted_text": "--- Attachment: report.pdf ---\ntranscribed PDF content",
        "reasoning_summary": "accepted: forecast with a stated methodology",
    })

    result = await reviewer.review(_input(pasted_text="UNIQUE PASTED TEXT MARKER"))

    assert result.extracted_text == "--- Attachment: report.pdf ---\ntranscribed PDF content"
    assert "UNIQUE PASTED TEXT MARKER" not in result.extracted_text


@pytest.mark.asyncio
async def test_extracted_text_is_null_when_model_omits_it_even_with_pasted_text():
    """PRD 4a: 'Empty when there are no attachments or nothing
    transcribable... a text-only submission carries its content in the
    pasted text, which the reviewers already receive separately.' A
    text-only, attachment-free submission must leave `extracted_text` null
    rather than falling back to `pasted_text`."""
    reviewer = _reviewer({
        "decision": "accept",
        "analysis_domain": "marketing attribution",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: a plain-text claim with no attachments",
    })

    result = await reviewer.review(_input(pasted_text="Revenue rose 8% after the price change."))

    assert result.extracted_text is None


# ── Structured Output Schema: reasoning_summary required, non-empty ─────────

@pytest.mark.asyncio
async def test_empty_reasoning_summary_is_a_schema_error_not_a_silent_accept():
    """PRD 4a §Structured Output Schema: reasoning_summary is 'a required,
    non-empty schema field.' A model response that violates this is a
    structured-output contract violation, not a valid accept/reject — it
    must surface as `ContextStatus.schema_error`, never as a successful
    review with an empty audit trail."""
    reviewer = _reviewer({
        "decision": "accept",
        "analysis_domain": "marketing attribution",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "   ",
    })

    result = await reviewer.review(_input())

    assert result.status == ContextStatus.schema_error
    assert result.context_approved is False


# ── Enum sync: ContextRejectionType matches the PRD's canonical list ────────

def test_rejection_type_enum_matches_prd_canonical_list():
    """PRD 4a Step 2b enumerates exactly six canonical rejection messages,
    one per `rejection_type` value. The enum must neither drop nor add to
    this list without a corresponding PRD/UI copy change."""
    assert {t.value for t in ContextRejectionType} == {
        "raw_data",
        "conversational_prompt",
        "non_analytical",
        "incoherent",
        "not_english",
        "other",
    }
