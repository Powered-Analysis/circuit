# Case 07 — online_retail__claude (claude-haiku-4-5) — COMPLETED with one unavailable category

- request_id `e30c7e9d-b95e-4538-81b3-5ed842f78731`; permalink https://circuit-staging.fly.dev/r/e30c7e9d-b95e-4538-81b3-5ed842f78731 (owner-only). Listed in "Your reports" as Needs Revision / 15 findings / Critical, Sep 14 2026 1:58 PM.
- Submitted 2026-09-14 ~17:57 UTC (reconstructed from file timestamps, +/-2 min) via the staging UI. Payload: `analyses/online_retail__claude/analysis.md` pasted (14,732 chars incl. trailing newline; begins with the CLI's preface line "Now I'll write your executive report...") + 4 PNG figures (299 KB). Counter 29 -> 28 of 40.
- Timing: Step 5 at ~1.5 min, Step 7 at ~2.2 min, report at ~5.5 min. **DGP review could not be completed — a technical error occurred.** Fifth of seven completed runs with exactly one reviewer down.

## Verdict

**Needs Revision** — "15 findings require attention before use. The reviewers identified 3 Critical finding(s), all fixable." 3 Critical, 12 Standard.

## Findings (15)

| # | Category | Severity | Title |
|---|---|---|---|
| 1 | Measurement | Critical (fixable) | 2011 revenue truncated versus full-year 2010 |
| 2 | Causality | Critical (fixable) | Projected revenue upside treated as proven causal effect |
| 3 | Missing Data | Critical (fixable) | Truncated December 2011 distorts growth comparison |
| 4 | Measurement | Standard | Adjustment codes counted as products and revenue |
| 5 | Measurement | Standard | Arbitrary 90-day churn threshold |
| 6 | Measurement | Standard | Ambiguous net-versus-gross revenue definition |
| 7 | Measurement | Standard | Country field may not reflect delivery destination |
| 8 | Causality | Standard | Unsupported causal verbs throughout descriptive report |
| 9 | Causality | Standard | Revenue decline attributed to specific causes |
| 10 | Size and Variance | Standard | Subgroup cancellation rates lack sample sizes (Nigeria 51.2% etc.) |
| 11 | Size and Variance | Standard | No uncertainty or stability shown for headline metrics |
| 12 | Missing Data | Standard | 23% of transactions lack Customer IDs |
| 13 | Outliers | Standard | Tier average customer values mask internal skew |
| 14 | Data Visualization | Standard | Customer segmentation shown as paired pie charts |
| 15 | Data Visualization | Standard | Partial final month creates misleading revenue cliff |

Category outcomes: DGP **unavailable** (technical error). All other six returned findings.

## Observations

- The planted traps for this dataset all landed: partial first/last months driving the "-3.4% contraction" headline (1, 3, 15), 23% missing Customer ID (12), non-product stock codes counted as SKUs (4), and the bulk-order outliers via the tier-average skew (13).
- Size and Variance (11) drew the right distinction that descriptive totals of a complete history are exact facts and only the projected figures need ranges — more nuanced than the blanket "no uncertainty bounds" Critical on cases 01-06.
- The 50.9% "churn crisis" was undermined from two directions (5: the 90-day window is arbitrary for wholesale reorder cadence; 12: computed on identified customers only) without either reviewer calling it Critical, which seems right: the number is questionable, not decision-reversing on its own.
- Verdict calibration: Needs Revision rather than Walk Away because the truncation error is fixable by re-cutting the windows; the report says so explicitly in each remediation outlook.
