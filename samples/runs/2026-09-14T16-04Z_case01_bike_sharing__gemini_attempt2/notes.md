# Case 01 attempt 2 — failed (same schema drift)

- Submitted 2026-09-14 16:04:10 UTC via the staging UI after Nicky reported running the schema apply and the rate-limit bump.
- Same payload as attempt 1 (16,712-char paste + 4 PNGs, still loaded in the form).
- Same outcome: progress screen, then "Something went wrong on our end" after ~15 s. Counter now 8 of 10 (still "of 10", so the `rate_limits.daily_limit` change is not visible to the app either).
- `fly logs` at 16:04:26Z: identical `asyncpg.exceptions.UndefinedColumnError: column "review_notices" of relation "context_log" does not exist`.
- Conclusion: the migration and the UPSERT did not reach the database behind circuit-staging's `DATABASE_URL` secret. Verification left with Nicky (see evaluation.md).
