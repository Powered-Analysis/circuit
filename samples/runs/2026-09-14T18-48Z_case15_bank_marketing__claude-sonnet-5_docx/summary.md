# Case 15 — bank_marketing__claude-sonnet-5 (set B, .docx) — COMPLETED with one unavailable category

- request_id `18858ca4-e744-451b-ad6e-ff3e28596090`; permalink https://circuit-staging.fly.dev/r/18858ca4-e744-451b-ad6e-ff3e28596090 (owner-only). Listed in "Your reports" as Needs Revision / 17 findings / Critical, Sep 14 2026 2:48 PM.
- Submitted 2026-09-14 ~18:48:50 UTC via the staging UI. Payload: `analyses/bank_marketing__claude-sonnet-5/analysis.docx` (40 KB, converted from `analysis.md` with `submit/md_to_docx.py`) + `figures/drivers_overview.png` (110 KB); no pasted text. Counter 21 -> 20 of 40.
- Timing: Step 6 at ~1.5 min, Step 7 at ~2 min, report at ~5 min. **Causality "could not be completed — a technical error occurred"** (timeout-and-retry tail again).
- Document extraction worked: the findings quote the memo's prose verbatim ("Prior success: 65.1% subscribe (n=1,373)") and the Data Visualization reviewer read the attached four-panel chart by panel title, so both attachment paths reached the reviewers.

## Verdict

**Needs Revision** — 3 Critical (all fixable), 14 Standard.

## Findings (17)

| # | Category | Severity | Title |
|---|---|---|---|
| 1 | DGP | **Critical** | Target population and call-selection mechanism undisclosed |
| 2 | Size and Variance | **Critical** | No uncertainty bounds on any estimate |
| 3 | Data Visualization | **Critical** | Month panel hides volume behind equal-height bars |
| 4 | Measurement | Standard | Inconsistent definition of "prior contact" leads |
| 5 | Measurement | Standard | ROI ranking not backed by a value or cost measure |
| 6 | Measurement | Standard | Macro indicators as call-level drivers |
| 7 | DGP | Standard | Channel (cellular vs landline) is self-selected, not assigned |
| 8 | DGP | Standard | Sample concentrated in 2008–2010 financial crisis |
| 9 | DGP | Standard | Warm-lead segment is a non-random subset |
| 10 | DGP | Standard | Attempt-decay reflects converters leaving the pool |
| 11 | Size and Variance | Standard | Missing sample sizes for several segments |
| 12 | Size and Variance | Standard | Strong claims from very small subgroups |
| 13 | Missing Data | Standard | Undisclosed handling of "unknown" covariate values |
| 14 | Missing Data | Standard | No sample waterfall for the regression |
| 15 | Missing Data | Standard | Invisible non-contact / non-response missingness |
| 16 | Outliers | Standard | Unexplained use of median for call length |
| 17 | Data Visualization | Standard | Prior-outcome bars not ordered by magnitude |

Category outcomes: Causality **unavailable** (technical error).

## Observations (set B vs set A, same dataset)

- The set-A sibling (case 04, Haiku 4.5 .docx) led with call duration as its top driver and got Walk Away on a not-fixable leakage Critical. Sonnet 5 explicitly excluded duration from the model and called it "a symptom, not a lever", and the reviewers noticed: no leakage finding at all, and the verdict drops to Needs Revision on three *fixable* Criticals. Verdict tracks the memo's care again.
- **Measurement #4 is a real catch.** The memo's warm-lead numbers do not reconcile (1,373 + 4,252 prior-outcome clients vs "only 1,515 previously contacted"; "any prior contact 63.8%" cannot be the blend of a 65% group and a much larger 14% group). Sonnet conflated `poutcome` with `pdays != 999`, and the reviewer found it from the prose alone. This is exactly the kind of internal inconsistency the product promises to surface.
- **DGP #10 (attempt decay is survivorship)** and **DGP #9 (warm leads were pre-selected)** are the two most decision-relevant Standards: both directly undercut the memo's ranked recommendations 1 and 3. Arguably #10 deserved Critical since the memo's "hard stop at 3–4 attempts" rests entirely on the raw decay curve.
- **Data Viz Critical #3** is well argued (the month panel visually contradicts the memo's own recommendation 5), and it is the first Critical from the visualization lane in the run; it drove the verdict together with the missing-CI Critical that every bank memo has collected so far.
- The DGP Critical #1 ("who was on the list and how were they chosen") is generic to this dataset; it would apply to every bank-marketing submission in the set. Fair, but it is a limitation of the public dataset rather than something the analyst did.
- With Causality unavailable, nobody flagged the "macro backdrop -> term deposits sell better when the economy is soft" causal reading, though Measurement #6 covered the adjacent period-level point.
