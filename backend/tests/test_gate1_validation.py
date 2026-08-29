"""
Gate 1 structural validation (PRD 2) — falsifying tests written from the spec,
independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd2_input_handling_validation.md
  - "Input Constraints" (P0): min 1 char text-or-attachment; max 50,000 chars
    pasted text; 10 MB per-file cap; 5-attachment count cap; hard reject raw
    data files (CSV/Excel/JSON), unsupported extensions, blank submissions.
  - "Accepted extensions" for analysis reports spans word processing, PDF/
    fixed-layout, markdown/lightweight markup, and "other document formats"
    (.tex/.latex, .odt, .wpd, .pages, .xps, .djvu, among many others).
  - "Edge Cases": "Mixed pass/fail attachments (e.g., valid text + oversized
    figure) — entire submission is rejected with per-attachment feedback."

`_gate1_validate` (app/dispatcher/dispatcher.py) is the sole implementation
of this gate; it is exercised directly as a pure function — no mocking
needed, no network/DB boundary crossed.
"""
from __future__ import annotations

import pytest

from app.dispatcher.dispatcher import _gate1_validate
from app.models.input import (
    MAX_ATTACHMENTS,
    MAX_FILE_SIZE_BYTES,
    MAX_PASTED_TEXT_CHARS,
    RawAttachment,
    RawSubmissionInput,
)


def _text_input(chars: int) -> RawSubmissionInput:
    return RawSubmissionInput(pasted_text="a" * chars)


def _attachment(
    *, size_bytes: int = 1024, mime_type: str = "application/pdf", filename: str = "report.pdf"
) -> RawAttachment:
    return RawAttachment(
        content_bytes=b"x" * min(size_bytes, 1024),
        mime_type=mime_type,
        filename=filename,
        attachment_type="report",
        size_bytes=size_bytes,
    )


# ── Pasted-text length boundary (PRD 2: "Maximum: analysis text limited to
#    50,000 characters") ─────────────────────────────────────────────────────

def test_pasted_text_at_max_length_is_accepted():
    ok, _, _ = _gate1_validate(_text_input(MAX_PASTED_TEXT_CHARS))
    assert ok


def test_pasted_text_over_max_length_is_rejected():
    ok, rejection_type, _ = _gate1_validate(_text_input(MAX_PASTED_TEXT_CHARS + 1))
    assert not ok
    assert rejection_type == "text_too_long"


# ── Minimum input (PRD 2: "Minimum: 1 character in the text entry box or an
#    attachment") ────────────────────────────────────────────────────────────

def test_completely_empty_submission_is_rejected():
    ok, rejection_type, _ = _gate1_validate(RawSubmissionInput())
    assert not ok
    assert rejection_type == "empty_submission"


def test_single_character_text_is_accepted():
    ok, _, _ = _gate1_validate(_text_input(1))
    assert ok


def test_attachment_only_with_no_text_is_accepted():
    inp = RawSubmissionInput(attachments=[_attachment()])
    ok, _, _ = _gate1_validate(inp)
    assert ok


# ── Per-file size cap (PRD 2: "a per-file size cap of 10 MB ... apply to
#    both reports and figures") ──────────────────────────────────────────────

def test_attachment_at_max_size_is_accepted():
    inp = RawSubmissionInput(attachments=[_attachment(size_bytes=MAX_FILE_SIZE_BYTES)])
    ok, _, _ = _gate1_validate(inp)
    assert ok


def test_attachment_over_max_size_is_rejected():
    inp = RawSubmissionInput(attachments=[_attachment(size_bytes=MAX_FILE_SIZE_BYTES + 1)])
    ok, rejection_type, _ = _gate1_validate(inp)
    assert not ok
    assert rejection_type == "file_too_large"


# ── Attachment count cap (PRD 2: "a count cap of 5 attachments per
#    submission") ─────────────────────────────────────────────────────────────

def test_five_attachments_are_accepted():
    inp = RawSubmissionInput(
        attachments=[_attachment(filename=f"r{i}.pdf") for i in range(MAX_ATTACHMENTS)]
    )
    ok, _, _ = _gate1_validate(inp)
    assert ok


