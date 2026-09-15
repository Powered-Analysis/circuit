"""
Async dispatcher — the core of Phase 1.

Orchestrates the three-phase review lifecycle per PRD 4:
  Phase 1 — context reviewer (gate + one-time extraction)
  Phase 2 — parallel fan-out to 7 critique reviewers
  Phase 3 — aggregation, report assembly, chat handoff

Yields SSE events (Stream A) as reviewers complete.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

import asyncpg

from app.config import settings
from app.db.repos.context_log import write_context_log
from app.db.repos.critique_log import create_critique_log, fail_critique_log, finalize_critique_log, log_rate_limited
from app.db.repos.prompts import upsert_prompt
from app.db.repos.rate_limits import check_and_increment, get_status, release_increment
from app.db.repos.reviewer_log import write_reviewer_log
from app.db.repos.submission_attachments import record_attachment
from app.db.repos.submissions import create_submission, mark_gate1_rejected
from app.dispatcher.aggregator import assemble_report
from app.dispatcher.session_store import SessionState, session_store
from app.models.input import (
    MAX_ATTACHMENTS,
    MAX_FIGURE_SIZE_BYTES,
    MAX_FILE_SIZE_BYTES,
    MAX_PASTED_TEXT_CHARS,
    ACCEPTED_FIGURE_MIME_TYPES,
    ACCEPTED_REPORT_MIME_TYPES,
    RawAttachment,
    RawSubmissionInput,
    classify_attachment,
)
from app.models.output import (
    ContextReviewerResult,
    ContextStatus,
    CritiqueFigure,
    CritiqueReviewerInput,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
)
from app.notifier import notifier
from app.report_html import render_report_html
from app.reviewers import build_reviewer_registry
from app.reviewers.context_reviewer import ContextReviewer
from app.storage import upload_attachment, upload_report_html
from app.version import APP_VERSION

logger = logging.getLogger(__name__)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _register_reviewer_prompts(pool: asyncpg.Pool, reviewers) -> None:
    """Best-effort: record each reviewer's assembled prompt in the content-addressed
    `prompts` registry (PRD 9 / PRD 7) so prompt_hash on reviewer_log/context_log
    dereferences to recoverable text. Upsert-on-first-sight; a registry write must
    never break report delivery — same best-effort rationale as report-HTML persistence."""
    try:
        for reviewer in reviewers:
            await upsert_prompt(pool, reviewer.prompt_provenance())
    except Exception as exc:
        logger.warning("prompts registry upsert failed: %s", exc)


# DjVu and similar scanned-document formats carry an image/* MIME but are
# documents — PRD 2 lists .djvu among formats to convert to PDF/.docx, not an
# image to convert to PNG/JPEG. Keep them out of the image-copy branch below.
_DOCUMENT_IMAGE_MIME_TYPES = {"image/vnd.djvu"}


def _unsupported_type_rejection(att: RawAttachment) -> tuple[str, str]:
    """Per-type Gate 1 rejection copy (PRD 2 §Input Types): an honest, actionable
    conversion suggestion tailored to what the file is. The rejection *type* stays
    `unsupported_file_type` for every unsupported format — only the message varies —
    so downstream consumers keyed on the code (the frontend's GATE1_ERROR_CODES) are
    unaffected."""
    name = att.filename
    if att.mime_type == "application/msword":
        return ("unsupported_file_type", f"'{name}' is a legacy .doc file — save as .docx or PDF and re-upload.")
    if att.mime_type.startswith("image/") and att.mime_type not in _DOCUMENT_IMAGE_MIME_TYPES:
        return ("unsupported_file_type", f"'{name}' is an unsupported image format — convert to PNG or JPEG and re-upload.")
    return ("unsupported_file_type", f"'{name}' is an unsupported file type — convert to PDF or .docx and re-upload.")


def _gate1_validate(inp: RawSubmissionInput) -> tuple[bool, str, str]:
    """Returns (ok, rejection_type, rejection_message)."""
    if inp.pasted_text and len(inp.pasted_text) > MAX_PASTED_TEXT_CHARS:
        return False, "text_too_long", f"Pasted text exceeds {MAX_PASTED_TEXT_CHARS:,} characters."
    if not inp.pasted_text and not inp.attachments:
        return False, "empty_submission", "Please paste analysis text or upload a file."
    if len(inp.attachments) > MAX_ATTACHMENTS:
        return False, "too_many_attachments", f"Maximum {MAX_ATTACHMENTS} files per submission."
    # PRD 2 Edge Cases: "Mixed pass/fail attachments ... entire submission is
    # rejected with per-attachment feedback" — collect every failing
    # attachment's reason instead of short-circuiting on the first, so a
    # submission with several bad files names all of them in one message.
    failures: list[tuple[str, str]] = []
    for att in inp.attachments:
        if att.size_bytes > MAX_FILE_SIZE_BYTES:
            failures.append(("file_too_large", f"'{att.filename}' exceeds the 10 MB file size limit."))
        elif att.mime_type in ACCEPTED_FIGURE_MIME_TYPES:
            if att.size_bytes > MAX_FIGURE_SIZE_BYTES:
                failures.append((
                    "figure_too_large",
                    f"'{att.filename}' is too large — figures must be under 4 MB so we can "
                    f"send them to the reviewer. Try exporting it at a lower resolution.",
                ))
        elif att.mime_type not in ACCEPTED_REPORT_MIME_TYPES:
            failures.append(_unsupported_type_rejection(att))
    if not failures:
        return True, "", ""
    if len(failures) == 1:
        rejection_type, message = failures[0]
        return False, rejection_type, message
    combined_message = " ".join(message for _, message in failures)
    return False, "invalid_attachments", combined_message


async def _persist_attachments(pool: asyncpg.Pool, inp: RawSubmissionInput, gate1_ok: bool) -> None:
    """Writes a submission_attachments row per file, uploading to Storage only for
    accepted attachments on a validated submission (PRD 9) — a rejected submission
    the user will re-submit shouldn't have its files stored.

    `position` is the 0-based index of the file in submission (multipart request)
    order, and this loop is sequential — so which files count as "accepted" is
    fully deterministic, not a race. classify_attachment marks everything at
    position >= MAX_ATTACHMENTS as rejected_count, so in a 6-file submission the
    accepted five are always positions 0–4 (the first five in request order) and
    the sixth (position 5) is rejected_count.
    """
    for position, att in enumerate(inp.attachments):
        status = classify_attachment(att, position)
        storage_url = None
        if gate1_ok and status == "accepted":
            storage_url = await upload_attachment(
                request_id=inp.request_id,
                position=position,
                filename=att.filename,
                content=att.content_bytes,
                mime_type=att.mime_type,
            )
        await record_attachment(
            pool,
            request_id=inp.request_id,
            attachment_type=att.attachment_type,
            storage_url=storage_url,
            original_filename=att.filename,
            mime_type=att.mime_type,
            size_bytes=att.size_bytes,
            position=position,
            validation_status=status,
        )


# Statuses that trigger an immediate single retry (PRD 4). Timeout is retried
# once too — handled via the asyncio.TimeoutError except-branches below rather
# than this status set — so worst case is 2x reviewer_timeout_seconds per
# category, which is fine since reviewers run in parallel: the critical path
# is the slowest category, not the sum.
#
# The retry after a *timeout* runs at settings.reviewer_fallback_effort rather
# than repeating the identical call: on the 2026-09-14 staging run every
# timed-out lane also timed out on its identical retry (issue #253), whereas a
# cheaper pass returns a thinner lane instead of an unavailable one. The
# api_error/schema_error retry keeps the normal effort — those failures are
# transient, not slow.
_RETRYABLE_STATUSES = {ReviewerStatus.api_error, ReviewerStatus.schema_error}

# Terminal (non-retriable-again) failure statuses a reviewer can end on after
# retries are exhausted — used in Phase 3 to separate healthy results from
# ones PRD 11 needs to alert on.
_TERMINAL_REVIEWER_STATUSES = {ReviewerStatus.timeout, ReviewerStatus.api_error, ReviewerStatus.schema_error}


async def _attempt(
    reviewer,
    inp: CritiqueReviewerInput,
    timeout_s: int,
    effort: str | None = None,
) -> tuple[ReviewerResult | None, str | None]:
    """
    One attempt at calling a reviewer.
    Returns (result, None) when the reviewer returns a non-retriable status.
    Returns (result, error_detail) for api_error / schema_error (retriable) —
    the failed ReviewerResult is preserved (not discarded) so a caller that
    exhausts retries can still read its actual `.status` (PRD 4).
    Raises asyncio.TimeoutError — caller decides terminal handling.
    `effort` is passed through only when set (the post-timeout fallback), so a
    reviewer that never takes the keyword still works for normal attempts.
    """
    try:
        call = reviewer.review(inp) if effort is None else reviewer.review(inp, effort=effort)
        result = await asyncio.wait_for(call, timeout=timeout_s)
    except asyncio.TimeoutError:
        raise
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"

    if result.status in _RETRYABLE_STATUSES:
        return result, result.error_detail or result.status.value
    return result, None


async def _run_reviewer_with_timeout(
    category: ReviewerCategory,
    reviewer,
    inp: CritiqueReviewerInput,
    timeout_s: int,
) -> ReviewerResult:
    from datetime import datetime
    started = datetime.now(timezone.utc)

    # ── Attempt 1 ────────────────────────────────────────────────────────────
    # A first-attempt timeout is retried once, like any other failure (PRD 4) —
    # fall through to attempt 2 instead of returning here.
    timed_out_first = False
    try:
        result, initial_error = await _attempt(reviewer, inp, timeout_s)
    except asyncio.TimeoutError:
        result, initial_error = None, f"Timed out after {timeout_s}s"
        timed_out_first = True

    if initial_error is None:
        return result  # Clean first-attempt success

    # ── Attempt 2 (single immediate retry) ───────────────────────────────────
    # After a timeout the retry runs at the fallback effort (see the note on
    # _RETRYABLE_STATUSES); after api_error/schema_error it repeats the call.
    retry_effort = settings.reviewer_fallback_effort if timed_out_first else None
    retry_note = f" (fallback effort={retry_effort})" if timed_out_first else ""
    try:
        result, second_error = await _attempt(reviewer, inp, timeout_s, effort=retry_effort)
    except asyncio.TimeoutError:
        completed = datetime.now(timezone.utc)
        return ReviewerResult(
            category=category,
            status=ReviewerStatus.timeout,
            error_detail=f"Timed out on retry after {timeout_s}s{retry_note}. Initial failure: {initial_error}",
            started_at=started,
            completed_at=completed,
            latency_ms=int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
            reviewer_backend=f"{settings.reviewer_model}-timeout",
            prompt_hash=getattr(reviewer, "prompt_hash", None),
        )

    completed = datetime.now(timezone.utc)

    if second_error is None:
        # Retry succeeded — note initial failure in error_detail per PRD 4. A
        # fallback-effort success is also stamped on reviewer_backend so the
        # reviewer_log row shows the lane ran degraded.
        result.error_detail = f"Succeeded on retry{retry_note}. Initial failure: {initial_error}"
        if timed_out_first:
            result.reviewer_backend = f"{result.reviewer_backend}-fallback-{retry_effort}"
        return result

    # Both attempts failed — terminal. Status reflects the second (final) attempt's
    # actual failure type — timeout/schema_error/api_error — rather than a hardcoded
    # api_error, so reviewer_log preserves the real failure signature (PRD 4 CPO
    # decision 2026-09-13). Falls back to api_error only if attempt 2 raised a raw
    # exception with no ReviewerResult to read a status from.
    return ReviewerResult(
        category=category,
        status=result.status if result is not None else ReviewerStatus.api_error,
        error_detail=f"Failed after retry{retry_note}. Attempt 1: {initial_error}. Attempt 2: {second_error}",
        started_at=started,
        completed_at=completed,
        latency_ms=int((completed - started).total_seconds() * 1000),
        reviewer_backend=settings.reviewer_model,
        prompt_hash=getattr(reviewer, "prompt_hash", None),
    )


# Statuses that trigger an immediate single retry for the context reviewer (PRD 4), mirroring
# _RETRYABLE_STATUSES above.
_CONTEXT_RETRYABLE_STATUSES = {ContextStatus.api_error, ContextStatus.schema_error}


async def _attempt_context(
    reviewer,
    inp: RawSubmissionInput,
    timeout_s: int,
    effort: str | None = None,
) -> tuple[ContextReviewerResult | None, str | None]:
    """
    One attempt at calling the context reviewer.
    Returns (result, None) when the reviewer returns a non-retriable status.
    Returns (result, error_detail) for api_error / schema_error (retriable) —
    the failed ContextReviewerResult is preserved (not discarded) so a caller
    that exhausts retries can still read its actual `.status` (PRD 4).
    Raises asyncio.TimeoutError — caller decides terminal handling.
    `effort` is passed through only when set (the post-timeout fallback).
    """
    try:
        call = reviewer.review(inp) if effort is None else reviewer.review(inp, effort=effort)
        result = await asyncio.wait_for(call, timeout=timeout_s)
    except asyncio.TimeoutError:
        raise
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"

    if result.status in _CONTEXT_RETRYABLE_STATUSES:
        return result, result.error_detail or result.status.value
    return result, None


async def _run_context_reviewer_with_timeout(
    reviewer,
    inp: RawSubmissionInput,
    timeout_s: int,
) -> ContextReviewerResult:
    from datetime import datetime
    started = datetime.now(timezone.utc)

    # ── Attempt 1 ────────────────────────────────────────────────────────────
    # A first-attempt timeout is retried once, like any other failure (PRD 4) —
    # fall through to attempt 2 instead of returning here.
    timed_out_first = False
    try:
        result, initial_error = await _attempt_context(reviewer, inp, timeout_s)
    except asyncio.TimeoutError:
        result, initial_error = None, f"Timed out after {timeout_s}s"
        timed_out_first = True

    if initial_error is None:
        return result  # Clean first-attempt success

    # ── Attempt 2 (single immediate retry) ───────────────────────────────────
    # Same shape as the critique path: reduced effort after a timeout only.
    retry_effort = settings.reviewer_fallback_effort if timed_out_first else None
    retry_note = f" (fallback effort={retry_effort})" if timed_out_first else ""
    try:
        result, second_error = await _attempt_context(reviewer, inp, timeout_s, effort=retry_effort)
    except asyncio.TimeoutError:
        completed = datetime.now(timezone.utc)
        return ContextReviewerResult(
            context_approved=False,
            reasoning_summary="Context review timed out.",
            status=ContextStatus.timeout,
            error_detail=f"Timed out on retry after {timeout_s}s{retry_note}. Initial failure: {initial_error}",
            started_at=started,
            completed_at=completed,
            latency_ms=int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
            reviewer_backend=f"{settings.reviewer_model}-timeout",
            prompt_hash=getattr(reviewer, "prompt_hash", None),
        )

    completed = datetime.now(timezone.utc)

    if second_error is None:
        result.error_detail = f"Succeeded on retry{retry_note}. Initial failure: {initial_error}"
        if timed_out_first:
            result.reviewer_backend = f"{result.reviewer_backend}-fallback-{retry_effort}"
        return result

    # Both attempts failed — terminal. Status reflects the second (final) attempt's
    # actual failure type — timeout/schema_error/api_error — rather than a hardcoded
    # api_error, so context_log preserves the real failure signature (PRD 4 CPO
    # decision 2026-09-13). Falls back to api_error only if attempt 2 raised a raw
    # exception with no ContextReviewerResult to read a status from.
    return ContextReviewerResult(
        context_approved=False,
        reasoning_summary="Context review failed after retry.",
        status=result.status if result is not None else ContextStatus.api_error,
        error_detail=f"Failed after retry{retry_note}. Attempt 1: {initial_error}. Attempt 2: {second_error}",
        started_at=started,
        completed_at=completed,
        latency_ms=int((completed - started).total_seconds() * 1000),
        reviewer_backend=settings.reviewer_model,
        prompt_hash=getattr(reviewer, "prompt_hash", None),
    )


async def dispatch(
    inp: RawSubmissionInput,
    pool: asyncpg.Pool,
):
    """
    Async generator — yields SSE strings (Stream A).
    The FastAPI route wraps this in a StreamingResponse.
    """
    wall_start = time.monotonic()
    session_id = str(inp.request_id)

    # ── Gate 1 ────────────────────────────────────────────────────────────────
    ok, rejection_type, rejection_message = _gate1_validate(inp)
    await create_submission(pool, inp, validated=ok, app_version=APP_VERSION)
    await _persist_attachments(pool, inp, gate1_ok=ok)

    if not ok:
        await mark_gate1_rejected(pool, inp.request_id, rejection_type, rejection_message)
        yield _sse("error", {"code": rejection_type, "message": rejection_message})
        return

    # ── Rate limit gate (PRD 8) ──────────────────────────────────────────────
    # inp.user_id is None for the PRD 7 in-process eval-harness path — harness
    # runs carry no authenticated Supabase user, and there's no user to key a
    # per-user cap on, so PRD 8 states rate limiting is skipped for it.
    reserved_user_id: UUID | None = None
    reserved_day: date | None = None
    if inp.user_id is not None:
        status = await check_and_increment(pool, inp.user_id)
        if status is None:
            await log_rate_limited(pool, inp.request_id)
            status = await get_status(pool, inp.user_id)
            now = datetime.now(timezone.utc)
            time_remaining = max(timedelta(0), status.resets_at - now)
            total_minutes = int(time_remaining.total_seconds()) // 60
            hours, minutes = divmod(total_minutes, 60)
            yield _sse("error", {
                "code": "rate_limited",
                "message": (
                    f"You've reached your daily limit of {status.limit} critiques. "
                    f"Your limit resets at midnight UTC (in {hours}h {minutes}m)."
                ),
                "limit": status.limit,
                "used": status.used,
                "remaining": status.remaining,
                "resets_at": status.resets_at.isoformat(),
            })
            return
        # Remember the reserved slot so a server-side failure below can
        # release it (issue #266) — a content rejection or delivered report
        # keeps the charge, only a server-side failure refunds it.
        reserved_user_id = inp.user_id
        reserved_day = status.last_reset

    async def _refund_reservation() -> None:
        """Best-effort release of the reserved daily-cap slot (issue #266): when a
        reserved submission fails server-side and never delivers a report, return
        the slot so a bad server window doesn't consume the user's daily critique.
        Best-effort like this module's other post-reservation DB writes — a failed
        refund leaves the pre-existing charge in place (no worse than before this
        fix) rather than masking the underlying failure or breaking delivery."""
        nonlocal reserved_user_id
        if reserved_user_id is None:
            return
        try:
            await release_increment(pool, reserved_user_id, reserved_day)
        except Exception as exc:
            logger.warning("rate-limit slot refund failed (request_id=%s): %s", inp.request_id, exc)
        reserved_user_id = None

    # A reserved submission that fails server-side before delivering a report
    # releases its slot (issue #266) — a delivered content rejection
    # (context_rejected) and a successful report keep the charge. A client
    # disconnect (GeneratorExit / task cancellation, a BaseException) is
    # deliberately NOT caught here and does not refund.
    try:
        # ── Phase 1 — context reviewer ────────────────────────────────────────────
        context_reviewer = ContextReviewer()
        await _register_reviewer_prompts(pool, [context_reviewer])
        context_result: ContextReviewerResult = await _run_context_reviewer_with_timeout(
            context_reviewer, inp, settings.reviewer_timeout_seconds
        )
        # Best-effort: context_log is a write-only audit record (PRD 4a/9, no
        # downstream read path) — a write failure (e.g. schema drift, issue #249)
        # must never break report delivery, same rationale as the prompts-registry
        # and report-HTML persistence above/below.
        try:
            await write_context_log(pool, context_result, inp.request_id)
        except Exception as exc:
            logger.warning("context_log write failed (request_id=%s): %s", inp.request_id, exc)

        if context_result.status != ContextStatus.success:
            if context_result.status != ContextStatus.extraction_error:
                # A corrupt/unreadable attachment is user-supplied bad input, not a system
                # failure to alert on (PRD 11) — skip the operator page for extraction_error.
                logger.warning(
                    "context reviewer failed (request_id=%s, status=%s, latency_ms=%s): %s",
                    inp.request_id, context_result.status.value, context_result.latency_ms, context_result.error_detail,
                )
                notifier.context_failed(inp.request_id, context_result)  # PRD 11 — submission-fatal: context reviewer failed to run
                # Genuine server-side context failure (timeout/api_error/schema_error) —
                # release the reserved slot. extraction_error is the user's own
                # corrupt/unreadable file, treated as bad user input like a content
                # rejection, so it's excluded and keeps the charge.
                await _refund_reservation()
            # Execution failure (timeout/api_error/schema_error/extraction_error), not a content
            # rejection — the `error` event is the SSE contract's distinct non-rejection failure channel.
            yield _sse("error", {
                "code": "context_review_failed",
                "message": "Circuit couldn't complete the review of your submission. Please try again in a moment.",
            })
            return

        yield _sse("progress", {
            "step": 1,
            "total": 8,
            "phase": "context",
            "category": None,
            "status": "complete" if context_result.context_approved else "failed",
        })

        if not context_result.context_approved:
            # A content rejection is a delivered determination, not a server
            # failure — it keeps the charge (no refund).
            yield _sse("context_rejected", {
                "rejection_type": context_result.rejection_type.value if context_result.rejection_type else "other",
                "message": context_result.rejection_message or "Submission rejected by context reviewer.",
            })
            return

        # ── Phase 2 — critique fan-out ────────────────────────────────────────────
        # position is the global index over ALL attachments (matches submission_attachments.position);
        # Gate 1's MAX_ATTACHMENTS cap already bounds how many figures can reach here.
        figures = [
            CritiqueFigure(
                content_bytes=att.content_bytes,
                mime_type=att.mime_type,
                position=position,
                filename=att.filename,
            )
            for position, att in enumerate(inp.attachments)
            if att.attachment_type == "figure"
        ]

        critique_input = CritiqueReviewerInput(
            request_id=inp.request_id,
            pasted_text=inp.pasted_text,
            extracted_text=context_result.extracted_text,
            figures=figures,
            analysis_domain=context_result.analysis_domain or "",
            analysis_type=context_result.analysis_type or "",
            extracted_context=context_result.extracted_context or {},
        )

        await create_critique_log(pool, inp.request_id)

        reviewers = build_reviewer_registry()
        await _register_reviewer_prompts(pool, reviewers.values())
        latency_ms_token: int | None = None
        reviewer_results: dict[ReviewerCategory, ReviewerResult] = {}

        async def _run_and_persist(category: ReviewerCategory, reviewer):
            result = await _run_reviewer_with_timeout(
                category, reviewer, critique_input, settings.reviewer_timeout_seconds
            )
            if result.status in _TERMINAL_REVIEWER_STATUSES:
                logger.warning(
                    "reviewer failed (request_id=%s, category=%s, status=%s, latency_ms=%s): %s",
                    inp.request_id, category.value, result.status.value, result.latency_ms, result.error_detail,
                )
            # Best-effort, same rationale as the context_log write above: a
            # reviewer_log write failure must not take down the whole review when
            # the reviewer itself already produced a usable result (PRD 4's "the
            # review only fails if all reviewers fail" only holds if a logging
            # hiccup can't masquerade as a reviewer failure).
            try:
                await write_reviewer_log(pool, result, inp.request_id)
            except Exception as exc:
                logger.warning("reviewer_log write failed (request_id=%s, category=%s): %s", inp.request_id, category.value, exc)
            return category, result

        tasks = [
            asyncio.create_task(_run_and_persist(cat, rev))
            for cat, rev in reviewers.items()
        ]

        step = 2
        for coro in asyncio.as_completed(tasks):
            category, result = await coro
            reviewer_results[category] = result
            if latency_ms_token is None:
                latency_ms_token = int((time.monotonic() - wall_start) * 1000)
            yield _sse("progress", {
                "step": step,
                "total": 8,
                "phase": "critique",
                "category": category.value,
                "status": result.status.value,
            })
            step += 1

        # ── Phase 3 — aggregation, chat handoff ───────────────────────────────────
        successful = [r for r in reviewer_results.values() if r.status not in _TERMINAL_REVIEWER_STATUSES]
        failed = {cat: r for cat, r in reviewer_results.items() if r.status in _TERMINAL_REVIEWER_STATUSES}
        if not successful:
            notifier.all_reviewers_failed(inp.request_id, failed)  # PRD 11 — submission-fatal: every critique reviewer failed
            await fail_critique_log(pool, inp.request_id)
            await _refund_reservation()
            yield _sse("review_failed", {
                "message": "All reviewers failed or timed out. Please try again in a moment."
            })
            return

        for cat, r in failed.items():
            notifier.reviewer_failed(inp.request_id, cat, r)  # PRD 11 — single-reviewer failure, normal-priority (report still shipped for the rest)

        report = assemble_report(
            inp.request_id, session_id, reviewer_results, review_notices=context_result.review_notices
        )
        latency_ms_total = int((time.monotonic() - wall_start) * 1000)

        logger.info(
            "review complete (request_id=%s, verdict=%s, categories_completed=%s, categories_unavailable=%s, latency_ms=%s)",
            inp.request_id, report.verdict.value, len(successful), len(failed), latency_ms_total,
        )

        await finalize_critique_log(pool, report, latency_ms_token or 0, latency_ms_total)

        # Best-effort report HTML persistence (PRD 9b / XC-10) — a rendering bug or
        # Storage failure must never break report delivery over SSE, since the report
        # itself is already fully assembled in memory at this point.
        try:
            report_html = render_report_html(report)
            await upload_report_html(inp.request_id, report_html)
        except Exception as exc:
            logger.warning("Report HTML render/upload failed (request_id=%s): %s", inp.request_id, exc)

        # Store in-memory session for Phase 3 chat
        state = SessionState(
            session_id=session_id,
            request_id=inp.request_id,
            user_id=inp.user_id,
            context_result=context_result,
            reviewer_results=reviewer_results,
            report=report,
        )
        session_store.put(state)

        yield _sse("report", {
            "session_id": session_id,
            "request_id": str(inp.request_id),
            "verdict": report.verdict.value,
            "finding_count": report.finding_count,
            "highest_severity": report.highest_severity.value if report.highest_severity else None,
            "unavailable_categories": [u.model_dump() for u in report.unavailable_categories],
            "inconclusive_categories": [c.value for c in report.inconclusive_categories],
            "review_notices": [n.value for n in report.review_notices],
            "report": {
                "findings": [f.model_dump() for f in report.findings],
                "findings_by_category": {
                    cat: [f.model_dump() for f in findings]
                    for cat, findings in report.findings_by_category.items()
                }
            },
            "permalink": report.permalink,
            "disclaimer": report.disclaimer,
        })
    except Exception:
        await _refund_reservation()
        raise
