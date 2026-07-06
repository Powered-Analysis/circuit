"""Tier 2 — ContextReviewer.review(): mocked at the `messages.create` boundary."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.models.input import RawSubmissionInput
from app.models.output import ContextRejectionType, ContextStatus
from app.reviewers.context_reviewer import _PROMPT_HASH, ContextReviewer

from conftest import make_anthropic_response, make_api_connection_error


@pytest.fixture
def reviewer():
    return ContextReviewer()


@pytest.fixture
def raw_input():
    return RawSubmissionInput(pasted_text="We ran a regression and found a 12% lift...")


async def test_accept_populates_extraction_and_prompt_hash(reviewer, raw_input):
    # extracted_text must come from the LLM's own output field, not be a copy of
    # pasted_text — regression guard for the bug where it was faked as inp.pasted_text.
    payload = {
        "decision": "accept",
        "analysis_domain": "marketing analytics",
        "analysis_type": "observational",
        "extracted_context": json.dumps({"research_question": "Does X drive Y?"}),
        "extracted_text": "TRANSCRIBED ATTACHMENT: full report body, distinct from the pasted text.",
        "reasoning_summary": "Contains a quantitative analysis with a clear conclusion.",
    }
    reviewer._client.messages.create = AsyncMock(return_value=make_anthropic_response(payload))

    result = await reviewer.review(raw_input)

    assert result.context_approved is True
    assert result.status == ContextStatus.success
    assert result.analysis_domain == "marketing analytics"
    assert result.extracted_context.research_question == "Does X drive Y?"
    assert result.extracted_text == "TRANSCRIBED ATTACHMENT: full report body, distinct from the pasted text."
    assert result.extracted_text != raw_input.pasted_text
    assert result.prompt_hash == _PROMPT_HASH


async def test_accept_with_no_attachment_leaves_extracted_text_empty(reviewer, raw_input):
    # When there's nothing to transcribe, extracted_text must be None — not silently
    # fall back to pasted_text (the old bug).
    payload = {
        "decision": "accept",
        "analysis_domain": "marketing analytics",
        "analysis_type": "observational",
        "extracted_context": json.dumps({}),
        "reasoning_summary": "Text-only submission with a clear conclusion.",
    }
    reviewer._client.messages.create = AsyncMock(return_value=make_anthropic_response(payload))

    result = await reviewer.review(raw_input)

    assert result.extracted_text is None


async def test_reject_maps_rejection_type(reviewer, raw_input):
    payload = {
        "decision": "reject",
        "rejection_type": "raw_data",
        "rejection_message": "This looks like a raw data dump, not an analysis.",
        "reasoning_summary": "No narrative or conclusion present, only tabular figures.",
    }
    reviewer._client.messages.create = AsyncMock(return_value=make_anthropic_response(payload))

    result = await reviewer.review(raw_input)

    assert result.context_approved is False
    assert result.rejection_type == ContextRejectionType.raw_data
    assert result.prompt_hash == _PROMPT_HASH


async def test_invalid_rejection_type_falls_back_to_other(reviewer, raw_input):
    payload = {
        "decision": "reject",
        "rejection_type": "not-a-real-enum-value",
        "reasoning_summary": "Rejected for an unrecognized reason.",
    }
    reviewer._client.messages.create = AsyncMock(return_value=make_anthropic_response(payload))

    result = await reviewer.review(raw_input)

    assert result.rejection_type == ContextRejectionType.other


async def test_api_connection_error_sets_status_and_prompt_hash(reviewer, raw_input):
    reviewer._client.messages.create = AsyncMock(side_effect=make_api_connection_error())

    result = await reviewer.review(raw_input)

    assert result.status == ContextStatus.api_error
    assert result.context_approved is False
    assert result.prompt_hash == _PROMPT_HASH


async def test_malformed_json_response_is_schema_error(reviewer, raw_input):
    bad_response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="{not valid json")],
        usage=SimpleNamespace(input_tokens=1, output_tokens=1),
    )
    reviewer._client.messages.create = AsyncMock(return_value=bad_response)

    result = await reviewer.review(raw_input)

    assert result.status == ContextStatus.schema_error
    assert result.prompt_hash == _PROMPT_HASH