def test_six_attachments_are_rejected():
    inp = RawSubmissionInput(
        attachments=[_attachment(filename=f"r{i}.pdf") for i in range(MAX_ATTACHMENTS + 1)]
    )
    ok, rejection_type, _ = _gate1_validate(inp)
    assert not ok
    assert rejection_type == "too_many_attachments"


# ── Hard reject: raw data files (PRD 2: "Hard reject: raw data files (CSV,
#    Excel, JSON)") ───────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "mime_type,filename",
    [
        ("text/csv", "data.csv"),
        ("application/vnd.ms-excel", "data.xls"),
        (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "data.xlsx",
        ),
        ("application/json", "data.json"),
    ],
)
def test_raw_data_files_are_hard_rejected(mime_type, filename):
    inp = RawSubmissionInput(attachments=[_attachment(mime_type=mime_type, filename=filename)])
    ok, rejection_type, _ = _gate1_validate(inp)
    assert not ok
    assert rejection_type == "unsupported_file_type"


# ── Accepted report extensions named explicitly in PRD 2 ────────────────────
# PRD 2 lists a much larger set of accepted report extensions than the six
# MIME types in `ACCEPTED_REPORT_MIME_TYPES` recognizes. These are the actual
# MIME types Python's stdlib `mimetypes` registry (an authority independent
# of this codebase) assigns to extensions the PRD explicitly names as
# accepted: .odt, .wpd, .tex/.latex, .xps, .djvu, .dotx, .pages.
#
# SPEC-VS-CODE DISCREPANCY: PRD 2's Functional Requirements list these
# extensions under "Analysis report" as P0-accepted, but
# `ACCEPTED_REPORT_MIME_TYPES` (app/models/input.py) only recognizes
# .pdf/.docx/.doc/.md/.txt/.rtf. Every other PRD-named report format is
# hard-rejected by Gate 1 with "unsupported file type" — the opposite of
# what the PRD promises. See PR body for detail; do not weaken this test to
# match current behavior.
@pytest.mark.parametrize(
    "mime_type,filename",
    [
        ("application/vnd.oasis.opendocument.text", "report.odt"),
        ("application/vnd.wordperfect", "report.wpd"),
        ("text/x-tex", "report.tex"),
        ("application/vnd.ms-xpsdocument", "report.xps"),
        ("image/vnd.djvu", "report.djvu"),
        (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.template",
            "report.dotx",
        ),
        ("application/vnd.apple.pages", "report.pages"),
    ],
)
def test_prd_named_report_extensions_are_accepted(mime_type, filename):
    inp = RawSubmissionInput(attachments=[_attachment(mime_type=mime_type, filename=filename)])
    ok, rejection_type, _ = _gate1_validate(inp)
    assert ok, (
        f"PRD 2 lists {filename!r} as an accepted analysis-report format, but Gate 1 "
        f"rejected it as {rejection_type!r}"
    )


# ── Mixed pass/fail attachments (PRD 2 Edge Cases: "Mixed pass/fail
#    attachments ... entire submission is rejected with per-attachment
#    feedback") ────────────────────────────────────────────────────────────────

def test_mixed_pass_fail_attachments_reject_whole_submission():
    inp = RawSubmissionInput(
        pasted_text="valid analysis text",
        attachments=[
            _attachment(filename="good.pdf", size_bytes=1024),
            _attachment(filename="oversized.png", size_bytes=MAX_FILE_SIZE_BYTES + 1),
        ],
    )
    ok, _, _ = _gate1_validate(inp)
    assert not ok


# SPEC-VS-CODE DISCREPANCY: the PRD promises "per-attachment feedback" when
# multiple attachments fail for different reasons, but `_gate1_validate`
# returns a single (bool, str, str) tuple and stops at the first failing
# attachment — the second failure's filename/reason never reaches the
# message. Do not weaken this to accept a single-attachment message.
def test_mixed_pass_fail_rejection_message_covers_every_failing_attachment():
    inp = RawSubmissionInput(
        pasted_text="valid analysis text",
        attachments=[
            _attachment(filename="oversized.png", size_bytes=MAX_FILE_SIZE_BYTES + 1),
            _attachment(filename="badtype.exe", mime_type="application/x-msdownload"),
        ],
    )
    ok, _, message = _gate1_validate(inp)
    assert not ok
    assert "oversized.png" in message
    assert "badtype.exe" in message
