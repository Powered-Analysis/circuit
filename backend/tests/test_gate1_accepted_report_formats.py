"""
Gate 1 positive acceptance of the report (document) formats (PRD 2 §Input
Types). The suite already pins the *rejections* (legacy .doc, ungated image
formats, raw-data files, long-tail extensions — test_gate1_validation.py,
test_gate1_honest_formats.py) and the .rtf MIME alias
(test_rtf_application_mime_alias.py), but had no test that the accepted report
MIME types actually pass Gate 1. An honest gate is defined as much by what it
lets through as by what it stops: a regression that narrowed
ACCEPTED_REPORT_MIME_TYPES (dropping PDF, .docx, markdown, or plain text)
would sail past every existing test.

Governing spec: refs/circuit-prds/v1/prd2_input_handling_validation.md
  §Input Types: accepted report formats are PDF (.pdf), Word (.docx), rich
  text (.rtf), plain text (.txt), and markdown/lightweight markup arriving as
  plain text (.md …). Figures carry an extra 4 MB ceiling; reports are bound
  only by the 10 MB per-file cap.

`_gate1_validate` and `classify_attachment` are pure functions — no mocking.
"""
from __future__ import annotations

import pytest

from app.dispatcher.dispatcher import _gate1_validate
from app.models.input import (
    MAX_FIGURE_SIZE_BYTES,
    MAX_FILE_SIZE_BYTES,
    RawAttachment,
    RawSubmissionInput,
    classify_attachment,
)

_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# The accepted report formats PRD 2 enumerates, by the MIME type Gate 1 sees.
# .rtf (text/rtf and application/rtf) is covered in test_rtf_application_mime_alias.py.
_ACCEPTED_REPORT_CASES = [
    ("application/pdf", "analysis.pdf"),
    (_DOCX_MIME, "analysis.docx"),
    ("text/markdown", "analysis.md"),
    ("text/plain", "analysis.txt"),
]


def _report_attachment(mime_type: str, filename: str, size_bytes: int = 1_000) -> RawAttachment:
    return RawAttachment(
        content_bytes=b"x" * size_bytes,
        mime_type=mime_type,
        filename=filename,
        attachment_type="report",
        size_bytes=size_bytes,
    )


@pytest.mark.parametrize("mime_type,filename", _ACCEPTED_REPORT_CASES)
def test_accepted_report_mime_types_pass_gate1(mime_type, filename):
    inp = RawSubmissionInput(pasted_text=None, attachments=[_report_attachment(mime_type, filename)])
    ok, rejection_type, message = _gate1_validate(inp)
    assert ok is True, f"{mime_type} must pass Gate 1, got {rejection_type!r}: {message!r}"
    assert rejection_type == ""


@pytest.mark.parametrize("mime_type,filename", _ACCEPTED_REPORT_CASES)
def test_accepted_report_mime_types_classify_as_accepted(mime_type, filename):
    status = classify_attachment(_report_attachment(mime_type, filename), position=0)
    assert status == "accepted"


def test_report_between_the_figure_ceiling_and_the_file_cap_is_accepted():
    """A report is bound by the 10 MB per-file cap, not the 4 MB figure ceiling:
    a PDF larger than MAX_FIGURE_SIZE_BYTES but under MAX_FILE_SIZE_BYTES must be
    accepted — falsifies wrongly applying the figure ceiling to documents."""
    size = (MAX_FIGURE_SIZE_BYTES + MAX_FILE_SIZE_BYTES) // 2
    assert MAX_FIGURE_SIZE_BYTES < size < MAX_FILE_SIZE_BYTES
    att = _report_attachment("application/pdf", "big.pdf", size_bytes=size)
    assert classify_attachment(att, position=0) == "accepted"
    ok, _, _ = _gate1_validate(RawSubmissionInput(pasted_text=None, attachments=[att]))
    assert ok is True
