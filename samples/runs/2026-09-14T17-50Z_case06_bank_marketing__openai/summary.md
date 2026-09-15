# Case 06 — bank_marketing__openai (gpt-5-mini) — COMPLETED with one unavailable category

- request_id `b6542257-392a-48cf-8e23-95cd0747d7dd`; permalink https://circuit-staging.fly.dev/r/b6542257-392a-48cf-8e23-95cd0747d7dd (owner-only). Listed in "Your reports" as Needs Revision / 13 findings / Critical, Sep 14 2026 1:51 PM.
- Submitted 2026-09-14 ~17:50 UTC (reconstructed from file timestamps, +/-2 min) via the staging UI. Payload: `analyses/bank_marketing__openai/analysis.md` pasted (12,579 chars incl. trailing newline), no attachments. Counter 30 -> 29 of 40.
- Timing: Step 3 at ~1 min, Step 5 at ~2 min, Step 7 at ~3.3 min, report at ~4.7 min. **Measurement review could not be completed — a technical error occurred.** Data Visualization inconclusive (text-only). Fourth run out of six with one reviewer down (Causality, DGP, Causality, Measurement).

## Verdict

**Needs Revision** — "13 findings require attention before use. The reviewers identified 1 Critical finding(s), all fixable — revise your analysis before acting on it." 1 Critical, 12 Standard.

## Findings (13)

| # | Category | Severity | Title |
|---|---|---|---|
| 1 | Size and Variance | Critical (fixable) | No uncertainty bounds on any estimate |
| 2 | DGP | Standard | Historical calls are a self-selected calling universe |
| 3 | DGP | Standard | Sample period is the 2008-2010 financial crisis |
| 4 | DGP | Standard | Channel and segment gaps are non-random comparisons |
| 5 | DGP | Standard | Replacement pool assumes non-replicable top segment |
| 6 | Causality | Standard | Reallocation lift treats targeting as if it causes conversion |
| 7 | Causality | Standard | Cellular vs. landline gap likely reflects who owns which phone |
| 8 | Causality | Standard | Diminishing returns on attempts may be a selection effect |
| 9 | Causality | Standard | Causal language throughout an observational analysis |
| 10 | Size and Variance | Standard | Unit of analysis: calls versus unique customers |
| 11 | Missing Data | Standard | Undisclosed handling of 'unknown' categorical values |
| 12 | Missing Data | Standard | pdays 'no prior contact' treated as recency signal (the 999 sentinel) |
| 13 | Missing Data | Standard | No sample waterfall from dialed attempts to logged calls |

Category outcomes: Measurement **unavailable** (technical error); Data Visualization inconclusive; Outliers returned no findings.

## Observations

- The three set-A bank memos now span the verdict scale in the way their content deserves: Claude (04) and Gemini (05) presented attempt-count decay and call duration as levers and got Walk Away; GPT-5-mini explicitly excluded duration from its pre-call model, recommended an A/B test, and got Needs Revision with the attempt-count selection issue held at Standard (8) because the memo itself hedged. That is the severity calibration PRD 5 asks for.
- `pdays = 999` (12) is the planted sentinel trap and was caught by Missing Data without seeing the data.
- The Critical is the generic "no uncertainty bounds" finding that has appeared on every report so far (cases 01-06). It is legitimate each time, but its constancy makes it feel boilerplate; worth watching whether it ever *fails* to fire on an analysis that reports intervals (case 03 reported one SE and still got it as Standard).
- The Measurement failure removed the reviewer most likely to comment on AUC-as-a-metric and the "top decile 54.3%" construct; nothing else covered that ground.
