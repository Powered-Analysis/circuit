"""
Gate 1 `.rtf` MIME alias acceptance (PRD 2 §Input Types) — falsifying tests
written from the closing issue's report, independent of the implementation.

Governing spec, read in this order (never skipping ahead to the code):

  PRD 2 §Input Types (refs/circuit-prds/v1/prd2_input_handling_validation.md):
    "Analysis report ... Accepted formats are exactly those the pipeline can
    process end-to-end: ... rich text (.rtf, decoded server-side) ..." and
    "Honest gating ... a file Gate 1 accepts must never later fail (or
    silently vanish) because of its format."

  Issue #186 ("Gate 1 rejects .rtf uploads sent as application/rtf — PRD 2
  lists .rtf as accepted"):
    "`application/rtf` is the IANA-registered media type for RTF, and it's
    what many browser/OS combinations send for a .rtf upload (`text/rtf` is
    common on Windows; macOS/Linux browsers frequently send
    `application/rtf`). Those uploads hit `classify_attachment` ->
    `rejected_type` and the user gets a 'convert to PDF or .docx' message for
    a file format the product documentation says is accepted." Suggested
    fix (confirmed as the acceptance bar): "Add `application/rtf` to
    `ACCEPTED_REPORT_MIME_TYPES` and extend the `context_reviewer.py`
    extraction branch to `{"text/rtf", "application/rtf"}`... the SDET can
    falsify with an `application/rtf` upload case."

PRD 2 names only the file extension and behavior (".rtf, decoded
server-side"), not a specific MIME string, so both standard spellings a real
browser/OS can send for a `.rtf` file must be honored for the format to be
"accepted" in the sense the PRD promises — an .rtf file rejected merely
because of which of the two IANA-valid MIME strings the browser chose would
be exactly the honest-gating violation PRD 2 rules out.

Per the SDET independence rule (docs/team/sdet.md), these tests are derived
from PRD 2 and issue #186 only, never from the closing PR's description or
rationale. Mocked at the `messages.create` boundary (the convention
established in PR #8) for the extraction-reaches-the-reviewer test; the Gate
1 / classify_attachment tests are pure-function and cross no boundary.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.dispatcher.dispatcher import _gate1_validate
from app.models.input import RawAttachment, RawSubmissionInput, classify_attachment
from app.reviewers import context_reviewer as ctx_mod

APPLICATION_RTF_MIME = "application/rtf"


def _report(content: bytes, mime_type: str, filename: str) -> RawAttachment:
    return RawAttachment(
        content_bytes=content,
        mime_type=mime_type,
        filename=filename,
        attachment_type="report",
        size_bytes=len(content),
    )


# ── Gate 1 must accept the IANA-registered application/rtf spelling, not just text/rtf ──

def test_gate1_accepts_application_rtf_mime():
    """Issue #186: a `.rtf` file uploaded with the `application/rtf` MIME
    type (the spelling macOS/Linux browsers commonly send) must pass Gate 1
    structural validation, just like `text/rtf` already does — PRD 2 accepts
    the .rtf *format*, not one specific MIME spelling of it."""
    inp = RawSubmissionInput(
        attachments=[_report(b"some rtf bytes", APPLICATION_RTF_MIME, "analysis.rtf")]
    )
    ok, rejection_type, message = _gate1_validate(inp)
    assert ok, (
        f"Gate 1 rejected an application/rtf upload (rejection_type={rejection_type!r}, "
        f"message={message!r}) — PRD 2 lists .rtf as an accepted report format regardless "
        f"of which standard MIME spelling the browser sent"
    )


def test_classify_attachment_marks_application_rtf_as_accepted():
    """`classify_attachment` drives `submission_attachments.validation_status`
    (PRD 9); it must stay truthful once application/rtf is meant to be
    accepted, not report `rejected_type` for a format PRD 2 accepts."""
    status = classify_attachment(
        RawAttachment(
            content_bytes=b"some rtf bytes",
            mime_type=APPLICATION_RTF_MIME,
            filename="analysis.rtf",
            attachment_type="report",
            size_bytes=14,
        ),
        position=0,
    )
    assert status == "accepted", (
        f"classify_attachment returned {status!r} for an application/rtf attachment — "
        f"issue #186's exact discrepancy: the MIME alias browsers commonly use for "
        f".rtf classifies as rejected_type instead of accepted"
    )


# ── Honest gating: an application/rtf attachment accepted at Gate 1 must not
#    silently vanish downstream — its text must actually reach the reviewer ──

def _fake_client(payload: dict) -> SimpleNamespace:
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))],
        stop_reason="end_turn",
        usage=SimpleNamespace(input_tokens=10, output_tokens=20),
    )
    return SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))


def _sent_texts(fake_client: SimpleNamespace) -> list[str]:
    call = fake_client.messages.create.call_args
    content = call.kwargs["messages"][0]["content"]
    return [b["text"] for b in content if b.get("type") == "text"]


@pytest.mark.asyncio
async def test_application_rtf_attachment_extracted_text_reaches_the_reviewer():
    """PRD 2 'Honest gating': a format Gate 1 accepts must never silently
    vanish downstream. An application/rtf attachment must be routed into the
    same RTF-decoding branch as text/rtf (app/reviewers/context_reviewer.py)
    rather than falling through to the plain-text/no-match branches, which
    would either mangle the RTF markup into the reviewer's input or drop the
    attachment into the '(empty submission)' sentinel."""
    rtf = (
        r"{\rtf1\ansi\deff0 {\fonttbl{\f0 Times New Roman;}}"
        r"\f0\fs24 Signups grew \b 9%\b0  after the onboarding redesign.\par}"
    )
    content = rtf.encode("utf-8")
    inp = RawSubmissionInput(
        attachments=[_report(content, APPLICATION_RTF_MIME, "analysis.rtf")]
    )
    fake_client = _fake_client({
        "decision": "accept",
        "analysis_domain": "product analytics",
        "analysis_type": "descriptive summary",
        "reasoning_summary": "accepted: application/rtf analysis with a stated claim",
    })

    with patch.object(ctx_mod, "build_anthropic_client", lambda: fake_client):
        reviewer = ctx_mod.ContextReviewer()
        await reviewer.review(inp)

    combined = "\n".join(_sent_texts(fake_client))
    assert combined != "(empty submission)"
    assert "Signups grew 9% after the onboarding redesign." in combined
    assert "\\" not in combined
    for control_word in ("rtf1", "ansi", "fonttbl", "par", "\\b0"):
        assert control_word not in combined
