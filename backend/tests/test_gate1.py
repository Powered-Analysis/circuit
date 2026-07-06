"""Tier 1 — dispatcher._gate1_validate (PRD 2 Gate 1 structural validation)."""
from __future__ import annotations

from app.dispatcher.dispatcher import _gate1_validate
from app.models.input import (
    MAX_ATTACHMENTS,
    MAX_FILE_SIZE_BYTES,
    MAX_PASTED_TEXT_CHARS,
    RawAttachment,
    RawSubmissionInput,
)


def _attachment(mime_type="text/plain", size_bytes=1000, att_type="report"):
    # size_bytes drives the gate check independently of actual payload size —
    # keeps the too-large test cheap instead of allocating a real 10MB blob.
    return RawAttachment(
        content_bytes=b"x",
        mime_type=mime_type,
        filename="f.txt",
        attachment_type=att_type,
        size_bytes=size_bytes,
    )


def test_pasted_text_too_long_is_rejected():
    inp = RawSubmissionInput(pasted_text="a" * (MAX_PASTED_TEXT_CHARS + 1))

    ok, rejection_type, message = _gate1_validate(inp)

    assert ok is False
    assert rejection_type == "text_too_long"
    assert message


def test_pasted_text_at_max_length_is_accepted():
    inp = RawSubmissionInput(pasted_text="a" * MAX_PASTED_TEXT_CHARS)

    ok, _, _ = _gate1_validate(inp)

    assert ok is True


def test_no_text_and_no_attachments_is_rejected():
    inp = RawSubmissionInput(pasted_text=None, attachments=[])

    ok, rejection_type, _ = _gate1_validate(inp)

    assert ok is False
    assert rejection_type == "empty_submission"


def test_too_many_attachments_is_rejected():
    inp = RawSubmissionInput(
        pasted_text="hello",
        attachments=[_attachment() for _ in range(MAX_ATTACHMENTS + 1)],
    )

    ok, rejection_type, _ = _gate1_validate(inp)

    assert ok is False
    assert rejection_type == "too_many_attachments"


def test_max_attachments_exactly_is_accepted():
    inp = RawSubmissionInput(
        pasted_text="hello",
        attachments=[_attachment() for _ in range(MAX_ATTACHMENTS)],
    )

    ok, _, _ = _gate1_validate(inp)

    assert ok is True


def test_attachment_over_size_limit_is_rejected():
    inp = RawSubmissionInput(
        pasted_text="hello",
        attachments=[_attachment(size_bytes=MAX_FILE_SIZE_BYTES + 1)],
    )

    ok, rejection_type, _ = _gate1_validate(inp)

    assert ok is False
    assert rejection_type == "file_too_large"


def test_unsupported_mime_type_is_rejected():
    inp = RawSubmissionInput(
        pasted_text="hello",
        attachments=[_attachment(mime_type="application/x-executable")],
    )

    ok, rejection_type, _ = _gate1_validate(inp)

    assert ok is False
    assert rejection_type == "unsupported_file_type"


def test_valid_text_only_submission_passes():
    inp = RawSubmissionInput(pasted_text="A valid analysis write-up.")

    ok, rejection_type, message = _gate1_validate(inp)

    assert ok is True
    assert rejection_type == ""
    assert message == ""


def test_valid_figure_attachment_passes():
    inp = RawSubmissionInput(
        pasted_text="A valid analysis write-up.",
        attachments=[_attachment(mime_type="image/png", att_type="figure")],
    )

    ok, _, _ = _gate1_validate(inp)

    assert ok is True
