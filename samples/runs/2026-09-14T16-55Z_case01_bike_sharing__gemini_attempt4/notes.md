# Case 01 attempt 4 — review_failed (all seven critique reviewers failed immediately)

- Submitted 2026-09-14 16:55:04 UTC, right after Nicky switched `DATABASE_URL` to the session pooler (port 5432) and the machine restarted (16:54:35Z, version 112).
- Same payload as attempts 1-3.
- Outcome: the UI showed the red banner **"All reviewers failed or timed out. Please try again in a moment."** with text and attachments preserved, about 16 s after submit. That is the `review_failed` SSE event, so Phase 1 succeeded (context reviewer accepted, `context_log` written, no DB error) and every critique reviewer ended in a terminal status on both attempts.
- Timing rules out timeouts (120 s each) and schema errors (which need a full generation): the seven calls failed within ~1 s of Phase 2 starting, twice. That is an immediate API-level rejection.
- Nothing in `fly logs` between the `POST /api/submissions` 200 at 16:55:04Z and the `GET /api/rate-limit` at 16:55:20Z: reviewer `api_error`s are handled results, and PRD 11's Slack notifier is unset on staging, so the only record is `reviewer_log.error_detail`.
- Counter: 36 of 40.
- Leading hypotheses (need `error_detail` to settle): (a) Anthropic 429 on seven concurrent Opus calls plus the immediate retry; (b) the WIF credential exchange being done per client (each reviewer builds its own `AsyncAnthropic()`) and failing under seven simultaneous exchanges, where the single context-reviewer exchange succeeded.
