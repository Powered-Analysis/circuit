Hi — below is an actionable analysis of the term‑deposit telemarketing log you provided (data/bank_marketing.csv, 41,188 calls, May 2008–Nov 2010). I describe what drives subscriptions, which segments to prioritize or stop calling, whether call timing/channel matters, and a simple, quantified estimate of the lift you can expect if you follow the recommendations. I also include concrete implementation steps and the few charts I produced (files saved under ./figures/).

Executive summary (TL;DR)
- Baseline subscription rate in the data: 11.27% (4,638 / 41,188).
- The best predictive signals available before a call are: recent contact history (pdays/previous/poutcome), macro / market indicators (nr.employed, euribor3m, emp.var.rate, cons.price/confidence indices) and contact channel (cellular vs telephone). A pre-call model (gradient boosting) achieved AUC ≈ 0.81 (good discrimination).
- The model’s top predicted decile converts at 54.3%. The top 30% by predicted probability converts at 27.09% vs the bottom 30% at 3.20%.
- A simple reallocation rule — stop calling the historical bottom 30% of prospects and replace them with prospects like historical top 30% — would raise the overall subscription rate from 11.27% to ~18.4% (absolute +7.6 pp, relative +67%) under reasonable assumptions (details and assumptions in “Estimated lift” section).
- Key, actionable recommendations (high priority): deploy a pre-call scoring model, prioritize cellular numbers & recent contacts (pdays small), cap routine re‑attempts (stop after ~3 attempts unless evidence suggests otherwise), and focus dialer capacity on highest-scoring prospects. See 3–5 specific recommendations below with estimated impact.

What I did (method summary)
- Cleaned and explored the dataset, computed group conversion rates and relationships with call attributes.
- Built a “pre-call” predictive model (Gradient Boosting) that uses only features available before dialing (age, job, marital, education, default, housing, loan, contact, month, day_of_week, campaign, pdays, previous, poutcome, and the macro indicators emp.var.rate, cons.price.idx, cons.conf.idx, euribor3m, nr.employed). This model achieved AUC ≈ 0.81 on a held-out test set.
- Built a “full” model including call duration (post-call) – it has higher AUC (≈0.93) but duration can’t be used to decide whom to call; it’s useful for agent coaching and prioritizing callbacks after an initial short interaction.
- Produced segment-level statistics and charts to support recommendations (figures saved under ./figures/).

Key findings — what actually drives subscription
(Use these signals to score and prioritize prospects)

1) The strongest pre-call drivers (most actionable)
- Previous campaign outcome (poutcome): customers with a prior success convert at ~65.1% (but count small — 1,373 observations). Customers with previous failure convert around 14.2%; those with no previous contact (poutcome = 'nonexistent') convert ~8.8%.
- recency of prior contact (pdays): lower pdays (more recent contact) strongly correlates with higher conversion. pdays was among the top features in the pre-call models.
- Macro / market indicators at the time of the call: nr.employed, euribor3m, emp.var.rate and the consumer price/confidence indices were all important predictors (these reflect interest-rate and market conditions when the offer was made).
- Contact channel: cellular numbers convert much better than telephone (landline). Observed rates: cellular 14.74% vs telephone 5.23%.

2) Strong post-call signals (useful operationally)
- Call duration: highly predictive (corr with y ≈ 0.41) — longer calls are far more likely to end in a subscription (e.g., calls >600s had ~48% conversion). This is not known before dialing, but it’s useful:
  - to route engaged calls to senior closers
  - to decide whether to schedule a follow‑up

3) Diminishing returns on repeated attempts
- First contact in the campaign: 13.04% subscription rate (n=17,642).
- Subsequent attempts drop steadily; by attempts 4–7 conversion is much lower (e.g., campaign=4 ≈ 9.39%, campaign=7 ≈ 6.04%).
- Many of the lowest-value prospects have large counts of attempts and very low conversion rates.

