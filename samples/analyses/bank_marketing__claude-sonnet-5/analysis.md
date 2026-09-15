# Term Deposit Campaign Analysis — Findings & Recommendations

**To:** Head of Retail
**From:** Marketing Analytics
**Data:** 41,188 telemarketing calls, May 2008 – Nov 2010, `bank_marketing.csv`
**Overall baseline:** **11.3% of calls resulted in a subscription** (4,640 "yes" out of 41,188 calls)

Chart reference: `figures/drivers_overview.png` (subscription rate by job, by month, by number of attempts, and by prior-outcome × channel).

---

## 1. What actually drives a subscription

I ran a logistic regression on pre-call information only (job, age, marital status, education, contact channel, month, day of week, prior campaign history, and the five macroeconomic indicators) — deliberately **excluding call `duration`**, since duration is only known *after* you've already made the call and can't be used to decide who to call. I also cross-checked with simple rate comparisons. Three factors dominate everything else:

**a) Prior relationship with the client is the single strongest signal.**
- Clients whose *previous* campaign ended in success: **65.1% subscribe** (n=1,373)
- Clients who failed in a prior campaign: 14.2% subscribe (n=4,252)
- Clients never contacted before (`pdays`=999, 96% of the base): only **8.8%** subscribe (n=39,673)
- Any prior contact at all (regardless of outcome) roughly **7x** the baseline: 63.8% vs 9.3%

This is by far the biggest lever we have: **warm leads convert 6–7x better than cold ones.**

**b) Life stage matters a lot, in a U-shape.**
- Students: 31.4% conversion (n=875); Retirees: 25.2% (n=1,720)
- Working-age adults (30–60): 8–11% conversion — the bulk of our volume (33k+ calls) but the weakest response
- Ages 60–70: 43.4% conversion; 70+: 47.9% conversion
- Ages 18–25: 20.9%
Students and retirees likely have simpler finances and more disposable/idle cash looking for a safe return — term deposits are a natural fit. Prime working-age, mortgage-and-loan-carrying adults are a much harder sell.

**c) Macroeconomic backdrop matters, but be careful reading "good months."**
`nr.employed`, `euribor3m`, and `emp.var.rate` are all strongly negatively correlated with subscribing (r ≈ -0.30 to -0.36) — in plain terms, **term deposits sell better when the economy is soft** (falling employment, falling interest rates elsewhere pushes savers toward guaranteed-return products) or, more precisely here, when the bank's *own* rates on offer via euribor-linked pricing were attractive. March, September, October, and December show eye-catching rates (45–51%), but caution: these are tiny, low-volume months (182–718 calls each, vs 13,769 in May) that were disproportionately follow-up waves on **already-warm leads** (15–26% of those calls were to clients with a prior "success," vs 2–4% in the big-volume months). So the month effect is partly a mix-shift artifact of *who* we called, not purely calendar timing — don't read "call more in December" as a standalone insight; read it as "we already knew to concentrate warm-lead follow-ups in low-volume windows, and it worked."

Other factors with modest but real effects: university-educated and single clients convert slightly better than average (13.7% and 14.0%); clients with a loan in default (`default`=yes) essentially never convert (0 of 3 — too small a sample to act on, but the "unknown"-default group also underperforms at 5.2% vs 12.9% for confirmed "no," suggesting undisclosed/uncertain credit status correlates with lower propensity). Housing loan and personal loan status showed almost no effect (10.9–11.6% across all groups) — **not worth segmenting on.**

---

## 2. Segments to prioritize vs. stop calling

**Prioritize:**
1. **Anyone with a prior campaign contact, especially a prior "success."** This is a 96%-untapped lever — only 1,515 of 41,188 calls (3.7%) went to previously-contacted clients. Build a standing "warm re-contact" list and call it every cycle before touching cold lists.
2. **Students and retirees, called on cellular.** Combined with age (≤25 or 60+) and cellular channel, this segment converts at **30.1%** (n=3,029) — nearly 3x baseline.
3. Secondary tilt toward university-degree and single clients when segments are otherwise similar.

**Stop / deprioritize:**
1. **Blue-collar, services, and entrepreneur clients on the landline channel with no prior success** — this segment converts at just **4.2%** (n=6,403) and represents ~15% of total calling effort. Reallocating this effort would free real capacity.
2. **Any client after the 5th contact attempt in the same campaign.** Conversion drops from 13.0% (attempt 1) to 6–8% (attempts 5–7) to under 5% (8+ attempts). Attempts ≥5 convert at just **6.1%** vs 12.0% for attempts 1–4 — diminishing returns turn negative fast.
3. Landline-only contacts generally: **5.2% conversion vs 14.7% on cellular** — nearly 3x worse.

