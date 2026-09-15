# Case 18 — online_retail__claude-sonnet-5 (set B) — COMPLETED, all seven reviewers

- request_id `a3db21e9-571f-4a10-bcb5-e85bf6f0b635`; permalink https://circuit-staging.fly.dev/r/a3db21e9-571f-4a10-bcb5-e85bf6f0b635 (owner-only). Listed in "Your reports" as Needs Revision / 18 findings / Critical, Sep 14 2026 3:12 PM.
- Submitted 2026-09-14 ~19:12:20 UTC via the staging UI. Payload: `analyses/online_retail__claude-sonnet-5/analysis.md` pasted (10,342 chars incl. trailing newline) + 4 of its 5 PNG figures (292 KB; `new_customers_by_month.png` left out to stay at four, as planned in `cases.json`). Counter 18 -> 17 of 40.
- Timing: Step 1 lasted ~50 s (slowest context review of the run), Step 4 at ~1.5 min, report at **~2.5 min**. **All seven reviewers completed**; every category returned at least one finding, so the report has no Category outcomes block at all.

## Verdict

**Needs Revision** — 1 Critical (fixable), 17 Standard.

## Findings (18)

| # | Category | Severity | Title |
|---|---|---|---|
| 1 | DGP | **Critical** | Top decile defined using full-period revenue |
| 2 | Measurement | Standard | Revenue metric includes fully cancelled orders |
| 3 | Measurement | Standard | 'New customer' definition not specified |
| 4 | Measurement | Standard | Cancellation rate mismatches order and reversal periods |
| 5 | Measurement | Standard | Repeat-purchase and cancellation counting rules unclear |
| 6 | DGP | Standard | Guest checkouts excluded from customer analysis |
| 7 | DGP | Standard | 'New customers' inflated by data start boundary |
| 8 | Causality | Standard | Causal language on descriptive, observational data |
| 9 | Causality | Standard | Untested counterfactual for the order-confirmation control |
| 10 | Size and Variance | Standard | One-point YoY gap treated as real signal |
| 11 | Size and Variance | Standard | Rates driving recommendations lack precision bounds |
| 12 | Missing Data | Standard | Unregistered checkouts dropped from customer analysis |
| 13 | Missing Data | Standard | Acquisition decline may reflect changing ID capture |
| 14 | Outliers | Standard | Two cancellation months dropped as "noise" |
| 15 | Outliers | Standard | Large cancellations presumed to be one-off errors |
| 16 | Data Visualization | Standard | Partial December 2011 not flagged in cancellation chart |
| 17 | Data Visualization | Standard | Stacked area obscures the non-top-decile trend |
| 18 | Data Visualization | Standard | Dual-axis combo chart adds interpretive friction |

Category outcomes: all seven reviewers completed, all seven returned findings.

## Observations (set B vs set A, same dataset)

- **The Critical is a genuine, decisive catch.** The memo's headline ("our top customers are a stable, growing core", +3.3% vs +2.3%) selects the top decile on two-year lifetime revenue and then evaluates it in year two: look-ahead selection, and the reviewer says plainly that the conclusion "could reverse" if the cohort were defined on year one only. This is the kind of flaw a business reader would never spot and a statistician would spot instantly. It also drives recommendation 1 (named account managers for those 586 accounts), so the Critical is well placed.
- Second most valuable: **Measurement #3 + DGP #7 + Missing Data #13** triangulate the "new-customer acquisition down ~50%" claim from three lanes (definition of new, left-censoring at the Dec-2009 data start, ID-capture drift). All three are right that the memo never checks whether 2010's "new" customers were merely first-seen. Three cards for one problem is the lane-design cost again, but each adds a distinct mechanism.
- **Measurement #2** catches the memo ranking a fully-cancelled SKU as a top-5 earner while acknowledging the cancellation two sections later: an internal inconsistency in the submission itself, found from the prose.
- Set-A sibling (case 07, Haiku) was also Needs Revision but with three fixable Criticals (missing Customer ID rows treated as a segment, etc.). Sonnet 5 excluded the guest rows and said so, and the reviewers downgraded that to Standard ("the analyst discloses the exclusion"). Consistent with the pattern across the whole set: disclosure buys a severity level.
- All three Data Viz findings are accurate readings of the attached charts (partial Dec-2011 point plotted like a full month; stacked area hiding the 90% band; dual-axis). The stacked-area point directly undermines the chart the memo cites as visual proof of the Critical's claim.
- Outliers finally reported on a set-B case (2 findings), both about the memo's "treat these as noise" move; fair.
