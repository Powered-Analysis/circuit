"""
DOCX/RTF attachment ingestion before the context reviewer call — falsifying
tests derived from issue #76's acceptance criteria and PRD 4a/PRD 2,
independent of the implementation that shipped in PR #182.

Governing spec — issue #76 ("C35b: DOCX and RTF text ingestion before the
reviewer call (PRD 4a)") acceptance criteria:
  1. "A .docx-only submission with a real analysis passes Gate 1 and the
     context reviewer sees its full text (no '(empty submission)'
     rejection)."
  2. "An .rtf submission's extracted text contains no RTF control words."
  3. "Extraction failure on a corrupt file surfaces as an honest,
     plain-English error, not a content rejection."

Issue #76's scope (not itself an acceptance criterion, but named directly in
scope item 3) additionally requires: "Extraction happens once, in the
existing single-extraction pass (PRD 4a) — no re-extraction downstream."
PRD 4a frames the context reviewer as doing "one-time extraction — parses
attachments ... once, held in memory and passed to the 7 critique reviewers
so they don't each redo the work," and its own §13 goal is to "eliminate
duplicated extraction work." The test below pins that call-count contract
directly on the extraction helpers, since `CritiqueReviewerInput` (consumed
by the seven downstream critique reviewers) carries only the already-
transcribed `extracted_text` string and never raw docx/rtf bytes, so
redundant extraction could only happen inside this one call.

PRD 2 §Input Constraints lists .docx (text extracted server-side) and .rtf
(decoded server-side) as accepted report formats. PRD 4a frames the context
reviewer's gate decision (accept/reject) as something the LLM renders over
text it can read; bytes that never became text were never put in front of
the gate, so an extraction failure cannot be a content rejection.

Per the SDET independence rule, these tests are derived from the issue and
PRD 4a/PRD 2 only, never from PR #182's description or rationale. Mocked at
the `messages.create` boundary (the convention established in PR #8), never
deeper — assertions inspect the actual message content built for the LLM
call rather than reaching into private helpers. The one exception is the
single-extraction-pass test below, which spies on (via `wraps=`, real
behavior preserved) rather than replaces the extraction helpers, since the
call-count contract it pins cannot be observed any other way.
"""
from __future__ import annotations

import io
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import docx
import pytest

from app.models.input import RawAttachment, RawSubmissionInput
from app.models.output import ContextStatus
from app.reviewers import context_reviewer as ctx_mod

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
RTF_MIME = "text/rtf"


def _docx_bytes(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    document = docx.Document()
    for text in paragraphs:
        document.add_paragraph(text)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for row, values in zip(table.rows, table_rows):
            for cell, value in zip(row.cells, values):
                cell.text = value
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _attachment(content: bytes, mime_type: str, filename: str) -> RawAttachment:
    return RawAttachment(
        content_bytes=content,
        mime_type=mime_type,
        filename=filename,
        attachment_type="report",
        size_bytes=len(content),
    )


def _fake_client(payload: dict):
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))],
        stop_reason="end_turn",
        usage=SimpleNamespace(input_tokens=10, output_tokens=20),
    )
    return SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))


def _reviewer(payload: dict) -> tuple[ctx_mod.ContextReviewer, SimpleNamespace]:
    fake_client = _fake_client(payload)
    with patch.object(ctx_mod, "build_anthropic_client", lambda: fake_client):
        return ctx_mod.ContextReviewer(), fake_client


def _sent_texts(fake_client: SimpleNamespace) -> list[str]:
    """The text blocks actually handed to the LLM on the last `messages.create` call."""
    call = fake_client.messages.create.call_args
    content = call.kwargs["messages"][0]["content"]
    return [b["text"] for b in content if b.get("type") == "text"]


# ── Acceptance criterion 1: .docx text reaches the reviewer, no empty-submission sentinel ──

@pytest.mark.asyncio
async def test_docx_attachment_full_text_reaches_the_reviewer_not_empty_submission():
    """Issue #76 AC1: 'the context reviewer sees its full text (no
    "(empty submission)" rejection).' Before extraction, an attachment the
    surrounding code couldn't turn into a text/image/document block produced
    no block at all, so a docx-only submission fell through to the
    `(empty submission)` sentinel appended when no blocks exist. A real
    analysis — including a results table, not just prose — must now surface
    as transcribed text instead."""
    content = _docx_bytes(
        paragraphs=[
            "Q3 revenue rose 8% after the March price change, based on twelve "
            "months of transaction data, suggesting the new tier isn't hurting demand.",
        ],
        table_rows=[["Segment", "Growth"], ["Enterprise", "11%"]],
    )
    inp = RawSubmissionInput(attachments=[_attachment(content, DOCX_MIME, "analysis.docx")])
    reviewer, fake_client = _reviewer({
        "decision": "accept",
        "analysis_domain": "financial forecasting",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: docx analysis with a stated claim",
    })

    await reviewer.review(inp)

    texts = _sent_texts(fake_client)
    assert not any(t == "(empty submission)" for t in texts)
    assert any("Q3 revenue rose 8%" in t for t in texts)
    assert any("Enterprise" in t and "11%" in t for t in texts)