---

## 3. Does how/when we call matter?

Yes, substantially, on three of the four dimensions:

- **Channel:** Cellular (14.7%) vs telephone/landline (5.2%) — a ~2.8x gap. This holds within every age group (e.g., seniors: 43.9% cellular vs 19.9% landline). **Channel is one of the most actionable levers we have and is fully in our control.**
- **Number of attempts:** Strong, consistent decay — 13.0% (1st attempt) → 11.5% (2nd) → 10.7% (3rd) → 7.5% (5th) → 3.6–6% (8+). Calling past 4–5 attempts is mostly wasted effort and risks annoying clients.
- **Call length:** Successful calls run far longer (median 449 sec) than unsuccessful ones (median 163 sec), and the bottom fifth of calls by duration (<89 sec) convert at only 0.5% vs 33.0% for the longest fifth (>368 sec). This is a real, strong relationship, but it's **a symptom, not a lever** — you can't decide call length in advance. Practically, it tells reps: a call that isn't developing into a real conversation within the first ~1–2 minutes is very unlikely to convert, so it's reasonable to allow reps to move on quickly from clearly disengaged prospects rather than pushing a fixed script length.
- **Month / day of week:** Day of week has almost no effect (9.9%–12.1% across Mon–Fri, a rounding-error-sized spread — not worth scheduling around). Month effects, as discussed above, are largely confounded with which leads were called, not an independent seasonal effect — treat with caution rather than as a scheduling rule.

---

## 4. Expected lift from acting on this

Three concrete, additive levers, each measured directly against the current base:

| Lever | Current | If applied | Approx. impact |
|---|---|---|---|
| Shift landline calls to cellular (or drop landline-only cold calling) | 36% of calls (15,044) on landline at 5.2% | Same clients reached via cellular at ~14.7% | Recovering even half this gap on landline volume adds roughly **+1.4 points** to blended rate |
| Cap attempts at 3–4 and redeploy freed capacity to warm leads / prioritized segments | 12% of calls (4,984) are 5th+ attempts at 6.1% | Redirect that capacity to warm-lead/prior-success calling at 65% | Reallocating ~5,000 calls' worth of effort at this conversion delta is worth **+1–2 points** on the blended rate, even after modest volume-side diminishing returns |
| Systematically build and re-contact a warm-lead list (previously contacted, esp. prior success) | Only 3.7% of calls go to previously-contacted clients | Expand warm-recontact program materially (e.g., 2-3x current volume) | Warm leads convert at 6–7x cold; even a modest expansion of this pool is the single highest-ROI move available |

**Bottom line estimate: a realistic, achievable near-term lift is from 11.3% to roughly 14–17% overall subscription rate (a 25–50% relative improvement)** by (1) reallocating landline effort to cellular, (2) enforcing a hard stop at 3–4 attempts per client per campaign, and (3) building a disciplined warm-lead re-contact pipeline — all without needing to increase total call volume. The biggest single number to remember: **prior-success clients convert at 65% vs 9% for cold clients** — that gap alone justifies restructuring the calling list architecture around lead warmth first, demographic segment second, and channel third.

### Recommendations (ranked)
1. **Build a warm-lead register** — track every client ever contacted and flag prior outcome; make re-contacting prior-success/prior-contacted clients the top-priority queue every quarter (currently only 3.7% of effort goes here despite a 6–7x conversion premium).
2. **Move landline-only prospects to cellular contact wherever a mobile number exists**; deprioritize pure-landline cold calling, especially for blue-collar/services/entrepreneur segments (currently converting at 4.2%).
3. **Enforce a 3–4 attempt cap per client per campaign** and redirect the freed call capacity toward the warm-lead list and priority demographics.
4. **Weight call lists toward students, retirees, and clients aged 60+** (20–48% conversion vs 8–11% for prime working-age adults); these are a small pool but punch far above their weight.
5. **Treat "favorable months" with skepticism** — don't set calendar-based targets off the raw month numbers, since they're confounded with who was called; instead let lead-warmth and segment drive the schedule, and revisit the seasonal question once warm-lead volume is scaled up enough to separate the two effects cleanly.