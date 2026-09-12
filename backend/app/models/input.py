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
# inflates by 4/3, and the Claude API (called directly, not via Bedrock/Vertex —
# see fly_oidc_audience in config.py) caps a single base64-encoded image at 10 MB
# (https://platform.claude.com/docs/en/build-with-claude/vision#request-limits;
# the 5 MB figure once used here was the Bedrock/Vertex-only limit, not ours).
# 4 MB of raw bytes encodes to ~5.33 MB of base64 — comfortably inside that 10 MB
# ceiling — so an accepted figure can't deterministically fail the multimodal
# call (PRD 2 §Input Constraints). The 10 MB cap still governs reports.
MAX_FIGURE_SIZE_BYTES = 4_000_000  # 4 MB

ACCEPTED_REPORT_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/markdown",
    "text/plain",
    "text/rtf",
    "application/rtf",
}

# Nicky's #35 ruling accepted HEIC/HEIF/SVG/TIFF/BMP on the premise that
# rasterizing them to PNG at ingestion was just a format conversion. It wasn't:
# a rasterized PNG's byte size bears no relation to the source file's raw size
# (a tiny SVG can rasterize far larger; a HEIC decodes larger than its
# compressed form), so the size Gate 1 sees at upload isn't the size that
# actually reaches the API. Nicky reversed that ruling on review of this PR —
# a file type can't be accepted if its processed size isn't known until after
# upload, full stop — so these five stay rejected like any other unsupported
# image format (see #35 conformance follow-up).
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
        if att.size_bytes > MAX_FIGURE_SIZE_BYTES:
            return "rejected_size"
        return "accepted"
    if att.mime_type in ACCEPTED_REPORT_MIME_TYPES:
        return "accepted"
    return "rejected_type"
