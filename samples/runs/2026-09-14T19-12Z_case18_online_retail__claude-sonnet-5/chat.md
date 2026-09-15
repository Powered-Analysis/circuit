# Case 18 chat

## Turn 1 — per-finding "Chat about this finding" on the Critical (DGP: Top decile defined using full-period revenue)

The button pre-fills and sends the message:

> Explain this finding — DGP (Data Generating Process) (Critical): Top decile defined using full-period revenue. Include concrete remediation steps in your response.

Response (~25 s, full; `=`/`;`/`?` stripped by the capture and restored where obvious):

> ## DGP (Critical): Top Decile Defined Using Full-Period Revenue
>
> ### What the finding says
>
> The report identifies the "top 10% of customers" by ranking all 5,853 customers on their **total revenue across the entire two-year dataset**, then turns around and uses that same group to show that the top decile is "growing" and "outpacing" the rest of the business (+3.3% YoY vs. +2.3% overall).
>
> The problem: **the group was defined using the very data being praised.**
>
> ### Why this matters
>
> Think of it this way — if you pick the 586 biggest spenders over two years, you are mathematically guaranteeing that those people spent a lot in *both* years. You haven't discovered a stable, high-performing core; you've constructed one by definition. This is sometimes called **"look-ahead bias"** — the group membership is decided with information from the future (Year 2 revenue) that wouldn't have been available at the start of Year 2.
>
> The practical consequence is significant: the headline conclusion — that the top decile is a **"stable, growing core"** the business should double down on — could be an artifact of the method. If you defined the top decile using *only* Year 1 spending and then tracked them into Year 2, normal customer churn and regression to the mean would very likely erode their share, potentially **reversing the finding entirely**. The recommendation to invest in named account managers for these accounts rests on this shaky foundation.
>
> This is the **only critical finding** in the report, and it's rated that way because the conclusion could flip direction — not just weaken — once the method is corrected.
>
> ### Concrete remediation steps
>
> 1. **Redefine the cohort on Year 1 data only.** Identify the top 10% of customers by revenue earned exclusively in the first 12-month window (Dec 2009 – Nov 2010). Lock that list before touching Year 2 data.
> 2. **Measure that locked cohort's performance in Year 2.** Take those same customer accounts and calculate their revenue share and growth rate in the second 12-month window (Dec 2010 – Nov 2011) — without allowing any Year 2 spending to influence who is in the group.
> 3. **Report both outcomes side by side.** Show the original (full-period) result alongside the corrected (Year-1-defined) result so leadership can see how sensitive the "stable, growing core" story is to the methodology.
> 4. **Soften the recommendation pending the rerun.** Until the corrected analysis is complete, the advice to concentrate investment on named account management for these accounts should be framed as a hypothesis to test, not a confirmed strategic direction.
>
> The underlying data is all there — this requires a re-run of the cohort comparison, not new data collection.

Read: exactly what the per-finding button should produce. Plain-English mechanism ("you've constructed one by definition"), the technical name for it, an explicit severity rationale that matches PRD 5 ("could flip direction, not just weaker"), and four remediation steps that are copy-pasteable into an analytics tool. Slightly over-strong in one place ("mathematically guaranteeing that those people spent a lot in *both* years" is not strictly true; two-year totals can be dominated by one year), but the direction of the argument is right. Compared with case 07's per-finding turn on Haiku's report, this one is longer and more structured; same quality tier.
