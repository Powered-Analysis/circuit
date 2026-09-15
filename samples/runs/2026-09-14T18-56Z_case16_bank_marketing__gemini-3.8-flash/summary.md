# Case 16 — bank_marketing__gemini-3.8-flash (set B) — COMPLETED with one unavailable category

- request_id `344c8aac-fe97-4f61-b9ea-68777248ec80`; permalink https://circuit-staging.fly.dev/r/344c8aac-fe97-4f61-b9ea-68777248ec80 (owner-only). Listed in "Your reports" as Needs Revision / 14 findings / Critical, Sep 14 2026 2:56 PM.
- Submitted 2026-09-14 ~18:56:55 UTC via the staging UI. Payload: `analyses/bank_marketing__gemini-3.8-flash/analysis.md` pasted (18,098 chars incl. trailing newline; box-drawing tables, LaTeX, and four `![...]` image references whose files were deliberately **not** attached, mirroring case 05). Counter 20 -> 19 of 40.
- Timing: Step 3 at ~40 s, Step 6 at ~2.5 min, Step 7 at ~3.5 min, report at ~5 min. **DGP "could not be completed — a technical error occurred"**; Data Visualization "could not be evaluated — not enough information" (correct: no figures were attached).

## Verdict

**Needs Revision** — 5 Critical (all fixable), 9 Standard.

## Findings (14)

| # | Category | Severity | Title |
|---|---|---|---|
| 1 | Measurement | **Critical** | Lead score dominated by time-invariant macro indicators |
| 2 | Causality | **Critical** | Call duration treated as a cause of conversion |
| 3 | Causality | **Critical** | High-conversion months reflect who was called, not when |
| 4 | Size and Variance | **Critical** | No uncertainty bounds on any estimate |
| 5 | Size and Variance | **Critical** | Non-significance read as 'loans do not matter' |
| 6 | Measurement | Standard | CPA built on flat per-call cost ignoring call length |
| 7 | Measurement | Standard | Missing-data label treated as a client segment |
| 8 | Causality | Standard | Landline vs cellular effect rests on observational controls only |
| 9 | Causality | Standard | 'Diminishing returns' on later calls confounded by who remains |
| 10 | Causality | Standard | Causal language throughout an observational study |
| 11 | Size and Variance | Standard | Definitive rules from tiny subgroups |
| 12 | Missing Data | Standard | Undisclosed 'unknown' values in key covariates |
| 13 | Missing Data | Standard | Missing status used as a suppression signal |
| 14 | Missing Data | Standard | Unreachable and unconnected calls absent from log |

Category outcomes: Outliers no findings; Data Visualization **inconclusive** (no figures attached); DGP **unavailable** (technical error).

## Observations (set B vs set A, same dataset)

- Set-A sibling (case 05, gemini-3.5-flash, text only) got Walk Away with one not-fixable Critical; this one is Needs Revision with five *fixable* Criticals. The 3.8 memo is more elaborate (a GBT lead-scoring model, decile table, three costed scenarios) and every one of its new moving parts drew a Critical: the model, the duration story, the month story, the missing CIs, and the "loans do not matter" reading.
- **Measurement Critical #1 is the best finding in the run so far.** The memo reports that 73.2% of the lead score's feature importance is macro indicators; the reviewer worked out that those are constant across any given call list, so the historical decile lift (51% top decile, "skip 80% of calls, keep 64% of subscribers") is mostly the model separating good months from bad months, not good clients from bad clients. That undercuts the memo's headline recommendation, and the memo itself supplied the evidence. This is exactly the "expert in the room" moment the product is meant to deliver.
- **Causality Critical #3** (high-conversion months are warm-lead follow-up months, so redistributing May volume into March will not yield 50%) is the same trap Sonnet 5 avoided in case 15 by calling it a mix-shift; here Gemini walked into it and the reviewer named the mechanism precisely ("potentially value-destroying rather than value-creating").
- **Causality Critical #2** is the duration-leakage catch that case 04's Haiku memo got Walk Away for; here it is Critical-but-fixable because the memo already concedes duration "cannot be targeted prior to dialing" and only over-reads it as a coaching lever.
- Nice pair from the missing-data lane: #7/#13 both attack the "suppress the 8,597 `default=unknown` clients" rule from Measurement and Missing Data angles; near-duplicates again, but the point is decision-relevant (a permanent suppression built on a data-completeness artifact).
- Missing Data #12 opens with "This is the well-known bank-marketing log": the reviewers recognised the public dataset from the prose, the third time in the run. Worth remembering when reading verdicts on any of the three datasets.
- With DGP unavailable, nobody raised the population/selection point that was Critical on case 15 (same dataset). The verdict is therefore reached on six lanes, and the F8 pattern continues.
