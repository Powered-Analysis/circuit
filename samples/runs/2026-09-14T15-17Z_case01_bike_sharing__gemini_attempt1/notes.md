# Case 01 attempt 1 — failed (staging schema drift)

- Submitted 2026-09-14 15:17:40 UTC via the staging UI as nicky.bell@gmail.com.
- Payload: `analyses/bike_sharing__gemini/analysis.md` pasted (counter 16,712 / 50,000 = file + trailing newline) plus the four PNG figures (919 KB total).
- UI: progress screen "Reviewing your analysis... Step 1 of 8", then ~15 s later the form returned with "Something went wrong on our end. Your text has been kept — please try again in a moment." Text and attachments were preserved. Daily counter went 10 -> 9 of 10.
- Server (`fly logs -a circuit-staging`):

```
File "/app/app/dispatcher/dispatcher.py", line 409, in dispatch
    await write_context_log(pool, context_result, inp.request_id)
asyncpg.exceptions.UndefinedColumnError: column "review_notices" of relation "context_log" does not exist
```

- Meaning: the context reviewer ran (Opus call paid) and accepted or rejected, then the log write crashed because staging's Postgres has not had `schema.sql` applied since `review_notices` was added. Every submission fails the same way until the schema is applied. Filed as a GitHub issue; see `evaluation.md`.
- request_id unknown from the UI (the crash happens before the `report` event). It exists in `submissions` on staging with `submitted_at` ~15:17:40Z.
