"""
Attachment persistence across the Gate 1 boundary (PRD 9 §submission_attachments).

Governing spec: refs/circuit-prds/v1/prd9_data_logging_privacy.md
  §submissions: "Rejected submissions get a `submissions` row … and no child
  rows — except `submission_attachments`, which records a metadata row for
  every uploaded file regardless of outcome (with no Storage upload for a
  rejected submission)."
  §submission_attachments: "One row per uploaded file, written at upload time
  regardless of overall submission outcome. Every file in Supabase Storage
  must have a row here." validation_status is set per file.

The existing dispatch tests mock `_persist_attachments` out entirely
(test_gate1_rejection_persistence.py), so this invariant — a row is always
recorded, but bytes reach Storage only for an accepted file on a validated
submission — was unverified. `_persist_attachments` owns that rule; these
tests drive it directly over the real `classify_attachment`, mocking only the
two persistence seams (`record_attachment`, `upload_attachment`).
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.dispatcher import dispatcher as dispatcher_mod
from app.models.input import RawAttachment, RawSubmissionInput

_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _attachment(mime_type: str = "application/pdf", filename: str = "a.pdf") -> RawAttachment:
    return RawAttachment(
        content_bytes=b"bytes",
        mime_type=mime_type,
        filename=filename,
        attachment_type="report",
        size_bytes=5,
    )


async def _run_persist(inp: RawSubmissionInput, gate1_ok: bool, upload_return="req/0_a.pdf"):
    record_mock = AsyncMock()
    upload_mock = AsyncMock(return_value=upload_return)
    with patch.object(dispatcher_mod, "record_attachment", record_mock), \
         patch.object(dispatcher_mod, "upload_attachment", upload_mock):
        await dispatcher_mod._persist_attachments(pool=None, inp=inp, gate1_ok=gate1_ok)
    return record_mock, upload_mock


@pytest.mark.asyncio
async def test_rejected_submission_records_attachment_row_but_uploads_nothing():
    """PRD 9: a rejected submission records a submission_attachments row for the
    file, with NO Storage upload and a null storage_url."""
    inp = RawSubmissionInput(attachments=[_attachment()])
    record_mock, upload_mock = await _run_persist(inp, gate1_ok=False)

    upload_mock.assert_not_awaited()
    record_mock.assert_awaited_once()
    kwargs = record_mock.await_args.kwargs
    assert kwargs["storage_url"] is None
    assert kwargs["validation_status"] == "accepted"  # the file itself is fine; the submission was rejected
    assert kwargs["position"] == 0


@pytest.mark.asyncio
async def test_validated_submission_uploads_accepted_file_and_records_its_storage_url():
    """On a validated submission an accepted file is uploaded and its returned
    storage key is recorded on the row."""
    inp = RawSubmissionInput(attachments=[_attachment()])
    record_mock, upload_mock = await _run_persist(inp, gate1_ok=True, upload_return="req/0_a.pdf")

    upload_mock.assert_awaited_once()
    record_mock.assert_awaited_once()
    assert record_mock.await_args.kwargs["storage_url"] == "req/0_a.pdf"
    assert record_mock.await_args.kwargs["validation_status"] == "accepted"


@pytest.mark.asyncio
async def test_validated_submission_does_not_upload_a_rejected_type_file():
    """Even on a validated submission, only accepted files reach Storage: an
    unsupported-type file still gets a row (validation_status rejected_type)
    but is never uploaded."""
    inp = RawSubmissionInput(attachments=[_attachment(mime_type="application/msword", filename="legacy.doc")])
    record_mock, upload_mock = await _run_persist(inp, gate1_ok=True)

    upload_mock.assert_not_awaited()
    record_mock.assert_awaited_once()
    kwargs = record_mock.await_args.kwargs
    assert kwargs["storage_url"] is None
    assert kwargs["validation_status"] == "rejected_type"
