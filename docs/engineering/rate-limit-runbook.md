# Rate-limit runbook — `rate_limits`

Operator SQL for monitoring, overriding, and resetting per-user daily
critique caps. Governing spec: `refs/circuit-prds/v1/prd8_rate_limiting_request_lifecycle.md`.
No in-app operator UI exists in v1 — SQL is the only mechanism for changing
`daily_limit` or resetting usage.

## 1. View a user's current usage

```sql
SELECT * FROM rate_limits WHERE user_id = '<uuid>';
```

`daily_used` and `daily_limit` are the raw stored counters. If `last_reset`
is before today (UTC), the user's *effective* usage is already 0 even though
`daily_used` hasn't been zeroed yet — the app performs a lazy per-user reset
on that user's next submission or status check (see §4).

## 2. Raise or override a user's daily cap

Use an UPSERT, not a plain `UPDATE` — a user with no submission history yet
has no row in `rate_limits`, and a plain `UPDATE` would silently affect zero
rows for them:

```sql
INSERT INTO rate_limits (user_id, daily_limit)
VALUES ('<uuid>', 50)
ON CONFLICT (user_id) DO UPDATE SET daily_limit = EXCLUDED.daily_limit;
```

The new cap takes effect immediately, on the user's very next submission —
the atomic check-and-increment reads `daily_limit` live from the row, so
there's no need to wait for the next UTC reset or for the user to reload.

## 3. Reset a single user's usage mid-day

```sql
UPDATE rate_limits SET daily_used = 0 WHERE user_id = '<uuid>';
```

Use this for support tickets where a user needs their count cleared before
the next UTC midnight boundary.

## 4. Manual bulk daily reset (fallback for a missed scheduled job)

The documented fallback for the not-yet-built scheduled 00:00 UTC reset job:

```sql
UPDATE rate_limits
SET daily_used = 0, last_reset = (now() at time zone 'utc')::date
WHERE last_reset < (now() at time zone 'utc')::date;
```

`(now() at time zone 'utc')::date` anchors the boundary to the UTC calendar
regardless of your psql session's timezone (matching the app's own
`rate_limits` queries, issue #251), so this resets exactly the rows that are
stale as of 00:00 UTC even when run from a non-UTC shell.

Run this if the scheduled reset job fails or hasn't been deployed yet. Note
that even without this job running, the atomic check-and-increment performs
a per-user lazy reset on that user's first submission of a new UTC day — so
a missed scheduled run is a tidiness issue (stale `daily_used` values sitting
in the table), not a correctness issue (no user is ever over-blocked past
midnight UTC).

## 5. Find rate-limited users for support triage

```sql
SELECT request_id FROM critique_log WHERE status = 'rate_limited';
```

Join against `submissions` on `request_id` to get the associated `user_id`
and `submitted_at` for a given rate-limited attempt:

```sql
SELECT s.user_id, s.submitted_at
FROM critique_log cl
JOIN submissions s ON s.request_id = cl.request_id
WHERE cl.status = 'rate_limited'
ORDER BY s.submitted_at DESC;
```