# ── Acceptance criterion 2: .rtf extraction strips RTF control words ──

@pytest.mark.asyncio
async def test_rtf_attachment_extracted_text_has_no_control_words():
    """Issue #76 AC2: 'An .rtf submission's extracted text contains no RTF
    control words.' A raw RTF payload is a mix of readable analysis text and
    control words/groups (\\rtf1, \\ansi, \\fonttbl, \\b/\\b0, \\par, braces)
    that must not leak into what the reviewer reads."""
    rtf = (
        r"{\rtf1\ansi\deff0 {\fonttbl{\f0 Times New Roman;}}"
        r"\f0\fs24 Revenue grew \b 12%\b0  year-over-year after the Q3 pricing "
        r"change, based on a cohort of returning customers.\par}"
    )
    content = rtf.encode("utf-8")
    inp = RawSubmissionInput(attachments=[_attachment(content, RTF_MIME, "analysis.rtf")])
    reviewer, fake_client = _reviewer({
        "decision": "accept",
        "analysis_domain": "marketing attribution",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: rtf analysis with a stated claim",
    })

    await reviewer.review(inp)

    combined = "\n".join(_sent_texts(fake_client))
    assert "Revenue grew 12% year-over-year" in combined
    assert "\\" not in combined
    for control_word in ("rtf1", "ansi", "fonttbl", "par", "\\b0"):
        assert control_word not in combined


# ── Acceptance criterion 3: corrupt attachment -> honest error, not a content rejection ──

@pytest.mark.asyncio
async def test_corrupt_docx_surfaces_extraction_error_not_content_rejection():
    """Issue #76 AC3: 'Extraction failure on a corrupt file surfaces as an
    honest, plain-English error, not a content rejection.' A content
    rejection is a decision the gate LLM renders over text it could read;
    bytes that never became text can't have been judged unreviewable, so the
    gate must never be asked to decide on them (the LLM boundary must not be
    called at all) and the result must carry no `rejection_type` — status
    alone must distinguish this from a normal completed gate review."""
    corrupt_content = b"this is not a valid docx file, just garbage bytes"
    inp = RawSubmissionInput(
        attachments=[_attachment(corrupt_content, DOCX_MIME, "corrupted.docx")],
    )
    reviewer, fake_client = _reviewer({
        "decision": "reject",
        "rejection_type": "raw_data",
        "reasoning_summary": "should never be reached",
    })

    result = await reviewer.review(inp)

    fake_client.messages.create.assert_not_called()
    assert result.status == ContextStatus.extraction_error
    assert result.status != ContextStatus.success
    assert result.context_approved is False
    assert result.rejection_type is None
    assert result.error_detail
    assert result.reasoning_summary.strip() != ""


# ── Scope item 3: extraction happens once, no re-extraction downstream ──

@pytest.mark.asyncio
async def test_docx_and_rtf_extraction_helpers_run_exactly_once_per_attachment():
    """Issue #76 scope item 3 / PRD 4a: 'Extraction happens once, in the
    existing single-extraction pass — no re-extraction downstream.' A
    submission with two .docx and two .rtf attachments must run each
    extraction helper exactly once per matching attachment: zero would mean
    an attachment silently dropped, and more than once would mean the same
    bytes were redundantly re-parsed within the pass PRD 4a promises is
    one-time."""
    docx_one = _docx_bytes(["First docx: Q1 signups rose 5% after the onboarding redesign."])
    docx_two = _docx_bytes(["Second docx: Q2 churn fell 3% following the pricing change."])
    rtf_one = rb"{\rtf1\ansi Third file: retention improved 4% after the new lifecycle emails.}"
    rtf_two = rb"{\rtf1\ansi Fourth file: NPS rose six points after the support revamp.}"

    inp = RawSubmissionInput(attachments=[
        _attachment(docx_one, DOCX_MIME, "first.docx"),
        _attachment(rtf_one, RTF_MIME, "third.rtf"),
        _attachment(docx_two, DOCX_MIME, "second.docx"),
        _attachment(rtf_two, RTF_MIME, "fourth.rtf"),
    ])
    reviewer, fake_client = _reviewer({
        "decision": "accept",
        "analysis_domain": "product analytics",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: four attachments with stated claims",
    })

    with (
        patch.object(ctx_mod, "_extract_docx_text", wraps=ctx_mod._extract_docx_text) as docx_spy,
        patch.object(ctx_mod, "_extract_rtf_text", wraps=ctx_mod._extract_rtf_text) as rtf_spy,
    ):
        await reviewer.review(inp)

    assert docx_spy.call_count == 2, "each .docx attachment must be extracted exactly once"
    assert rtf_spy.call_count == 2, "each .rtf attachment must be extracted exactly once"

    combined = "\n".join(_sent_texts(fake_client))
    # Each attachment's text reaches the reviewer exactly once — not zero (dropped)
    # and not duplicated (re-extracted and appended a second time).
    assert combined.count("Q1 signups rose 5%") == 1
    assert combined.count("Q2 churn fell 3%") == 1
    assert combined.count("retention improved 4%") == 1
    assert combined.count("NPS rose six points") == 1
