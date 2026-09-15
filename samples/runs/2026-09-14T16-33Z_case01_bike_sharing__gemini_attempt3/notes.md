# Case 01 attempt 3 — failed in Phase 2 (asyncpg prepared statement vs pooler)

- Submitted 2026-09-14 16:33:20 UTC via the staging UI, after the schema apply and rate-limit bump reached the right database (page showed "38 of 40 left" on load).
- Same payload as attempts 1-2 (16,712-char paste + 4 PNGs).
- This time Phase 1 completed: the context reviewer ran and `write_context_log` succeeded (so `review_notices` is fixed). The seven critique reviewers ran. The crash came at the first `reviewer_log` insert:

```
File "/app/app/dispatcher/dispatcher.py", line 484, in dispatch
File "/app/app/dispatcher/dispatcher.py", line 474, in _run_and_persist
File "/app/app/db/repos/reviewer_log.py", line 17, in write_reviewer_log
asyncpg.exceptions.InvalidSQLStatementNameError: prepared statement "__asyncpg_stmt_27__" does not exist
```

- UI: same "Something went wrong on our end" with text and attachments preserved. Counter 37 of 40.
- Cost: one Phase 1 Opus call plus seven Phase 2 Opus calls spent; nothing persisted for the critique phase.
- Diagnosis: asyncpg caches named prepared statements per client connection and re-sends only Bind/Execute on reuse. If `DATABASE_URL` is Supabase's transaction-mode pooler (port 6543), consecutive transactions on one client connection can land on different Postgres backends, and the second use of a cached statement fails with exactly this error. Phase 2 is the first place the app fires seven concurrent writes through the pool, which is why Phase 1 traffic survived. Fix options in the filed issue.
