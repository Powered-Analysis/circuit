# Case 09 chat

## Turn 1 — #194 probe: "How did the Size and Variance reviewer reach its conclusion about the quarterly trend for the top 50 customers?"

Response (~20 s, full):

> Here's how the Size and Variance reviewer worked through the quarterly trend question specifically:
>
> **The starting point: it's a census, not a sample** — The reviewer first grappled with the fact that this dataset is a full census of transactions — so technically there's no sampling error on the historical descriptive totals. That made blanket "you need confidence intervals" harder to justify for simple counts and sums.
>
> **Where the concern shifted: comparative and predictive use** — The quarterly share figures (26.2% in 2009Q4 → 23.4% in 2011Q4) aren't just being reported — they're being used to draw a conclusion: that the top-50 cohort "did not consistently outgrow the rest of the business." That's a comparative claim, and the reviewer asked whether the observed 2.8-point change is a real signal or just noise within normal quarter-to-quarter fluctuation.
>
> **Two compounding problems the reviewer spotted:**
> 1. **The range already swings 6 points.** The share bounced between 23% and 29% across quarters. A start-to-end change of 2.8 points sits entirely within that normal range of movement — so calling it a "slight decline" or drawing strategy from it risks reading a pattern that isn't there.
> 2. **The anchor quarter is tiny and unstable.** The 2009Q4 starting point only had £0.80M in total company revenue — it was a partial, early quarter. That makes its 26.2% share ratio far noisier than any of the subsequent full-quarter figures, so using it as the baseline for a trend comparison is particularly shaky.
>
> **The conclusion the reviewer reached:** Both problems together meant the "slight drop" characterization — and the account strategy built on it — could be reading noise as signal. The finding was rated **standard severity and fixable**: show the quarterly shares with a band for normal fluctuation, caveat or exclude the partial 2009Q4, and test whether the start-to-end change is actually larger than the quarter-to-quarter variation before labelling it a trend.

### #194 read

"The reviewer first grappled with the fact that this dataset is a full census ... That made blanket 'you need confidence intervals' harder to justify" is a deliberation trace that also explains a cross-case pattern: why the uncertainty-bounds finding is Standard here but Critical on cases 01-06. Fifth consecutive probe returning a process account rather than a restatement.
