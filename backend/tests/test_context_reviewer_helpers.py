"""Tier 1 — reviewers/context_reviewer.py pure helpers: multimodal content-block
assembly from a raw submission, and parsing the LLM-emitted extracted_context JSON."""
from __future__ import annotations

import base64

from app.models.input import RawAttachment, RawSubmissionInput
from app.reviewers.context_reviewer import _build_content_blocks, _parse_extracted_context


class TestParseExtractedContext:
    def test_none_returns_none(self):
        assert _parse_extracted_context(None) is None

    def test_empty_string_returns_none(self):
        assert _parse_extracted_context("") is None

    def test_valid_json_object_populates_known_fields(self):
        raw = '{"research_question": "does X cause Y?", "analytic_methods": "OLS"}'

        ctx = _parse_extracted_context(raw)

        assert ctx.research_question == "does X cause Y?"
        assert ctx.analytic_methods == "OLS"
        assert ctx.data_sources is None

    def test_non_dict_json_returns_empty_context_not_none(self):
        ctx = _parse_extracted_context("[1, 2, 3]")

        assert ctx is not None
        assert ctx.research_question is None

    def test_invalid_json_returns_empty_context_not_a_crash(self):
        ctx = _parse_extracted_context("not json{{{")

        assert ctx is not None
        assert ctx.research_question is None


class TestBuildContentBlocks:
    def test_pasted_text_only_becomes_one_text_block(self):
        inp = RawSubmissionInput(pasted_text="hello analysis")

        blocks = _build_content_blocks(inp)

        assert len(blocks) == 1
        assert blocks[0]["type"] == "text"
        assert "hello analysis" in blocks[0]["text"]

    def test_image_attachment_becomes_base64_image_block(self):
        raw_bytes = b"\x89PNG fake"
        inp = RawSubmissionInput(attachments=[
            RawAttachment(content_bytes=raw_bytes, mime_type="image/png",
                          filename="chart.png", attachment_type="figure", size_bytes=len(raw_bytes)),
        ])

        blocks = _build_content_blocks(inp)

        assert blocks[0]["type"] == "image"
        assert blocks[0]["source"]["media_type"] == "image/png"
        assert base64.standard_b64decode(blocks[0]["source"]["data"]) == raw_bytes

    def test_pdf_attachment_becomes_document_block(self):
        raw_bytes = b"%PDF-1.4 fake"
        inp = RawSubmissionInput(attachments=[
            RawAttachment(content_bytes=raw_bytes, mime_type="application/pdf",
                          filename="report.pdf", attachment_type="report", size_bytes=len(raw_bytes)),
        ])

        blocks = _build_content_blocks(inp)

        assert blocks[0]["type"] == "document"
        assert blocks[0]["source"]["media_type"] == "application/pdf"

    def test_text_attachment_is_decoded_and_included_inline(self):
        inp = RawSubmissionInput(attachments=[
            RawAttachment(content_bytes=b"raw text body", mime_type="text/plain",
                          filename="notes.txt", attachment_type="report", size_bytes=13),
        ])

        blocks = _build_content_blocks(inp)

        assert blocks[0]["type"] == "text"
        assert "raw text body" in blocks[0]["text"]

    def test_empty_submission_gets_a_placeholder_block(self):
        inp = RawSubmissionInput()

        blocks = _build_content_blocks(inp)

        assert blocks == [{"type": "text", "text": "(empty submission)"}]
