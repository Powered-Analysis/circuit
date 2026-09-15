# Case 04 — bank_marketing__claude (claude-haiku-4-5) as .docx — COMPLETED with one unavailable category

- Submitted 2026-09-14 ~17:36 UTC (reconstructed from file timestamps, +/-2 min) via the staging UI. Payload: **no pasted text**; `analyses/bank_marketing__claude/analysis.docx` (41 KB, rendered from analysis.md by `submit/md_to_docx.py`) + `01_duration_impact.png` + `02_key_factors.png` (397 KB total). Counter 32 -> 31 of 40.
- Timing: Step 4 at ~1.5 min, Step 7 at ~2.2 min, report at ~5 min. **Causality review could not be completed — a technical error occurred.** Third completed run in a row with exactly one unavailable category (Causality, DGP, Causality); the failing reviewer is always the last to report and the tail is ~3 min, consistent with a 120 s timeout + one retry.
- Document extraction path worked: findings quote the .docx text verbatim ("4+ calls no subscription 0.0% (7,080)", "A 15+ minute call is 21 times more likely to convert", "$41-92M").

- request_id `64f217fb-fd8a-4e24-85cd-e2d885d11f6e`; permalink https://circuit-staging.fly.dev/r/64f217fb-fd8a-4e24-85cd-e2d885d11f6e (owner-only). Listed in "Your reports" as Walk Away / 14 findings / Critical, Sep 14 2026 1:35 PM.

## Verdict

**Walk Away** — 4 Critical, 10 Standard. One Critical marked not fixable.

## Findings (14)

| # | Category | Severity | Not fixable | Title |
|---|---|---|---|---|
| 1 | DGP | Critical | yes | Selection on the outcome in frequency and duration |
| 2 | Measurement | Critical | | Call duration treated as a controllable lever |
| 3 | DGP | Critical | | Causal recommendations from non-randomized, self-selected segments |
| 4 | Size and Variance | Critical | | No uncertainty bounds on any conversion estimate |
| 5 | Measurement | Standard | | Lifetime value construct never defined |
| 6 | Measurement | Standard | | Ambiguous variance-attribution metric ("34% of outcome variance") |
| 7 | DGP | Standard | | Crisis-era single-bank sample, target population undefined |
| 8 | Size and Variance | Standard | | Bold priorities built on tiny subgroups (77.9% on n=131) |
| 9 | Size and Variance | Standard | | Segment comparisons never formally tested |
| 10 | Size and Variance | Standard | | Sample size counted in calls, not clients |
| 11 | Missing Data | Standard | | Unverified "no missing data" claim |
| 12 | Missing Data | Standard | | Unreachable prospects absent from call log |
| 13 | Data Visualization | Standard | | Multiplier chart hides absolute rates and base sizes |
| 14 | Data Visualization | Standard | | Chart titles assert causation the plots only correlate |

Category outcomes: Causality **unavailable** (technical error); Outliers returned no findings.

## Observations

- The dataset's headline trap (`duration` is only known after the call, so "extend calls to 15+ minutes" is selection on the outcome) was caught twice from two angles (1, 2) and rated Critical/not-fixable, which is exactly the Walk Away trigger PRD 3 describes.
- "Based on 41,188 clean historical calls with no missing data" was challenged (11): the dataset in fact has `unknown` levels in several fields and `pdays = 999` sentinels, so the memo's claim is false and the reviewer's scepticism was right without seeing the data.
| - Calls-vs-clients (10) and the 2008-2010 crisis window (7) are both real properties of the UCI data the memo never mentions.
- With Causality unavailable, the causal-language critique was still delivered by DGP (3) and Data Visualization (14), so the report did not go silent on the theme.
