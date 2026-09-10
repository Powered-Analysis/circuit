"""Dev alerting via a Slack incoming webhook (PRD 11).

A thin, best-effort, in-process notifier the dispatcher (PRD 4) and chat agent
(PRD 4b) call the moment they log a terminal failure. It classifies severity
(single-reviewer / submission-fatal / systemic), throttles normal-priority
alerts, and pushes to Slack. It adds no schema, no retry/timeout logic for the
reviewers themselves (that's PRD 4's job), and no user-facing UX — its only
"user" is the operator's phone.

Mirrors app/storage.py's pattern (external HTTP via httpx, config-gated no-op,
never raise into the caller, log on failure) and app/dispatcher/session_store.py's
module-level-singleton pattern.
"""
from __future__ import annotations

import asyncio
import functools
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx

from app.config import settings
from app.models.output import ContextReviewerResult, ReviewerCategory, ReviewerResult

logger = logging.getLogger(__name__)


def _never_raises(method):
    """Wraps a public notifier entry point so nothing it does — building the
    event, classifying, scheduling delivery — can ever propagate into the
    caller. PRD 11 Notification Emission: a notifier failure "must never
    propagate into the review flow or affect the user's report." The guard is
    the outermost layer of every public method, not just the dispatch core, so
    even event construction is covered."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except Exception:
            logger.exception("Notifier entry %s failed; alert dropped.", method.__name__)
    return wrapper


# ── Failure event ──────────────────────────────────────────────────────────

@dataclass(frozen=True)
class FailureEvent:
    request_id: UUID
    surface: str
    status: str
    error_detail: str | None
    attempt_count: int
    reviewer_backend: str | None
    submission_fatal: bool = False
    all_api_error: bool = False
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


# Defense-in-depth filter (PRD 11 Failure Detection & Classification / Edge Cases):
# the dispatcher only ever calls the notifier at genuine failure points, but a
# regression that ever paged on a healthy outcome (no_findings, inconclusive, a
# correct context rejection) would erode trust in every alert — PRD 11 calls that
# a release blocker. This is belt-and-suspenders, not the primary filter.
_ALERTABLE_STATUSES = {"timeout", "schema_error", "api_error", "failed", "error"}

# Systemic-pattern thresholds (PRD 11 Severity Tiers). v1 starting values,
# calibrated against real failure rates once live.
_SYSTEMIC_CATEGORY_SUBMISSIONS = 3
# A count-based proxy for PRD 11's "cross-reviewer error rate crosses a
# threshold". Honest limitation: this failure-only hook never observes the
# success denominator, so v1 approximates the rate line with a raw windowed
# failure count across all surfaces; a true rate would need PRD 4 to also feed
# successes — deferred past v1.
_SYSTEMIC_TOTAL_FAILURES = 10


def _window_label(seconds: int) -> str:
    """Human-readable throttle window for alert copy — "5 min" for the 300s
    default, "45 sec" for a sub-minute window (used by tests/load-test tuning)."""
    return f"{seconds // 60} min" if seconds >= 60 else f"{seconds} sec"


def _surface_label(surface: str) -> str:
    if surface == "context_reviewer":
        return "context reviewer"
    if surface == "chat_agent":
        return "chat agent"
    if surface == "all_reviewers":
        return "all critique reviewers"
    return f"{surface} reviewer"


# ── Throttle state ────────────────────────────────────────────────────────

@dataclass
class _Window:
    expires_at: datetime
    suppressed: int = 0


class Notifier:
    def __init__(
        self,
        *,
        webhook_url: str | None = None,
        muted: bool | None = None,
        window_seconds: int | None = None,
    ) -> None:
        self._webhook_url = webhook_url if webhook_url is not None else settings.slack_webhook_url
        self._muted = muted if muted is not None else settings.alerts_muted
        self._window_seconds = (
            window_seconds if window_seconds is not None else settings.alert_throttle_window_seconds
        )

        # Normal-priority dedup windows, keyed by (surface, status).
        self._windows: dict[tuple[str, str], _Window] = {}
        # Rolling record of (surface, request_id, occurred_at) for systemic detection.
        self._failures: list[tuple[str, UUID, datetime]] = []
        # Latch per systemic signature ("category:<surface>" or "volume") so a
        # sustained outage flags the pattern once per window, not repeatedly.
        self._systemic_last: dict[str, datetime] = {}
        # Retains references to fire-and-forget delivery tasks so they aren't GC'd mid-flight.
        self._tasks: set[asyncio.Task] = set()

    # ── Public convenience methods (called by the dispatcher / chat agent) ──

    @_never_raises
    def reviewer_failed(
        self, request_id: UUID, category: ReviewerCategory, result: ReviewerResult
    ) -> None:
        """A single critique category exhausted retries; the report still ships
        for the rest (`partial_failure`). Normal-priority, subject to throttling."""
        self.notify(FailureEvent(
            request_id=request_id,
            surface=category.value,
            status=result.status.value,
            error_detail=result.error_detail,
            # PRD 4 fixes one retry on a terminal failure -> always exactly 2 attempts.
            attempt_count=2,
            reviewer_backend=result.reviewer_backend,
            submission_fatal=False,
        ))

    @_never_raises
    def context_failed(self, request_id: UUID, result: ContextReviewerResult) -> None:
        """The context reviewer itself failed to run (distinct from a correct
        rejection). No review is possible — submission-fatal, always delivered."""
        self.notify(FailureEvent(
            request_id=request_id,
            surface="context_reviewer",
            status=result.status.value,
            error_detail=result.error_detail,
            attempt_count=2,
            reviewer_backend=result.reviewer_backend,
            submission_fatal=True,
        ))

    @_never_raises
    def all_reviewers_failed(
        self, request_id: UUID, failed_results: dict[ReviewerCategory, ReviewerResult]
    ) -> None:
        """Every critique reviewer failed on one submission (`critique_log.status
        = failed`); no report was delivered. Submission-fatal, always delivered.
        `all_api_error` flags the credential/model-version signature — the
        highest-value alert."""
        all_api_error = all(r.status.value == "api_error" for r in failed_results.values())
        summary = ", ".join(f"{cat.value}={r.status.value}" for cat, r in failed_results.items())
        reviewer_backend = next((r.reviewer_backend for r in failed_results.values()), None)
        self.notify(FailureEvent(
            request_id=request_id,
            surface="all_reviewers",
            status="failed",
            error_detail=f"{len(failed_results)} reviewers failed: {summary}",
            attempt_count=2,
            reviewer_backend=reviewer_backend,
            submission_fatal=True,
            all_api_error=all_api_error,
        ))

    @_never_raises
    def chat_failed(self, request_id: UUID, error_detail: str) -> None:
        """A chat-agent turn failed (PRD 4b is in-scope for PRD 11). Chat has no
        retry, so this is a single attempt. Normal-priority, subject to throttling."""
        self.notify(FailureEvent(
            request_id=request_id,
            surface="chat_agent",
            status="error",
            error_detail=error_detail,
            attempt_count=1,
            reviewer_backend=settings.chat_model,
            submission_fatal=False,
        ))

    # ── Core dispatch ─────────────────────────────────────────────────────

    @_never_raises
    def notify(self, event: FailureEvent) -> None:
        """Synchronous, fire-and-forget. Never raises (see `_never_raises`) — an
        alerting bug must never surface in the review flow (PRD 11 Notification
        Emission)."""
        if not self._webhook_url or self._muted:
            return
        if event.status not in _ALERTABLE_STATUSES:
            return

        self._record(event)

        if event.submission_fatal:
            tier = "SYSTEMIC (credential/model-version)" if event.all_api_error else "SUBMISSION-FATAL"
            self._schedule(self._deliver(self._build_alert(event, tier)))
            return

        key = (event.surface, event.status)
        if self._open_window(key, event.occurred_at):
            self._schedule(self._deliver(self._build_alert(event, "NORMAL")))
            self._schedule(self._flush_after(key))

        reason = self._systemic_reason(event.surface)
        if reason and self._latch_systemic(reason, event.occurred_at):
            self._schedule(self._deliver(self._build_systemic_alert(event, reason)))

    # ── Throttle / dedup (Channel 1) ──────────────────────────────────────

    def _record(self, event: FailureEvent) -> None:
        self._failures.append((event.surface, event.request_id, event.occurred_at))
        cutoff = event.occurred_at - timedelta(seconds=self._window_seconds)
        self._failures = [f for f in self._failures if f[2] >= cutoff]

    def _open_window(self, key: tuple[str, str], now: datetime) -> bool:
        """Opens a fresh dedup window for `key` if none is live, else records a
        suppression. Returns True iff this call should alert immediately."""
        window = self._windows.get(key)
        if window is not None and window.expires_at > now:
            window.suppressed += 1
            return False
        self._windows[key] = _Window(expires_at=now + timedelta(seconds=self._window_seconds))
        return True

    async def _flush_after(self, key: tuple[str, str]) -> None:
        await asyncio.sleep(self._window_seconds)
        window = self._windows.pop(key, None)
        if window and window.suppressed > 0:
            surface, status = key
            text = (
                f"*[Circuit Alert — follow-up]* {_surface_label(surface)} / {status} failed "
                f"{window.suppressed} more time(s) in the last {_window_label(self._window_seconds)} "
                "(deduplicated)."
            )
            await self._deliver(text)

    # ── Systemic pattern detection (Channel 2) ────────────────────────────

    def _systemic_reason(self, surface: str) -> str | None:
        """Returns the systemic latch key ("category:<surface>" or "volume") if
        the current (already-pruned) failure window matches a systemic pattern,
        else None."""
        distinct_requests = {req_id for surf, req_id, _ in self._failures if surf == surface}
        if len(distinct_requests) >= _SYSTEMIC_CATEGORY_SUBMISSIONS:
            return f"category:{surface}"
        if len(self._failures) >= _SYSTEMIC_TOTAL_FAILURES:
            return "volume"
        return None

    def _latch_systemic(self, key: str, now: datetime) -> bool:
        """True iff this systemic signature hasn't already fired within the
        current window (fires once per pattern per window, not repeatedly)."""
        last = self._systemic_last.get(key)
        if last is not None and now - last < timedelta(seconds=self._window_seconds):
            return False
        self._systemic_last[key] = now
        return True

    # ── Delivery ───────────────────────────────────────────────────────────

    async def _post_once(self, text: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(self._webhook_url, json={"text": text})
        except httpx.HTTPError as exc:
            logger.warning("Slack alert delivery unreachable: %s", exc)
            return False
        if resp.status_code == 200:
            return True
        logger.warning("Slack alert delivery failed: HTTP %d", resp.status_code)
        return False

    async def _deliver(self, text: str) -> None:
        """Never raises. Best-effort, one retry at most (PRD 11 Self-Failure
        Logging) — if both attempts fail, logs so a missed-alert window is at
        least reconstructable after the fact."""
        try:
            if await self._post_once(text):
                return
            if await self._post_once(text):
                return
            logger.error("Slack alert dropped after retry — see preceding warning(s) for detail.")
        except Exception:
            logger.exception("Unexpected error delivering Slack alert; alert dropped.")

    def _schedule(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # ── Alert text builders (Slack mrkdwn, phone-triage concise) ──────────

    def _build_alert(self, event: FailureEvent, tier: str) -> str:
        lines = [
            f"*[Circuit Alert — {tier}]*",
            f"*Surface:* {_surface_label(event.surface)}",
            f"*Status:* {event.status}",
            f"*Attempts:* {event.attempt_count}",
            f"*Backend:* {event.reviewer_backend or 'unknown'}",
            f"*Request ID:* {event.request_id}",
            f"*Time:* {event.occurred_at.isoformat()}",
        ]
        if event.all_api_error:
            lines.append(
                "_All reviewers failed with `api_error` — check Anthropic credentials / model version._"
            )
        if event.error_detail:
            lines.append(f"*Detail:* {event.error_detail[:500]}")
        return "\n".join(lines)

    def _build_systemic_alert(self, event: FailureEvent, reason: str) -> str:
        if reason.startswith("category:"):
            surface = reason.split(":", 1)[1]
            pattern = (
                f"{_surface_label(surface)} has failed across >= "
                f"{_SYSTEMIC_CATEGORY_SUBMISSIONS} distinct submissions"
            )
        else:
            pattern = f">= {_SYSTEMIC_TOTAL_FAILURES} total reviewer failures across all surfaces"
        lines = [
            "*[Circuit Alert — SYSTEMIC PATTERN]*",
            f"*Pattern:* {pattern} in the last {_window_label(self._window_seconds)}.",
            f"*Triggered by:* {_surface_label(event.surface)} / {event.status}",
            f"*Request ID:* {event.request_id}",
            f"*Time:* {event.occurred_at.isoformat()}",
        ]
        return "\n".join(lines)


# Module-level singleton shared across all callers in the process
notifier = Notifier()
