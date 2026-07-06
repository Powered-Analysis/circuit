"""Shared test fixtures and fake-Anthropic helpers for the unit test suite.

Nothing here touches the network or a real database — every Anthropic call in the
suite is mocked at the `messages.create` boundary using the helpers below.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import anthropic
import httpx
import pytest

from app.models.output import (
    CritiqueReviewerInput,
    ExtractedContext,
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
)

# ── Fake Anthropic response / error builders ───────────────────────────────────


def make_anthropic_response(payload: dict, tokens_in: int = 100, tokens_out: int = 50):
    """Shapes a fake `messages.create()` return value: `.content[i].type/.text`, `.usage`
    — matching exactly what BaseCritiqueReviewer.review() / ContextReviewer.review() read."""
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))],
        usage=SimpleNamespace(input_tokens=tokens_in, output_tokens=tokens_out),
    )


def make_api_connection_error() -> anthropic.APIConnectionError:
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return anthropic.APIConnectionError(request=request)


def make_api_status_error(status_code: int = 500) -> anthropic.APIStatusError:
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx.Response(status_code, request=request)
    return anthropic.APIStatusError("simulated API error", response=response, body=None)


# ── Model factories ──────────────────────────────────────────────────────────


def make_finding_payload(
    severity: str = "standard",
    remediation_outlook: str = "Revise the metric definition.",
    not_fixable: bool = False,
    evidence: str = "quoted passage",
    explanation: str = "why it matters",
    next_step: str = "ask your analytics tool to re-cut this",
) -> dict:
    """Raw dict shape matching what a reviewer's LLM response JSON contains per finding."""
    return {
        "severity": severity,
        "remediation_outlook": remediation_outlook,
        "not_fixable": not_fixable,
        "evidence": evidence,
        "explanation": explanation,
        "next_step": next_step,
    }


def make_finding(
    category: ReviewerCategory = ReviewerCategory.measurement,
    severity: Severity = Severity.standard,
    not_fixable: bool = False,
    **overrides,
) -> Finding:
    defaults = dict(
        remediation_outlook="Revise the metric definition.",
        evidence="quoted passage",
        explanation="why it matters",
        next_step="ask your analytics tool to re-cut this",
    )
    defaults.update(overrides)
    return Finding(error_category=category, severity=severity, not_fixable=not_fixable, **defaults)


def make_reviewer_result(
    category: ReviewerCategory,
    status: ReviewerStatus = ReviewerStatus.no_findings,
    findings: list[Finding] | None = None,
    reasoning_summary: str = "Checked the relevant failure modes; none applied.",
) -> ReviewerResult:
    now = datetime.now(timezone.utc)
    return ReviewerResult(
        category=category,
        status=status,
        findings=findings,
        reasoning_summary=reasoning_summary,
        started_at=now,
        completed_at=now,
        latency_ms=100,
        reviewer_backend="claude-opus-4-8",
    )


# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def extracted_context() -> ExtractedContext:
    return ExtractedContext(
        research_question="Does the new pricing page drive more signups?",
        data_sources="internal CRM export, 90-day window",
        hypotheses="New pricing page increases signup rate",
        analytic_methods="before/after comparison",
        key_findings="Signup rate rose 12% after the page launched",
    )


@pytest.fixture
def critique_input(extracted_context) -> CritiqueReviewerInput:
    return CritiqueReviewerInput(
        request_id=uuid4(),
        pasted_text="We compared signup rates before and after launching the new pricing page...",
        extracted_text=None,
        figure_bytes=None,
        figure_mime_type=None,
        analysis_domain="marketing analytics",
        analysis_type="observational",
        extracted_context=extracted_context,
    )
