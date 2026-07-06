"""Tier 1 — reviewers/_critique_base.py pure helpers (context formatting, prompt
assembly, multimodal content blocks, and LLM-response finding parsing)."""
from __future__ import annotations

import base64

from app.models.output import ExtractedContext, ReviewerCategory, Severity
from app.reviewers._critique_base import (
    _build_analysis_text,
    _format_context,
    _parse_findings,
    build_user_content,
    build_user_message,
)

from conftest import make_finding_payload


class TestFormatContext:
    def test_all_fields_present(self):
        ctx = ExtractedContext(
            research_question="q", data_sources="d", hypotheses="h",
            analytic_methods="m", key_findings="k",
        )

        out = _format_context(ctx)

        assert "Research question: q" in out
        assert "Data sources: d" in out
        assert "Hypotheses: h" in out
        assert "Analytic methods: m" in out
        assert "Key findings: k" in out

    def test_partial_fields_only_include_what_is_present(self):
        ctx = ExtractedContext(research_question="q")

        assert _format_context(ctx) == "Research question: q"

    def test_no_fields_present_returns_placeholder(self):
        assert _format_context(ExtractedContext()) == "(none extracted)"


class TestBuildAnalysisText:
    # Pasted text and attachment-extracted text are complementary (e.g. pasted
    # instructions/context alongside an uploaded report), not alternatives — a user
    # should never have one silently dropped because the other is present.

    def test_both_present_includes_both_labeled(self, critique_input):
        critique_input.pasted_text = "Focus on the churn number in section 4."
        critique_input.extracted_text = "Q4 report: churn rose 3pts..."

        out = _build_analysis_text(critique_input)

        assert "Focus on the churn number in section 4." in out
        assert "Q4 report: churn rose 3pts..." in out
        assert "[User-provided text]" in out
        assert "[Attachment analysis text]" in out

    def test_only_extracted_text_returns_it_alone(self, critique_input):
        critique_input.pasted_text = None
        critique_input.extracted_text = "report body only"

        assert _build_analysis_text(critique_input) == "report body only"

    def test_only_pasted_text_returns_it_alone(self, critique_input):
        critique_input.pasted_text = "pasted only"
        critique_input.extracted_text = None

        assert _build_analysis_text(critique_input) == "pasted only"

    def test_neither_present_returns_placeholder(self, critique_input):
        critique_input.pasted_text = None
        critique_input.extracted_text = None

        assert _build_analysis_text(critique_input) == "(no analysis text provided)"


class TestBuildUserMessage:
    def test_includes_both_pasted_and_extracted_when_both_present(self, critique_input):
        critique_input.pasted_text = "pasted notes"
        critique_input.extracted_text = "from attachment"

        msg = build_user_message(critique_input)

        assert "pasted notes" in msg
        assert "from attachment" in msg

    def test_falls_back_to_pasted_text_when_no_extracted_text(self, critique_input):
        critique_input.extracted_text = None
        critique_input.pasted_text = "pasted only"

        assert "pasted only" in build_user_message(critique_input)

    def test_falls_back_to_placeholder_when_both_missing(self, critique_input):
        critique_input.extracted_text = None
        critique_input.pasted_text = None

        assert "(no analysis text provided)" in build_user_message(critique_input)

    def test_includes_domain_and_type(self, critique_input):
        msg = build_user_message(critique_input)

        assert "marketing analytics" in msg
        assert "observational" in msg


class TestBuildUserContent:
    def test_non_multimodal_always_returns_plain_string(self, critique_input):
        critique_input.figure_bytes = b"some bytes"
        content = build_user_content(critique_input, multimodal=False)

        assert isinstance(content, str)

    def test_multimodal_without_a_figure_returns_plain_string(self, critique_input):
        critique_input.figure_bytes = None

        content = build_user_content(critique_input, multimodal=True)

        assert isinstance(content, str)

    def test_multimodal_with_a_figure_returns_text_and_image_blocks(self, critique_input):
        raw_bytes = b"\x89PNG fake bytes"
        critique_input.figure_bytes = raw_bytes
        critique_input.figure_mime_type = "image/jpeg"

        content = build_user_content(critique_input, multimodal=True)

        assert isinstance(content, list)
        assert content[0]["type"] == "text"
        assert content[1]["type"] == "image"
        assert content[1]["source"]["media_type"] == "image/jpeg"
        assert base64.standard_b64decode(content[1]["source"]["data"]) == raw_bytes

    def test_multimodal_figure_defaults_media_type_when_missing(self, critique_input):
        critique_input.figure_bytes = b"raw bytes"
        critique_input.figure_mime_type = None

        content = build_user_content(critique_input, multimodal=True)

        assert content[1]["source"]["media_type"] == "image/png"


class TestParseFindings:
    def test_well_formed_payload_produces_a_finding(self):
        payload = {"findings": [make_finding_payload(severity="critical")]}

        findings = _parse_findings(payload, ReviewerCategory.measurement)

        assert len(findings) == 1
        assert findings[0].error_category == ReviewerCategory.measurement
        assert findings[0].severity == Severity.critical

    def test_empty_findings_array_produces_empty_list(self):
        assert _parse_findings({"findings": []}, ReviewerCategory.measurement) == []

    def test_missing_findings_key_produces_empty_list(self):
        assert _parse_findings({}, ReviewerCategory.measurement) == []

    def test_missing_optional_keys_default_safely(self):
        findings = _parse_findings({"findings": [{}]}, ReviewerCategory.outliers)

        f = findings[0]
        assert f.severity == Severity.standard
        assert f.not_fixable is False
        assert f.evidence == ""
        assert f.explanation == ""
        assert f.next_step == ""
        assert f.remediation_outlook == ""

    def test_invalid_severity_string_falls_back_to_standard(self):
        payload = {"findings": [make_finding_payload(severity="extremely-bad")]}

        findings = _parse_findings(payload, ReviewerCategory.measurement)

        assert findings[0].severity == Severity.standard
