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

# Figures carry a ceiling below the 10 MB document cap: a base64-encoded image
# inflates by 4/3, and the reviewer API caps a single image at ~5 MB of base64
# payload, so an accepted figure's raw bytes must stay under 5 MB × 3/4 =
# 3.75 MB (PRD 2 §Input Constraints). base64(3_750_000) ≈ 5_000_000 bytes, within
# the API's image limit — so an accepted figure can't deterministically fail the
# multimodal call. The 10 MB cap still governs reports.
MAX_FIGURE_SIZE_BYTES = 3_750_000  # 3.75 MB

ACCEPTED_REPORT_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/markdown",
    "text/plain",
    "text/rtf",
}

ACCEPTED_FIGURE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
}


def classify_attachment(att: RawAttachment, position: int) -> str:
    """Per-file validation status for a submission_attachments row (PRD 9)."""
    if position >= MAX_ATTACHMENTS:
        return "rejected_count"
    if att.size_bytes > MAX_FILE_SIZE_BYTES:
        return "rejected_size"
    if att.mime_type in ACCEPTED_FIGURE_MIME_TYPES:
        if att.size_bytes > MAX_FIGURE_SIZE_BYTES:  # figure-specific ceiling (PRD 2)
            return "rejected_size"
        return "accepted"
    if att.mime_type in ACCEPTED_REPORT_MIME_TYPES:
        return "accepted"
    return "rejected_type"
