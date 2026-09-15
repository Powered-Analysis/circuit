# Case 17 — bank_marketing__gpt-5.6-terra (set B) — COMPLETED with one unavailable category

- request_id `cfe174c8-0d3e-4d25-99f1-85abe7dde454`; permalink https://circuit-staging.fly.dev/r/cfe174c8-0d3e-4d25-99f1-85abe7dde454 (owner-only). Listed in "Your reports" as Good to Go / 10 findings / Standard, Sep 14 2026 3:04 PM.
- Submitted 2026-09-14 ~19:04:55 UTC via the staging UI. Payload: `analyses/bank_marketing__gpt-5.6-terra/analysis.md` pasted (12,333 chars incl. trailing newline; one `![...]` image reference, file deliberately not attached, mirroring case 06). Counter 19 -> 18 of 40.
- Timing: Step 3 at ~40 s, Step 6 at ~1.5 min, then a long stall at Step 6 (two reviewers outstanding from ~2 to ~4 min), Step 7 at ~4.5 min, report at ~5.5 min. **Size and Variance "could not be completed — a technical error occurred"**; Data Visualization "could not be evaluated — not enough information" (correct: no figures attached).

## Verdict

**Good to Go** — 0 Critical, 10 Standard.

## Findings (10)

| # | Category | Severity | Title |
|---|---|---|---|
| 1 | Measurement | Standard | Subscription outcome never operationally defined |
| 2 | Measurement | Standard | Propensity score conflates client signal with economic era |
| 3 | DGP | Standard | Historical period may not represent next quarter |
| 4 | DGP | Standard | Channel and attempt assignment not randomized |
| 5 | Causality | Standard | Causal language despite observational data |
| 6 | Causality | Standard | Cellular advantage likely confounded |
| 7 | Causality | Standard | Attempt-count decline partly mechanical |
| 8 | Missing Data | Standard | Undisclosed "unknown" values in demographic predictors |
| 9 | Missing Data | Standard | Credit-default field missingness mischaracterized |
| 10 | Missing Data | Standard | Invisible missingness of uncontacted call attempts |

Category outcomes: Outliers no findings; Data Visualization **inconclusive** (no figures attached); Size and Variance **unavailable** (technical error).

## Observations (set B vs set A, same dataset)

- **The verdict here is an artefact of which reviewer failed.** This memo reports every rate as a bare point estimate (no CI anywhere, exactly like cases 15 and 16, which both drew a Size and Variance Critical "No uncertainty bounds on any estimate"). Size and Variance timed out on this run, so the Critical that would almost certainly have been raised is absent and the verdict is Good to Go instead of Needs Revision. Same memo, different luck, different verdict. This is the concrete cost of F8 and the strongest single argument for fixing reviewer reliability before beta: the product's headline answer changed because of an infrastructure timeout, and the report's only hint is one line at the bottom under Category outcomes.
- Set-A sibling (case 06, gpt-5-mini) was Needs Revision with a fixable Measurement Critical; here the more careful 5.6 memo (excludes duration from the model, hedges the channel effect, recommends randomized holdouts) draws only Standards, and several findings explicitly credit the hedges ("To the report's credit, it repeatedly hedges and calls for pilots", "the fix is already scoped").
- **Measurement #2** is the same macro-dominance catch as case 16's Critical #1, here Standard because this memo's model claims are more modest (AUC 0.79, top-half 18.3%) and it already recommends refreshing the score each wave. Consistent reasoning across two memos on the same dataset; severity tracked the strength of the claim. Good calibration evidence.
- **Measurement #1** (what does "subscription" actually record: verbal yes vs funded deposit) is a construct-validity point no other bank report raised. Fair, and it would apply to every bank memo; the reviewer chose it as the lead finding because the memo's projected 18%/30% targets rest on it.
- Missing Data #9 catches a real slip: the memo says "only three" default records, ignoring the ~8.6k `unknown` block that case 16's memo built a suppression rule on. Two memos, opposite mistakes on the same field, both caught.
- Third bank memo in a row where the missing-data lane raised "unanswered dials are not in the log"; consistent, and decision-relevant for the attempt-cap recommendation every memo makes.
