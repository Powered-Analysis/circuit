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

# Nicky's #35 ruling (2026-09-03): these five formats are accepted in beta, but
# the vision API only ingests JPEG/PNG/GIF/WebP natively, so each is rasterized
# to PNG at ingestion before it reaches any reviewer (issue #77 / dispatcher's
# `_transcode_figures`). Because a rasterized PNG's byte size bears no relation
# to the source file's raw size (a tiny SVG can rasterize far larger; a HEIC
# decodes larger than its compressed form), `classify_attachment` below skips
# the pre-transcode MAX_FIGURE_SIZE_BYTES check for these — the real ceiling is
# enforced once, post-transcode, on the bytes that are actually sent to the API.
TRANSCODABLE_FIGURE_MIME_TYPES = {
    "image/heic",
    "image/heif",
    "image/svg+xml",
    "image/tiff",
    "image/bmp",
}

ACCEPTED_FIGURE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
} | TRANSCODABLE_FIGURE_MIME_TYPES


def classify_attachment(att: RawAttachment, position: int) -> str:
    """Per-file validation status for a submission_attachments row (PRD 9)."""
    if position >= MAX_ATTACHMENTS:
        return "rejected_count"
    if att.size_bytes > MAX_FILE_SIZE_BYTES:
        return "rejected_size"
    if att.mime_type in ACCEPTED_FIGURE_MIME_TYPES:
        # figure-specific ceiling (PRD 2) — skipped pre-transcode for the five
        # rasterize-on-ingest formats; see TRANSCODABLE_FIGURE_MIME_TYPES above.
        if att.mime_type not in TRANSCODABLE_FIGURE_MIME_TYPES and att.size_bytes > MAX_FIGURE_SIZE_BYTES:
            return "rejected_size"
        return "accepted"
    if att.mime_type in ACCEPTED_REPORT_MIME_TYPES:
        return "accepted"
    return "rejected_type"
