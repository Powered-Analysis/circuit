# Online Retail Business Review — Dec 2009 to Dec 2011

**Scope and method note:** I analysed all 1,067,371 transaction lines. I excluded 5,821 administrative lines that aren't real product sales (postage, bank charges, manual adjustments, samples, test rows — £57k net, immaterial) and treated invoices starting with "C" as cancellations. The data runs to **9 December 2011**, so December 2011 is a partial month (9 days) — I've flagged it wherever it would distort a comparison. 87.3% of sales revenue is tied to a registered Customer ID; the rest is walk-in/guest-style checkout and is excluded from customer-level analysis. Net product revenue after cancellations over the ~24-month window is **£19.23m**.

---

## 1. Revenue is highly concentrated — in the UK, in a small set of SKUs, and in a small set of customers

**By country:** the UK is essentially the whole business. Of £19.96m gross sales revenue, **United Kingdom = £17.09m (85.6%)**. The next four countries — EIRE (£0.63m), Netherlands (£0.55m), Germany (£0.39m), France (£0.32m) — together add only 9.4 points, and the top 5 countries cover 95% of revenue across 43 countries total. The revenue-share HHI by country is 7,352 (out of 10,000), i.e. very concentrated — comparable to a near-monopoly market structure. See `figures/revenue_by_country.png`.

**By product:** we carry 5,104 distinct SKUs, but it's a classic long tail. The top 100 SKUs (2% of the catalogue) generate **29.8%** of revenue; the top 20% of SKUs generate **80.5%**. Our five biggest earners are REGENCY CAKESTAND 3 TIER (£344.6k), WHITE HANGING HEART T-LIGHT HOLDER (£267.1k), JUMBO BAG RED RETROSPOT (£185.6k), PAPER CRAFT LITTLE BIRDIE (£168.5k — but see the cancellations section, this one is misleading), and PARTY BUNTING (£149.2k).

**By customer:** among the 5,853 customers we can identify, revenue is sharply concentrated — the **top 1% of customers (59 accounts) drive 32.1%** of known-customer revenue, the top 5% (293 accounts) drive 52.0%, and the top 10% (586 accounts) drive 63.9%. Just 23% of customers account for 80% of revenue (see `figures/customer_pareto.png`). Our single biggest customer, ID 18102, generated £608.8k alone; the top 10 customers combined generated £2.79m — roughly 14% of all known-customer revenue.

**What this means:** this is a wholesale-skewed B2B book wearing a consumer-retail label. A small number of large accounts and a compact core catalogue carry the business. That's efficient to serve but fragile — losing even 5-10 of our largest accounts, or a stockout on 1-2 hero SKUs, would visibly dent revenue. It also means country diversification and mid-tier customer growth are the biggest untapped levers (see §4).

---

## 2. Cancellations are a manageable ~3.7% of revenue, but heavily concentrated in a handful of large, anomalous orders — not a broad quality problem

Overall, cancelled revenue was **£732.7k against £19.96m gross sales — 3.67%**. That's a normal level for a mixed retail/wholesale book and not, on its own, a red flag. However, two things are worth leadership's attention:

**It's driven by a small number of large, single-order write-offs, not systemic returns.** The #1 "problem" product, PAPER CRAFT LITTLE BIRDIE, shows £168.5k in cancelled revenue — but that's almost entirely one customer (ID 16446) placing a single £168.5k order in May 2011 and cancelling essentially all of it (£168.47k, a 99.998% cancel rate on their account) seven months later in December. Customer 12346 shows the same pattern: one large order, almost fully reversed (99.8% cancel rate). These look like one-off large-order mistakes or reversed bulk deals, not defective-product returns. **The top 10 cancelling customers account for 50.8%** of all cancelled revenue — this is a small-accounts problem, not a broad one. I'd recommend account management follow up individually with these ~10 customers to understand the root cause (order entry errors? credit terms? buyer's remorse on bulk orders?) rather than launching a catalogue-wide quality investigation.

**By country, cancellation rates vary a lot, though most non-UK volumes are too small to be statistically meaningful.** USA (26.3%) and Spain (13.1%) stand out, but on tiny bases (£7.9k and £98.6k of sales respectively). The UK, which is 96%+ of gross volume by any of these measures, runs a cancellation rate of **3.79%** — right at the portfolio average, i.e. our core market isn't the problem.

**There's a real timing/data anomaly to flag:** December 2011's cancellation rate spikes to **28.3%** of that month's sales, and January 2011 also spiked to 13.6% (vs. a typical 1.5–4% baseline — see `figures/monthly_cancel_rate.png`). Both are driven by large single-account cancellations landing in an otherwise-quiet period (partial month in Dec-11's case), so treat these two data points as noise from a handful of large orders rather than a genuine trend break. Excluding those two anomalous months, the underlying monthly cancellation rate is stable in the 1.3–6.5% band.

