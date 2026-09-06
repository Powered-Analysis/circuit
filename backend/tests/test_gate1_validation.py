"""
Gate 1 structural validation (PRD 2) — falsifying tests written from the spec,
independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd2_input_handling_validation.md
  - "Input Constraints" (P0): min 1 char text-or-attachment; max 50,000 chars
    pasted text; 10 MB per-file cap; 5-attachment count cap; hard reject raw
    data files (CSV/Excel/JSON), unsupported extensions, blank submissions.
  - "Analysis report" (post pm/2026-09-03 ratification, per Nicky's #35
    ruling and issue #46): accepted formats are exactly PDF, .docx, .rtf,
    .txt/.text, and markdown/lightweight markup arriving as text/*. All other
    document formats (.odt, .pages, .wpd, .xps, .djvu, .tex, and the long
    tail) are rejected at Gate 1 with an honest conversion message rather
    than accepted and left to fail downstream — see #75 (blocked cycle
    issue) for narrowing `ACCEPTED_REPORT_MIME_TYPES` to match and for the
    specific per-format rejection copy.
  - "Edge Cases": "Mixed pass/fail attachments (e.g., valid text + oversized
    figure) — entire submission is rejected with per-attachment feedback."
    (Issue #93, closed by PR #96: `_gate1_validate` now collects a reason per
    failing attachment instead of short-circuiting on the first.)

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


# ── Long-tail report extensions PRD 2 explicitly excludes (post pm/2026-09-03
#    ratification) ────────────────────────────────────────────────────────────
# RESOLVED, not a discrepancy: this test previously asserted these extensions
# should be *accepted*, tracking PRD 2's pre-ratification extension list.
# Nicky's #35 ruling (2026-09-03) closed #46 (opened from a review comment on
# this same PR) by ratifying a narrower "Analysis report" list into PRD 2 —
# these formats are now spec'd as *rejected* at Gate 1 with an honest
# conversion message, not accepted and left to fail downstream. `_gate1_validate`
# already rejects them (as `unsupported_file_type`), so this direction of the
# assertion now holds. The remaining gap — a specific per-format message
# ("convert to PDF or .docx") instead of the current generic "unsupported file
# type" — is #75's scope (open, blocked on the PRD PR that already merged;
# not yet implemented), so it isn't asserted here.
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
def test_long_tail_report_extensions_are_rejected(mime_type, filename):
    inp = RawSubmissionInput(attachments=[_attachment(mime_type=mime_type, filename=filename)])
    ok, rejection_type, _ = _gate1_validate(inp)
    assert not ok, (
        f"Amended PRD 2 excludes {filename!r} from the ratified analysis-report "
        f"list, but Gate 1 accepted it"
    )
    assert rejection_type == "unsupported_file_type"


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


# RESOLVED, not a discrepancy: this test previously failed against main because
# `_gate1_validate` stopped at the first failing attachment (issue #93). PR #96
# fixed it to collect a reason per failing attachment. Do not weaken this to
# accept a single-attachment message.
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


def test_three_way_mixed_failure_names_every_bad_attachment():
    """Falsify against a short-circuit that only fixed the two-failure case: PRD 2's
    'per-attachment feedback' promise doesn't cap out at two failing attachments."""
    inp = RawSubmissionInput(
        pasted_text="valid analysis text",
        attachments=[
            _attachment(filename="oversized.png", size_bytes=MAX_FILE_SIZE_BYTES + 1),
            _attachment(filename="badtype.exe", mime_type="application/x-msdownload"),
            _attachment(filename="also_bad.zip", mime_type="application/zip"),
        ],
    )
    ok, _, message = _gate1_validate(inp)
    assert not ok
    assert "oversized.png" in message
    assert "badtype.exe" in message
    assert "also_bad.zip" in message


def test_single_failing_attachment_among_valid_ones_keeps_specific_rejection_type():
    """A submission with exactly one failing attachment (among otherwise-valid ones)
    is still just that one failure — collecting per-attachment feedback for the
    multi-failure case must not blur a single, unambiguous failure reason into a
    generic bucket."""
    inp = RawSubmissionInput(
        pasted_text="valid analysis text",
        attachments=[
            _attachment(filename="good.pdf", size_bytes=1024),
            _attachment(filename="oversized.png", size_bytes=MAX_FILE_SIZE_BYTES + 1),
        ],
    )
    ok, rejection_type, message = _gate1_validate(inp)
    assert not ok
    assert rejection_type == "file_too_large"
    assert "oversized.png" in message