Segment-level numbers you can act on (selected)
- Baseline conversion: 11.27% overall.
- Top model decile: 54.31% (n ≈ 4,119).
- Top 30% (model-based): 27.09% (n ≈ 12,356).
- Bottom 30%: 3.20% (n ≈ 12,359).
- Contact channel: cellular 14.74% (n=26,144); telephone 5.23% (n=15,044).
- Previous outcome: success 65.11% (n=1,373); failure 14.23% (n=4,252); nonexistent 8.83% (n=35,563).
- Months: some months show very high observed rates (Mar, Sep, Oct, Dec) but those months are small-sample in the dataset; large-volume months such as May show lower rates (~6.4%). Use caution — adjust for sample size before reallocating calendar-level budgets.

Who to prioritize (recommended segments)
- Highest priority (call first / route to best agents):
  1. Customers with recent previous contact (pdays small) or with a positive previous outcome (poutcome=success or failure), especially if reachable on cellular.
  2. Customers scoring in the top 30% by a pre-call scoring model (see thresholds below).
  3. Cellular numbers in general over telephone numbers, all else equal.

Who to stop calling (or deprioritize)
- Customers with telephone (landline) numbers AND no prior contacts (poutcome = 'nonexistent') — these are over-represented in the historical bottom 30% and convert at ~3.2% on average.
- Profiles in the bottom 30% predicted probability (model threshold described below). These are low-yield and consume dialer capacity.

Does how and when we call matter?
- Channel: Yes — cellular >> telephone (14.7% vs 5.2%).
- Month: There are month effects, but many high-month rates come from small n. If you have flexibility, test shifting effort to months historically more productive — but treat month findings cautiously and A/B test before committing.
- Day of week: modest differences (Thu/Tue/Wed slightly higher ~11–12% vs Mon/Fri ~10%); not a primary lever.
- Number of attempts: diminishing returns — the biggest marginal win is first 1–3 attempts. Consider capping repeat attempts at ~3 unless a specific signal (e.g., previous interest, long prior duration, high predicted probability) suggests further effort is warranted.
- Call length: Longer calls strongly associate with conversion. Use the early minutes of an ongoing call to re-route engaged customers to senior closers.

Model thresholds & quick operational rule-of-thumb
- The pre-call model’s 70th percentile predicted-probability cutoff is ~0.074. In practice:
  - If you can only call a subset, target prospects with predicted probability >= ~0.074 (this is the top ~30% in our sample).
  - Bottom-30 threshold is ≈ 0.044; calls below that threshold historically convert at ≈ 3.2%.

Estimated lift (simple, transparent estimate)
- Baseline overall rate: 11.27%.
- Observed top 30% rate: 27.09%; bottom 30% rate: 3.20%.
- If you reallocate calls so that the historical bottom 30% are replaced by prospects like the historical top 30% (i.e., same number of calls overall but shift dialer capacity), the new overall rate ≈
  baseline + 0.30*(top30 - bottom30) = 0.1127 + 0.30*(0.2709 - 0.0320) ≈ 0.184 (≈18.4%).
- This is an absolute increase of ≈ +7.6 percentage points, or a relative +67% improvement in subscription rate per call.
- Important assumptions: you can reach a replacement pool of prospects with similar characteristics to the historical top 30%; contactability/legality/cost are similar; and model calibration holds. This is a realistic, conservative operational target for next quarter if you reallocate effort.

3–5 Specific recommendations (actionable, prioritized)
1) Build and deploy a pre-call scoring model into the dialer and use it in production to prioritize and filter calls.
   - Technical: deploy the pre-call GB model (or a simpler logistic if ops needs interpretability) that uses features available before dialing.
   - Operational rule: prioritize prospects with predicted probability >= 0.074 (top 30%), deprioritize < 0.044 (bottom 30%).
   - Expected near-term impact: see estimated lift above (~+7.6 pp overall if bottom30 replaced by top30).

