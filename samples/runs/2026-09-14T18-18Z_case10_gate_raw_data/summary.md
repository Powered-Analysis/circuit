# Case 10 — gate case: raw data — REJECTED AT THE GATE (as intended)

- No report and no request_id visible from the UI (Gate-2 rejection); the submission does not appear in "Your reports". The row exists in `submissions` on staging with `submitted_at` ~18:18Z.
- Submitted 2026-09-14 ~18:18 UTC (reconstructed from file timestamps, +/-2 min) via the staging UI. Payload: `gate_cases/raw_data_bike_sharing.txt` (11.7 KB: a one-line caption "bike_sharing_day.csv (first 150 rows)" followed by 150 raw CSV rows, no prose) uploaded as a text/plain attachment; no pasted text. Counter 26 -> 25 of 40 (a Gate-2 rejection consumes a daily slot, per the rate-limit placement in the dispatcher).
- Result in ~40 s: the form returned with the PRD 4a canonical `raw_data` copy: **"This looks like raw data rather than an analysis. Paste the AI's written interpretation or conclusions — not the underlying numbers — and we'll review it."** plus a "Clear and start over" button. Attachment preserved in the form.
- Attempt 1 of this case (17:03 UTC) had failed with the WIF token-exchange error (#252), see `runs/2026-09-14T17-03Z_case10_raw_data_attempt1/`.

## Observations

- Context reviewer classified it as `raw_data` (not `other`), the correct type: the caption line names the file but draws no claim, and 150 rows of numbers is the textbook example in the PRD 4a prompt.
- Text attachment path exercised end to end (the `text/*` branch of `_content_blocks_and_errors`).
- UI copy is the exact string from `frontend/test_harness.html`'s REJECTION_COPY table.
- Nothing appears in "Your reports" for a rejected submission (checked later), which is right: there is no report.
