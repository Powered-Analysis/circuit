"""
Reviewer-generated finding `title` (issue #190, "Add reviewer-generated
finding `title` to report UI") — falsifying tests written from spec,
independent of the implementation.

Governing issue #190: "Two findings in the same category are not
necessarily uniquely identified ... Short titles also allow for easier
skimming by the user. In addition to surfacing in the UI, this should
replace `${explanation}` in the prompt starter from #185." The prompt-starter
half of that acceptance criterion is frontend-only (`FindingCard.tsx`), out
of scope for `backend/tests/`.

Governing spec: refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md,
"Per-Finding Schema" (lines 42-50) predates issue #190 and does not list a
`title` field at all — a documented conformance gap between the PRD text and
the shipped schema, not re-litigated here. What this file falsifies instead
is the contract the shipped code actually establishes:
  - `Finding.title` (app/models/output.py) is a required model field, not an
    optional/defaulted one — a finding built without it must fail
    validation, the same way a finding missing any other required field does
    (mirrors test_reviewer_semantic_validation.py's `evidence` case).
  - The critique reviewers' structured-output schema (`_FINDING_SCHEMA`,
    app/reviewers/_critique_base.py) requires the LLM to emit `title`, so a
    response that omits it must surface as `schema_error`, not be silently
    accepted or defaulted.
  - The two backend rendering surfaces that carry `title` forward — the chat
    agent's context block (PRD 4b, `_build_context_block`) and the stored
    HTML report (PRD 9b, `render_report_html`) — must both include it, HTML
    -escaped in the latter case like every other user-derived string that
    renderer emits (its own docstring: "every dynamic string is escaped
    since the content originates from user-submitted analysis text").

Mocked at the `messages.create` boundary (the convention established in PR
#8) for the schema test; the HTML/chat-context tests are pure-function
exercises over `AssembledReport` / `SessionState` — no mocking needed.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pydantic
import pytest

from app.chat import agent as agent_mod
from app.dispatcher.session_store import SessionState
from app.models.output import (
    AssembledReport,
    ContextReviewerResult,
    ContextStatus,
    CritiqueReviewerInput,
    ExtractedContext,
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
    Verdict,
)
from app.report_html import render_report_html
from app.reviewers import _critique_base as base_mod
from app.reviewers._critique_base import BaseCritiqueReviewer


def _finding_kwargs(**overrides) -> dict:
    kwargs = dict(
        error_category=ReviewerCategory.measurement,
        severity=Severity.standard,
        title="Sample too small to detect the effect",
        remediation_outlook="minor tweak",
        not_fixable=False,
        evidence="the analysis states X",
        explanation="This matters because Y.",
        next_step="Do Z.",
    )
    kwargs.update(overrides)
    return kwargs


# ── Finding.title is a required model field ─────────────────────────────────

def test_finding_missing_title_raises_validation_error():
    """A finding built without `title` must fail Pydantic validation, the
    same as omitting any other required per-finding field — not silently
    default to an empty string."""
    kwargs = _finding_kwargs()
    del kwargs["title"]

    with pytest.raises(pydantic.ValidationError, match="title"):
        Finding(**kwargs)


def test_finding_with_title_constructs_normally():
    finding = Finding(**_finding_kwargs())
    assert finding.title == "Sample too small to detect the effect"


# ── Reviewer structured-output schema requires `title` from the LLM ─────────

class _FakeTitleReviewer(BaseCritiqueReviewer):
    category = ReviewerCategory.measurement
    system_prompt = "you are a fake reviewer for the title schema test"


def _fake_client(response) -> SimpleNamespace:
    return SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))


def _text_response(payload: dict) -> SimpleNamespace:
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))],
        usage=SimpleNamespace(input_tokens=10, output_tokens=20),
    )


def _reviewer_input() -> CritiqueReviewerInput:
    return CritiqueReviewerInput(
        request_id=uuid4(),
        pasted_text="Revenue rose 4% after the March price change.",
        analysis_domain="marketing attribution",
        analysis_type="descriptive summary",
        extracted_context=ExtractedContext(research_question="Did the price change drive revenue?"),
    )


@pytest.mark.asyncio
async def test_critique_reviewer_missing_title_in_llm_response_is_schema_error():
    """The reviewer's structured-output schema lists `title` as required
    (app/reviewers/_critique_base.py::_FINDING_SCHEMA). A response that omits
    it — exactly as if the model ignored the schema — must fail Pydantic
    validation and surface as `schema_error`, per PRD 4/5's semantic
    -validation contract, not be shipped as a finding with a missing/blank
    title."""
    finding = _finding_kwargs()
    del finding["error_category"]  # error_category is set by the dispatcher, not the LLM
    del finding["title"]
    finding["severity"] = finding["severity"].value
    payload = {
        "findings": [finding],
        "reasoning_summary": "checked the operationalization and found a mismatch",
        "could_not_assess": False,
    }
    with patch.object(base_mod, "build_anthropic_client", lambda: _fake_client(_text_response(payload))):
        reviewer = _FakeTitleReviewer()

    result = await reviewer.review(_reviewer_input())

    assert result.status == ReviewerStatus.schema_error, (
        f"a finding missing `title` must fail Pydantic validation and surface as "
        f"schema_error, got status={result.status!r} with findings={result.findings!r}"
    )


# ── Chat context block carries the title forward (PRD 4b) ───────────────────

def _session_state_with_finding(finding: Finding) -> SessionState:
    request_id = uuid4()
    now = datetime.now(timezone.utc)
    context_result = ContextReviewerResult(
        context_approved=True,
        analysis_domain="marketing",
        analysis_type="regression",
        reasoning_summary="stubbed for test",
        status=ContextStatus.success,
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend="stub",
    )
    reviewer_result = ReviewerResult(
        category=ReviewerCategory.measurement,
        status=ReviewerStatus.success,
        findings=[finding],
        reasoning_summary="ok",
        started_at=now,
        completed_at=now,
        latency_ms=1,
        reviewer_backend="stub",
    )
    report = AssembledReport(
        request_id=request_id,
        session_id="sess-1",
        verdict=Verdict.needs_revision,
        finding_count=1,
        highest_severity=finding.severity,
        findings=[finding],
        findings_by_category={ReviewerCategory.measurement.value: [finding]},
        unavailable_categories=[],
        permalink="/reports/sess-1",
    )
    return SessionState(
        session_id="sess-1",
        request_id=request_id,
        context_result=context_result,
        reviewer_results={ReviewerCategory.measurement: reviewer_result},
        report=report,
    )


def test_chat_context_block_includes_finding_title():
    """The context block the chat agent grounds every answer on
    (`_build_context_block`) must carry each finding's title, not just its
    evidence/explanation/next-step — otherwise the agent has no way to
    disambiguate two findings in the same category the way issue #190
    requires the UI to."""
    state = _session_state_with_finding(Finding(**_finding_kwargs(title="Sample too small to detect the effect")))

    block = agent_mod._build_context_block(state)

    assert "Title: Sample too small to detect the effect" in block


# ── Stored HTML report renders (and escapes) the title (PRD 9b) ─────────────

def test_report_html_renders_finding_title():
    finding = Finding(**_finding_kwargs(title="Sample too small to detect the effect"))
    report = AssembledReport(
        request_id=uuid4(),
        session_id="sess-1",
        verdict=Verdict.needs_revision,
        finding_count=1,
        highest_severity=finding.severity,
        findings=[finding],
        findings_by_category={ReviewerCategory.measurement.value: [finding]},
        unavailable_categories=[],
        permalink="/reports/sess-1",
    )

    html_out = render_report_html(report)

    assert "Sample too small to detect the effect" in html_out


def test_report_html_escapes_finding_title():
    """`render_report_html`'s own docstring promises every dynamic string is
    escaped 'since the content originates from user-submitted analysis
    text.' A reviewer-generated title is exactly that kind of string — a
    title containing markup must not be emitted unescaped into the stored
    HTML report."""
    finding = Finding(**_finding_kwargs(title="<script>alert(1)</script>"))
    report = AssembledReport(
        request_id=uuid4(),
        session_id="sess-1",
        verdict=Verdict.needs_revision,
        finding_count=1,
        highest_severity=finding.severity,
        findings=[finding],
        findings_by_category={ReviewerCategory.measurement.value: [finding]},
        unavailable_categories=[],
        permalink="/reports/sess-1",
    )

    html_out = render_report_html(report)

    assert "<script>alert(1)</script>" not in html_out, (
        "a finding title containing markup must be HTML-escaped, like every other "
        "user-derived field this renderer emits — found the raw, unescaped tag in "
        "the stored report HTML"
    )
    assert "&lt;script&gt;" in html_out
