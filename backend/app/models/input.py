"""Input models: raw submission data and Gate 1 validated forms."""
from __future__ import annotations

from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class RawAttachment(BaseModel):
    content_bytes: bytes
    mime_type: str
    filename: str
    attachment_type: str  # "report" | "figure"
    size_bytes: int


class RawSubmissionInput(BaseModel):
    """Parsed from the multipart HTTP request; passes Gate 1 before dispatch."""
    request_id: UUID = Field(default_factory=uuid4)
    user_id: UUID | None = None  # populated from the authenticated Supabase user before dispatch (PRD 1)
    pasted_text: str | None = None
    attachments: list[RawAttachment] = []
    capture_source: str = "web_form"
    harness_run_id: str | None = None


# Gate 1 size limits (PRD 2)
MAX_PASTED_TEXT_CHARS = 50_000
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_ATTACHMENTS = 5

ACCEPTED_REPORT_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    "text/markdown",
    "text/plain",
    "text/rtf",
}

ACCEPTED_FIGURE_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/gif",
    "image/bmp",
    "image/tiff",
    "image/webp",
    "image/avif",
    "image/heic",
    "image/heif",
    "image/x-icon",
    "image/svg+xml",
}


def classify_attachment(att: RawAttachment, position: int) -> str:
    """Per-file validation status for a submission_attachments row (PRD 9)."""
    if position >= MAX_ATTACHMENTS:
        return "rejected_count"
    if att.size_bytes > MAX_FILE_SIZE_BYTES:
        return "rejected_size"
    if att.mime_type not in ACCEPTED_FIGURE_MIME_TYPES | ACCEPTED_REPORT_MIME_TYPES:
        return "rejected_type"
    return "accepted"
