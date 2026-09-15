# Case 16 chat

## Turn 1 — starter "Where should I focus first?"

Response (~25 s, full; `=`/`;`/`?` stripped by the capture and restored where obvious):

> Based on the report, here's where to focus, in priority order:
>
> ## 🔴 Fix These First — Critical Findings (4 total)
>
> **1. The lead-scoring model may not actually rank clients (Measurement)**
> Nearly three-quarters of the model's predictive power comes from macro-economic indicators (interest rates, employment) that are *identical for every client on your current call list*. This means the decile lift — the entire justification for calling only the top 20% and cutting CPA by 69% — may largely reflect favorable vs. unfavorable time periods in the historical data, not which clients are genuinely better prospects. This is the most consequential finding because it threatens the core recommendation.
>
> **2. No uncertainty ranges on any number (Size & Variance)**
> Every conversion rate, CPA projection, and lift multiplier is presented as a single exact figure. Leadership is being asked to restructure the call center on numbers with no stated reliability. Some of those numbers rest on very small samples and could be materially off.
>
> **3. Calling longer doesn't cause conversion (Causality)**
> The analysis frames 5-minute calls as "unlocking conversion," but interested prospects naturally stay on longer — the causality runs the other way. Any script changes built on this logic won't deliver the promised lift.
>
> **4. High-conversion months reflect *who* was called, not *when* (Causality)**
> March, September, and December look great because the bank called a small, selective pool in those months. Flooding them with May-sized volume will not reproduce 45–50% conversion rates.
>
> ## 🟡 Address Next — Standard Findings (10 total)
>
> These are real issues but don't threaten the entire analysis: undisclosed "unknown" values in key variables, using missingness as a suppression signal, the flat €5/call cost assumption ignoring call duration, the "loans don't matter" equivalence claim, permanent rules built on tiny subgroups (including a hard exclusion based on N=3), and causal language throughout an observational study.
>
> ## ⚪ Two Categories Need Attention Separately
>
> - **Data Visualization** is *inconclusive* — the four charts referenced were never uploaded, so they couldn't be reviewed at all.
> - **DGP** *timed out* — consider resubmitting the analysis to get that review completed.
>
> **Bottom line:** Start with the lead-scoring model's macro-variable dominance — if that finding holds up after re-validation, it changes the confidence you can place in nearly every downstream projection in the report.

Read: the prioritisation is right (it leads with the macro-dominated lead score, which is the finding that matters), and unlike case 12 it *does* surface the inconclusive and unavailable categories, with the correct reason for each. But it **miscounts the severities**: the report has 5 Critical / 9 Standard, the chat says "Critical (4 total)" / "Standard (10 total)" and files the "loans do not matter" Critical under Standard. A user reading only the chat would think one fewer finding blocks use than the verdict says. Small, but it is the chat contradicting the report's own headline numbers.
