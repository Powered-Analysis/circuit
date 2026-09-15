# Case 07 chat

## Turn 1 — per-finding button on the Missing Data Critical card (auto-prompt: "Explain this finding — Missing Data (Critical): Truncated December 2011 distorts growth comparison. Include concrete remediation steps in your response.")

Response (~20 s, full):

> ## Missing Data (Critical): Truncated December 2011 Distorts Growth Comparison
>
> ### What the finding is saying
> The report's headline conclusion — "your business is contracting at -3.4%" — is built on an unequal comparison. The 2010 figure covers a full 12 months (£10.17M). The 2011 figure stops on December 9th, cutting off roughly the last three weeks of the year (£9.82M). Those missing 22 days aren't a quiet period — for a giftware business, mid-to-late December is peak season. The report's own data shows November 2010 alone generated £1.47M, so December is almost certainly in that same range. The £350K gap that produces the -3.4% decline could easily be erased — or reversed into growth — by those missing weeks.
>
> ### Why it's rated Critical
> This finding is Critical because it threatens the report's **central narrative**. The entire "business is contracting" story, the urgency behind the retention and acquisition recommendations, and the closing projection of continued decline all flow downstream from that -3.4% number. If the true full-year comparison shows flat or positive growth, the strategic priorities the report recommends could be solving the wrong problem entirely.
>
> ### Why it's also flagged by the Measurement reviewer
> This issue appears in **both** the Missing Data and Measurement reviews — the missing data reviewer focused on the gap created by the truncated window, while the measurement reviewer flagged it as an unequal yardstick problem. Both reach the same conclusion: the comparison is not apples-to-apples, and the result cannot be trusted as stated.
>
> ### Concrete remediation steps
> 1. **Compare like-for-like calendar windows.** Recompute 2010 revenue using only January 1–December 9 (matching the 2011 cutoff exactly), then re-run the year-over-year calculation. This is the cleanest fix and requires no new data — it's already in the dataset.
> 2. **Annualize the 2011 figure with a clear label.** Alternatively, scale the 9-day December 2011 partial to a full-month estimate (using the daily average from the available days or from the same period in 2010), clearly marking it as an estimate. State the assumption transparently.
> 3. **Update the narrative only after recomputing.** Do not retain the -3.4% figure or the "business is contracting" language until the corrected number is in hand. The direction of the result — growth vs. decline — is genuinely unknown until the comparison is made on equal footing.
> 4. **Recheck downstream recommendations.** Once the corrected growth figure is established, revisit the urgency and framing of retention, acquisition, and market-diversification recommendations that were justified by the contraction claim. If the business is actually flat or growing, the tone and prioritization of those recommendations should shift accordingly.

Read: the per-finding path works end to end (button -> templated prompt -> grounded answer). The answer cross-references the duplicate Measurement finding unprompted and keeps to the report's own numbers. One slip: "missing 22 days" and "the report's own data shows November 2010 alone generated £1.47M, so December is almost certainly in that same range" is the agent reasoning beyond the report (December 2010 is not stated), though the inference is reasonable.
