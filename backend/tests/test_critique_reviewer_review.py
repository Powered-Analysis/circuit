"""Tier 2 — BaseCritiqueReviewer.review(): mocked at the `messages.create` boundary.

No network calls. Covers the success/no-findings/schema-error/api-error branches that
every one of the 7 critique reviewers shares, plus the multimodal wiring specific to
Data Visualization — tested once here instead of duplicated per reviewer file.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.models.output import ReviewerCategory, ReviewerStatus, Severity
from app.reviewers.data_visualization import DataVisualizationReviewer
from app.reviewers.measurement import MeasurementReviewer

from conftest import make_anthropic_response, make_api_connection_error, make_finding_payload


@pytest.fixture
def reviewer():
    return MeasurementReviewer()


async def test_success_with_findings(reviewer, critique_input):
    payload = {
        "findings": [make_finding_payload(severity="critical")],
        "reasoning_summary": "Found a construct-measure mismatch in the headline metric.",
    }
    reviewer._client.messages.create = AsyncMock(return_value=make_anthropic_response(payload))

    result = await reviewer.review(critique_input)

    assert result.status == ReviewerStatus.success
    assert len(result.findings) == 1
    assert result.findings[0].severity == Severity.critical
    assert result.findings[0].error_category == ReviewerCategory.measurement
    assert result.prompt_hash == reviewer.prompt_hash
    assert result.tokens_in == 100
    assert result.tokens_out == 50


async def test_empty_findings_array_is_no_findings_status(reviewer, critique_input):
    payload = {
        "findings": [],
        "reasoning_summary": "Checked construct validity; the metric matches the claim.",
    }
    reviewer._client.messages.create = AsyncMock(return_value=make_anthropic_response(payload))

    result = await reviewer.review(critique_input)

    assert result.status == ReviewerStatus.no_findings
    assert result.findings == []
    assert result.prompt_hash == reviewer.prompt_hash


async def test_empty_reasoning_summary_is_schema_error(reviewer, critique_input):
    payload = {"findings": [], "reasoning_summary": "   "}
    reviewer._client.messages.create = AsyncMock(return_value=make_anthropic_response(payload))

    result = await reviewer.review(critique_input)

    assert result.status == ReviewerStatus.schema_error
    assert result.prompt_hash == reviewer.prompt_hash


async def test_malformed_json_response_is_schema_error(reviewer, critique_input):
    bad_response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="not valid json{{{")],
        usage=SimpleNamespace(input_tokens=1, output_tokens=1),
    )
    reviewer._client.messages.create = AsyncMock(return_value=bad_response)

    result = await reviewer.review(critique_input)

    assert result.status == ReviewerStatus.schema_error
    assert result.prompt_hash == reviewer.prompt_hash


async def test_missing_text_block_is_schema_error(reviewer, critique_input):
    bad_response = SimpleNamespace(content=[], usage=None)
    reviewer._client.messages.create = AsyncMock(return_value=bad_response)

    result = await reviewer.review(critique_input)

    assert result.status == ReviewerStatus.schema_error


async def test_api_connection_error_is_api_error(reviewer, critique_input):
    reviewer._client.messages.create = AsyncMock(side_effect=make_api_connection_error())

    result = await reviewer.review(critique_input)

    assert result.status == ReviewerStatus.api_error
    assert result.error_detail
    assert result.prompt_hash == reviewer.prompt_hash


async def test_data_visualization_sends_image_block_when_figure_present(critique_input):
    reviewer = DataVisualizationReviewer()
    critique_input.figure_bytes = b"fake png bytes"
    critique_input.figure_mime_type = "image/png"
    payload = {"findings": [], "reasoning_summary": "Evaluated the uploaded chart; axes look fine."}
    mock_create = AsyncMock(return_value=make_anthropic_response(payload))
    reviewer._client.messages.create = mock_create

    await reviewer.review(critique_input)

    sent_content = mock_create.call_args.kwargs["messages"][0]["content"]
    assert isinstance(sent_content, list)
    assert sent_content[1]["type"] == "image"


async def test_text_only_reviewer_never_sends_an_image_block_even_if_a_figure_is_present(
    reviewer, critique_input
):
    # Regression guard: figure_bytes is shared on CritiqueReviewerInput across all 7
    # reviewers. Only Data Visualization should ever attach it as an image block.
    critique_input.figure_bytes = b"fake png bytes"
    critique_input.figure_mime_type = "image/png"
    payload = {"findings": [], "reasoning_summary": "No measurement issues found."}
    mock_create = AsyncMock(return_value=make_anthropic_response(payload))
    reviewer._client.messages.create = mock_create

    await reviewer.review(critique_input)

    sent_content = mock_create.call_args.kwargs["messages"][0]["content"]
    assert isinstance(sent_content, str)
