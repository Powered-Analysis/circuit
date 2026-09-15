# Case 05 — bank_marketing__gemini (gemini-3.5-flash) — COMPLETED, all seven reviewers

- request_id `fb276a38-245b-4065-b0dc-c64c54556acb`; permalink https://circuit-staging.fly.dev/r/fb276a38-245b-4065-b0dc-c64c54556acb (owner-only). Listed in "Your reports" as Walk Away / 18 findings / Critical, Sep 14 2026 1:44 PM.
- Submitted 2026-09-14 ~17:43 UTC (reconstructed from file timestamps, +/-2 min) via the staging UI. Payload: `analyses/bank_marketing__gemini/analysis.md` pasted verbatim (16,796 chars incl. trailing newline), **no attachments**. Counter 31 -> 30 of 40.
- The pasted text begins with ~4,400 chars of the model's own planning notes ("Let's organize our thoughts for the report...") glued onto the report heading. The transcript shows Gemini emitted this as ordinary text, not a flagged thought part, so a Gemini user would have seen it too; it was submitted as-is as a realistic mixed submission. The context reviewer accepted it (PRD 4a mixed-submission rule) and no finding mentions the preamble.
- Timing: Step 2 at ~1 min, Step 3 at ~1.7 min, Step 7 at ~2.3 min, report at ~5.5 min. **All seven reviewers completed** (first run with no technical failure). Data Visualization: "could not be evaluated — not enough information" (correct: text-only paste; the six `![...](./figures/...)` image references had no attached files).

## Verdict

**Walk Away** — 4 Critical, 14 Standard. One Critical marked not fixable.

## Findings (18)

| # | Category | Severity | Not fixable | Title |
|---|---|---|---|---|
| 1 | DGP | Critical | yes | Per-attempt conversion rates select on prior non-subscription |
| 2 | DGP | Critical | | Revenue projection assumes unlimited high-value prospects |
| 3 | Causality | Critical | | Scenario B profit projection extrapolates beyond observed pool |
| 4 | Size and Variance | Critical | | No uncertainty bounds on any estimate or projection |
| 5 | Measurement | Standard | | Flat $150 value per subscription |
| 6 | Measurement | Standard | | 'Call' unit conflated with client records |
| 7 | DGP | Standard | | Observational, self-selected assignment to channel, timing, and attempts |
| 8 | DGP | Standard | | Crisis-era data may not represent future campaigns |
| 9 | DGP | Standard | | Segment rankings reflect who the bank chose to call |
| 10 | Causality | Standard | | Causal 'driver' language on observational call logs |
| 11 | Causality | Standard | | Monthly timing effect confounded with lead composition |
| 12 | Causality | Standard | | Channel gap attributed to phone type, not customer type |
| 13 | Size and Variance | Standard | | Bold recommendations from very small monthly subgroups |
| 14 | Size and Variance | Standard | | Segment comparisons made without significance testing |
| 15 | Missing Data | Standard | | Undisclosed handling of 'unknown' demographic values |
| 16 | Missing Data | Standard | | Non-contacted / unanswered calls not accounted for |
| 17 | Outliers | Standard | | Arbitrary 4-call cutoff used to trim high-attempt calls |
| 18 | Outliers | Standard | | Extreme-attempt calls removed from headline optimized rate |

Category outcomes: Data Visualization inconclusive (no figures). All others returned findings.

## Observations

- Set-A Gemini vs set-A Claude on the same dataset (case 04): both Walk Away on the same not-fixable DGP trap (selection on the outcome via attempt counts), even though this memo explicitly caveats call duration as "a consequence of interest, not a predictor". The reviewers moved past the caveat to the attempt-count version of the same problem, which the memo did not caveat. Good discrimination.
- The Scenario B "reallocate 25,043 calls to high-performing segments" leap was caught twice (2, 3) as an out-of-support extrapolation; the memo's own text says the high-converting months had only 2,016 calls.
- `unknown` demographic values (15) and calls-vs-clients (6) are true properties of the data the memo ignores.
- Outliers engaged with the 4-call cap as a trimming decision (17, 18), a reading I had not anticipated but which is fair: the "18.50% optimized rate" is partly a selection artefact.
- The leaked planning preamble did not confuse the gate or the reviewers.
