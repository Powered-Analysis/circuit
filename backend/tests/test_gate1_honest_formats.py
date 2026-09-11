"""
Gate 1 "honest gating" format narrowing (PRD 2) — falsifying tests written from
the closing issue's acceptance criteria, independent of the implementation.

Governing spec, read in this order (never skipping ahead to the code):

  PRD 2 §Functional Requirements:
    - "Analysis report" — accepted formats are exactly PDF, .docx, .rtf,
      .txt/.text, and markdown/lightweight markup arriving as plain text.
      "Legacy binary Word .doc is not accepted ... and is rejected at Gate 1
      with 'Save as .docx or PDF and re-upload.'"
    - "Figure" — accepted extensions .png/.jpg/.jpeg/.gif/.webp natively;
      "Other image formats ... are rejected at Gate 1 with a 'convert to PNG
      or JPEG' message."
    - "Honest gating" — "the accepted lists above are a contract: a file
      Gate 1 accepts must never later fail (or silently vanish) because of
      its format."
    - "Input Constraints" — "Figures carry an additional 4 MB raw-byte
      ceiling so the base64-encoded payload (~5.34 MB after the 4/3 encoding
      overhead) stays comfortably within the direct Anthropic API's 10 MB
      per-image limit ... The 10 MB limit applies to the base64-encoded size
      on the direct API; the ~5 MB figure sometimes cited is the Amazon
      Bedrock / Google Vertex limit, which Circuit does not use."

  Issue #75 ("C35a: Honest Gate 1 — narrow accepted formats to the ratified
  lists + figure byte ceiling"), §Scope and §Acceptance criteria:
    - Item 1: drop `application/msword`; HEIC/HEIF, SVG, TIFF, BMP "stay
      gated until C35d lands its converters."
    - Item 2: per-type rejection copy — `.doc` -> "Save as .docx or PDF and
      re-upload"; other documents -> "convert to PDF or .docx"; images ->
      "convert to PNG or JPEG."
    - Item 3 (superseded — see below): originally named "the Anthropic
      API's ~5 MB image limit (raw ceiling ~3.75 MB)." Issue #172 records
      that this was the Bedrock/Vertex figure, not the direct API Circuit
      actually calls; Nicky's ruling on PR #160 (#162) corrected PRD 2
      §Input Constraints to the 10 MB direct-API ceiling quoted above, which
      the PRD edit landing in the pinned `circuit-prds` submodule now
      reflects. The falsifying test below asserts the corrected boundary,
      per #172's explicit ask to the SDET once that PRD edit merged.
    - Acceptance criterion: "Every format Gate 1 accepts survives the
      pipeline end-to-end; every dropped format is rejected at Gate 1 with
      the specific convert-to message." / "`classify_attachment` statuses
      stay consistent ... so `submission_attachments.validation_status`
      remains truthful."

Per the SDET independence rule (docs/team/sdet.md), these tests are derived
from PRD 2 and issue #75 only, never from the closing PR's description or
rationale. Mocked at nothing — `_gate1_validate` and `classify_attachment`
are pure functions, and `_build_content_blocks` is exercised directly with no
network/DB boundary crossed.
"""
from __future__ import annotations

import math

import pytest

from app.dispatcher.dispatcher import _gate1_validate
from app.models.input import (
    MAX_FIGURE_SIZE_BYTES,
    RawAttachment,
    RawSubmissionInput,
    classify_attachment,
)
from app.reviewers import context_reviewer as ctx_mod


def _report(*, mime_type: str, filename: str, size_bytes: int = 1024) -> RawAttachment:
    return RawAttachment(
        content_bytes=b"x" * min(size_bytes, 1024),
        mime_type=mime_type,
        filename=filename,
        attachment_type="report",
        size_bytes=size_bytes,
    )


def _figure(*, mime_type: str, filename: str, size_bytes: int = 1024) -> RawAttachment:
    return RawAttachment(
        content_bytes=b"x" * min(size_bytes, 1024),
        mime_type=mime_type,
        filename=filename,
        attachment_type="figure",
        size_bytes=size_bytes,
    )


# ── Legacy .doc: dropped from the ratified report list (PRD 2 "Analysis
#    report"; issue #75 scope item 1) with its own conversion message (item 2)
#    ─────────────────────────────────────────────────────────────────────────

def test_legacy_doc_is_rejected_with_specific_conversion_message():
    inp = RawSubmissionInput(
        attachments=[_report(mime_type="application/msword", filename="analysis.doc")]
    )
    ok, rejection_type, message = _gate1_validate(inp)
    assert not ok
    assert rejection_type == "unsupported_file_type"
    assert "docx" in message.lower() and "pdf" in message.lower()


def test_legacy_doc_classifies_as_rejected_type_not_accepted():
    """classify_attachment must stay truthful for submission_attachments.
    validation_status once .doc is off the accepted list (issue #75
    acceptance criteria)."""
    status = classify_attachment(
        RawAttachment(
            content_bytes=b"x",
            mime_type="application/msword",
            filename="analysis.doc",
            attachment_type="report",
            size_bytes=1024,
        ),
        position=0,
    )
    assert status == "rejected_type"


