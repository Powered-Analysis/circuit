# Case 11 — gate case: conversational prompt — REJECTED AT THE GATE (as intended)

- No report and no request_id visible from the UI (Gate-2 rejection); the submission does not appear in "Your reports". The row exists in `submissions` on staging with `submitted_at` ~18:20Z.
- Submitted 2026-09-14 ~18:20 UTC (reconstructed from file timestamps, +/-2 min) via the staging UI. Payload: `gate_cases/conversational_prompt_bank_marketing.txt` pasted (1,614 chars: the exact stakeholder prompt used to generate the bank-marketing analyses, i.e. a request with a column guide and four questions, no analysis). No attachments. Counter 25 -> 24 of 40.
- Result in ~35 s: the form returned with the PRD 4a canonical `conversational_prompt` copy: **"This looks like a question or request, not a finished analysis. Run it in your AI tool first, then paste the results here and we'll review them."** plus "Clear and start over". Text preserved.

## Observations

- This is the PRD 7 "tricky reject" shape (a data-mentioning prompt with a column guide) and the gate classified it correctly as a request rather than as raw data or `other`.
- Both gate cases (10, 11) rejected in well under a minute with the right type, and neither produced a report row or a stray finding.