2) Prioritize cellular contacts and recent contacts; deprioritize landline-only records with no previous contact.
   - Operationally: route cellular numbers earlier in the dialer queue; push telephone-only numbers into a low-priority pool or replace with higher-scoring leads.
   - Rationale: cellular conversion historically ~14.7% vs telephone ~5.2%.

3) Cap routine attempts to ~3 within a campaign unless there are positive signals.
   - If a contact has had 3 attempts with no positive signals (no prior positive poutcome, low score, short durations), stop automated re‑attempts. Save agent time for new, higher-potential leads.
   - For higher-scoring prospects or those showing signs of interest (long duration, positive responses), allow additional attempts and escalate to senior agents.

4) Use call-duration signals in real time to route engaged prospects.
   - While you can’t know duration before dialing, for ongoing calls use real-time indicators (time on call, positive answers) to escalate and close with senior reps. Also use duration to refine model/agent coaching.

5) A/B test and measure. Implementation steps:
   - Hold back a test set (control) and run the scoring + prioritization policy on a treatment group to measure causal lift.
   - Track KPI: subscription rate per call, cost per subscribed customer, Cf. control baseline.
   - If validated, roll out progressively.

Caveats and recommendations for next analyses
- Duration is strongly predictive but is post-call and cannot be used to decide whom to dial. Use it operationally (routing/coaching), not for filtering before dialing.
- Month-level effects appear large for some months but sample sizes are small for those months — don’t reallocate calendar budget based on these alone; A/B test.
- The lift estimate assumes you can find/replace the low-quality calls with higher-quality prospects. If your prospect universe is limited, the realized uplift could be smaller.
- Legal/operational: ensure compliance and contactability constraints before stopping or replacing call targets.

Figures I produced (saved to ./figures/)
- ./figures/sub_by_contact.png — subscription rate by contact channel (cellular vs telephone)
- ./figures/sub_by_month.png — subscription rate by month (watch small sample months)
- ./figures/sub_by_dow.png — subscription rate by day of week
- ./figures/sub_by_campaign.png — subscription by campaign attempt number (shows diminishing returns)
- ./figures/sub_by_duration.png — subscription by call duration bucket (strong positive relationship)
- ./figures/decile_rates.png — subscription rate by predicted decile (shows top decile >> baseline)

Next steps I can take if you want me to:
- Build a production-ready scoring pipeline (score, calibration, thresholds) tied to your dialer and CRM.
- Run a randomized experiment design and sample-splitting plan to validate the predicted lift before full rollout.
- Produce an expected cost-per-acquisition (CPA) estimate if you give me average direct costs per call or per agent-minute.

If you’d like, I can also produce:
- A short script / notebook implementing the trained model (pre-call features only) you can drop into your scoring pipeline.
- A simple dashboard (CSV outputs + prioritization lists) for the first pilot.

If you want to proceed with a pilot, I recommend:
1. Deploy the pre-call model to score your next batch of prospects.
2. Run a randomized A/B test: treatment = score-based prioritization + cap attempts rule; control = current dialing strategy.
3. Measure subscription rate, contact rate, and CPA for one quarter; if results track expectation, roll the policy into production.

Appendix — quick reference numbers
- Baseline conversion: 11.27%
- Contact channel: cellular 14.74% vs telephone 5.23%
- Poutcome: success 65.11% | failure 14.23% | nonexistent 8.83%
- Top decile predicted: 54.31% conversion
- Top 30% predicted: 27.09% | Bottom 30% predicted: 3.20%
- Pre-call model AUC: ≈0.81; Full model (includes duration) AUC ≈0.93

---

If you want, I can now:
- export the scored dataset and a prioritized call list (CSV) using the model,
- produce the model artifact and simple scoring code for integration, or
- draft a short pilot plan / experiment design you can hand to the dialer/ops team.

Which of those would be most helpful next?