# ── Figures gated pending C35d converters: HEIC/HEIF, SVG, TIFF, BMP, plus
#    the never-accepted AVIF/ICO family (issue #75 scope item 1) ────────────

@pytest.mark.parametrize(
    "mime_type,filename",
    [
        ("image/heic", "chart.heic"),
        ("image/heif", "chart.heif"),
        ("image/svg+xml", "chart.svg"),
        ("image/tiff", "chart.tiff"),
        ("image/bmp", "chart.bmp"),
        ("image/avif", "chart.avif"),
        ("image/x-icon", "chart.ico"),
    ],
)
def test_ungated_image_formats_are_rejected_with_png_or_jpeg_message(mime_type, filename):
    inp = RawSubmissionInput(attachments=[_figure(mime_type=mime_type, filename=filename)])
    ok, rejection_type, message = _gate1_validate(inp)
    assert not ok, f"{filename!r} ({mime_type}) is not yet on the ratified figure list"
    assert rejection_type == "unsupported_file_type"
    assert "png" in message.lower() and "jpeg" in message.lower()


@pytest.mark.parametrize(
    "mime_type,filename",
    [
        ("image/png", "chart.png"),
        ("image/jpeg", "chart.jpg"),
        ("image/gif", "chart.gif"),
        ("image/webp", "chart.webp"),
    ],
)
def test_native_figure_formats_are_accepted(mime_type, filename):
    inp = RawSubmissionInput(attachments=[_figure(mime_type=mime_type, filename=filename)])
    ok, _, _ = _gate1_validate(inp)
    assert ok


# ── Honest gating: a format Gate 1 accepts must never silently vanish
#    downstream (PRD 2 "Honest gating") ──────────────────────────────────────

def test_docx_accepted_at_gate1_does_not_silently_vanish_downstream():
    """PRD 2 "Honest gating": "a file Gate 1 accepts must never later fail (or
    silently vanish) because of its format." .docx is squarely on the
    ratified "Analysis report" list, so Gate 1 accepts it -- but
    `_build_content_blocks` (the context reviewer's one-time extraction input,
    app/reviewers/context_reviewer.py) only special-cases the figure mimes,
    `application/pdf`, and `text/*` prefixes. The .docx MIME type
    (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`)
    matches none of those branches, so a Gate-1-accepted, docx-only submission
    produces zero content blocks and falls through to the "(empty submission)"
    sentinel -- the exact silent-vanish failure mode this PRD section exists
    to rule out."""
    docx = _report(
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename="analysis.docx",
        size_bytes=2048,
    )
    inp = RawSubmissionInput(attachments=[docx])

    ok, _, _ = _gate1_validate(inp)
    assert ok, "Gate 1 should accept .docx per the ratified report list"

    blocks = ctx_mod._build_content_blocks(inp)
    assert blocks != [{"type": "text", "text": "(empty submission)"}], (
        "a Gate-1-accepted .docx attachment produced no content block and fell "
        "through to the empty-submission sentinel -- PRD 2's honest-gating "
        "contract says an accepted format must never silently vanish downstream"
    )


# ── Figure byte ceiling: named explicitly in PRD 2 and issue #75 scope item 3
#    ─────────────────────────────────────────────────────────────────────────

def test_max_figure_size_fits_named_anthropic_image_ceiling():
    """PRD 2 §Input Constraints (corrected per issue #172/#162): figures carry
    a 4 MB raw-byte ceiling "so the base64-encoded payload (~5.34 MB after the
    4/3 encoding overhead) stays comfortably within the direct Anthropic
    API's 10 MB per-image limit." The ~5 MB figure once cited here was the
    Amazon Bedrock / Google Vertex limit, which Circuit does not use since it
    calls the direct API. A MAX_FIGURE_SIZE_BYTES-sized figure's base64
    encoding must therefore fit at or under the real 10 MiB ceiling."""
    encoded_bytes = math.ceil(MAX_FIGURE_SIZE_BYTES / 3) * 4
    ten_mib = 10 * 1024 * 1024
    assert encoded_bytes <= ten_mib, (
        f"MAX_FIGURE_SIZE_BYTES={MAX_FIGURE_SIZE_BYTES:,} raw bytes base64-encodes "
        f"to {encoded_bytes:,} bytes, {encoded_bytes - ten_mib:,} bytes over the "
        f"10 MB direct Anthropic API per-image limit named in PRD 2 Input "
        f"Constraints (corrected per issue #172 from the Bedrock/Vertex-only "
        f"~5 MB figure originally cited)"
    )


def test_oversized_figure_at_new_ceiling_classifies_as_rejected_size():
    status = classify_attachment(
        RawAttachment(
            content_bytes=b"x",
            mime_type="image/png",
            filename="big.png",
            attachment_type="figure",
            size_bytes=MAX_FIGURE_SIZE_BYTES + 1,
        ),
        position=0,
    )
    assert status == "rejected_size"