**Bottom line:** cancellations are not costing us materially at the portfolio level, and there's no evidence of a systemic product-quality or fulfilment issue. The action item is narrow: put the ~10 largest cancelling accounts under account-management review, and add an order-confirmation step for single orders above roughly £5k (a threshold that would have caught both anomalies here) to prevent large-order reversals in the first place.

---

## 3. Our top customers are a stable, growing core — but overall customer growth has plateaued

**The top decile is genuinely the business.** The top 10% of customers by lifetime revenue (586 of 5,853 accounts, each having spent ≥£5,503) generate **63.9%** of all known-customer revenue. Critically, this isn't a shrinking legacy group — comparing two clean 12-month windows (Dec-09–Nov-10 vs Dec-10–Nov-11 revenue, avoiding partial Dec-11 data) shows this cohort's share held steady, actually rising slightly from 63.3% to 63.9% of the window, with the group's own revenue up **+3.3% YoY** — modestly ahead of the (still positive) **+2.3% overall YoY revenue growth** across the two windows (£8.36m to £8.56m). See `figures/top_decile_revenue_trend.png` — the blue "top decile" band tracks the same seasonal shape as total revenue and doesn't erode over time.

**Top customers are also more loyal, not just bigger:** only **12.3%** of top-decile customers have gone quiet for 90+ days (as of the data's end date), versus **50.6%** of the full customer base. Recency for the top decile is a median of just 15.5 days since last order. That's a healthy, engaged group.

**The concern is at the acquisition funnel, not the top.** New-customer acquisition has fallen off sharply from its Dec-2009/2010 launch-year peak. We added **375, 326 and 441 new customers** in Sep/Oct/Nov 2010 respectively, but by 2011 a typical month brought in only **100–200** new customers (see `figures/new_customers_by_month.png`) — roughly half the 2010 run-rate, even excluding the obviously depressed launch and partial-data months. Total monthly active customers similarly show no clear upward trend across 2011 versus 2010 once you control for the seasonal Nov/Dec peak. The overall repeat-purchase rate is a healthy **72.3%** of customers placing more than one order — so retention of people we do acquire is fine; **the problem is we're bringing in meaningfully fewer new customers than in year one.**

**Bottom line:** revenue growth (+2.3% YoY) is currently being carried almost entirely by our existing top-decile accounts spending a bit more, not by a growing customer base. That's a sustainable pattern only if those large accounts keep growing indefinitely — a risky assumption given how concentrated they already are (§1).

---

## 4. Five actions for next year

1. **Protect and grow the top-decile core, deliberately.** These 586 accounts drive 64% of revenue and are the reason we grew at all this year. Assign them (or at minimum the top ~100) to named account managers with quarterly check-ins, and build an early-warning report that flags any top-decile customer whose 90-day order value drops materially — recency data shows most disengagement is detectable well before an account goes fully dark.

2. **Fix new-customer acquisition — it's down roughly 50% from the 2010 run-rate.** Since repeat-purchase rate (72.3%) shows we retain who we get, the constraint is top-of-funnel, not funnel leakage. Increase acquisition spend/campaigns ahead of the Sep–Nov seasonal peak (historically our strongest new-customer months), and consider a wholesale-focused acquisition channel given how B2B-skewed our best customers already look.

3. **Reduce country concentration risk.** At 85.6% UK revenue and a country HHI of 7,352, a single regulatory, logistics, or demand shock in the UK could hit the whole business. EIRE, Netherlands, Germany and France are already proven, low-single-digit-percent markets with reasonable cancellation rates (Germany's is actually the lowest of any major market at 2.3%) — a modest, targeted push (localized marketing, faster shipping) into these four could plausibly move the needle from ~14% to ~20% of revenue without new market risk.

4. **Put an order-confirmation control on large single orders (>£5k).** This one change would have prevented the two biggest cancellation events in the dataset (£168.5k and £77.2k, both single orders reversed months later) and would materially reduce the "spiky" cancellation months that make monthly revenue harder to forecast. Pair it with proactive account-management outreach to the 10 accounts responsible for 51% of all cancelled revenue.

5. **Double down on the proven top-20 SKUs, and prune or repackage the long tail.** 100 SKUs (2% of the catalogue) already deliver 30% of revenue; ensure these are never out of stock and feature them prominently in acquisition marketing. Conversely, the bottom 80% of SKUs contribute under 20% of revenue — review this tail for rationalization (reduces working-capital and warehousing cost) rather than treating catalogue breadth as inherently valuable.

**Figures referenced:** `figures/revenue_by_country.png`, `figures/customer_pareto.png`, `figures/monthly_cancel_rate.png`, `figures/top_decile_revenue_trend.png`, `figures/new_customers_by_month.png`.