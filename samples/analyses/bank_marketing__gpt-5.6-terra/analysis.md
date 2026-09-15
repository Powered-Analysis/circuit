# Term-Deposit Telemarketing Analysis  
**Dataset:** 41,188 outbound calls, May 2008–November 2010  
**Overall subscription rate:** **11.3%** (4,640 subscriptions)

## Executive summary

The clearest drivers of term-deposit subscription are **previous campaign engagement**, **contact channel**, **number of attempts**, and the **economic/campaign timing environment**. Demographics matter, but much less than behavioral history and how the call is executed.

The most valuable audience is clients who had a **successful previous campaign outcome**: they subscribed on **65.1%** of calls, versus **8.8%** for clients with no earlier contact history. Cellular calls converted at **14.7%**, nearly three times the **5.2%** rate for telephone calls. Conversion also falls steadily as repeat attempts accumulate: from **13.0% on the first attempt** to **5.5% at six or more attempts**.

A pre-call propensity model—deliberately excluding call duration because it is not known until after the conversation—achieved good discrimination (cross-validated AUC **0.79**). Historically, the top half of calls ranked by that model converted at **18.3%**, versus 11.3% overall; the top quarter converted at **30.3%**. That is evidence that a disciplined targeting/routing approach can materially improve efficiency.

**Recommended next-quarter approach:** prioritize prior responders, default to cellular, cap repeated attempts, and score/rank the list before calling. A realistic near-term objective is to raise conversion from **11.3% to roughly 18%** for the prioritized half of the call list—about a **7 percentage-point / 63% relative lift**. A very selective top-quarter program could approach **30%**, but would naturally operate at lower volume and should be validated with a controlled test.

![Historic conversion rates by key call factors](figures/term_deposit_key_rates.png)

---

## 1. What drives subscription?

### 1) Previous campaign outcome is the strongest actionable signal

| Previous campaign status | Calls | Subscription rate |
|---|---:|---:|
| Previous campaign successful | 1,373 | **65.1%** |
| Previous campaign failed | 4,252 | **14.2%** |
| No previous campaign/contact | 35,563 | **8.8%** |

Clients reached very recently in an earlier campaign were also highly responsive: clients with a prior contact within **7 days** converted at **65.8%** (1,177 calls), and those contacted **8–30 days** earlier converted at **57.1%** (338 calls). These groups overlap substantially with prior campaign success, so they should not be treated as independent effects—but they reinforce the same conclusion: **recent, positive engagement is highly valuable.**

This is the principal opportunity for next quarter: build a dedicated reactivation list from prior responders and recent engaged contacts. These clients should receive the best agents, prompt follow-up, and the preferred contact channel.

### 2) Channel matters materially

| Contact channel | Calls | Subscription rate |
|---|---:|---:|
| Cellular | 26,144 | **14.7%** |
| Telephone | 15,044 | **5.2%** |

Cellular conversion was **9.5 percentage points higher** than telephone and almost **2.8 times** the telephone rate.

This is an observational result, not a controlled experiment: channel availability and campaign timing may differ across clients. For example, telephone activity was concentrated in particular months. Still, the magnitude is large enough to justify making **cellular the default channel** and treating landline calling as a lower-priority, test-and-learn activity.

The weakest large group is **telephone contacts with no prior campaign history**: 14,641 calls (35.5% of all activity) converted at only **4.7%**. This is the clearest segment to sharply down-rank.

### 3) Repeated attempts show diminishing returns

| Calls made in current campaign, including this call | Calls | Subscription rate |
|---|---:|---:|
| 1 | 17,642 | **13.0%** |
| 2 | 10,570 | **11.5%** |
| 3 | 5,341 | **10.7%** |
| 4–5 | 4,250 | **8.7%** |
| 6+ | 3,385 | **5.5%** |

The first three attempts account for 79% of calls and convert much better than later attempts. At **six or more calls**, the conversion rate is below half the campaign average.

This does not prove that a sixth call *causes* low conversion—difficult-to-reach or uninterested clients naturally receive more attempts—but it is a strong efficiency warning. Use a cap and only continue beyond it when there is positive history or a high propensity score.

### 4) Client characteristics help prioritize, but should not be the sole basis for exclusion

Several descriptive segments stand out:

| Segment | Calls | Subscription rate |
|---|---:|---:|
| Age 65+ | 663 | **47.2%** |
| Under age 25 | 1,068 | **24.0%** |
| Retired | 1,720 | **25.2%** |
| Student | 875 | **31.4%** |
| University degree | 12,168 | **13.7%** |
| Blue-collar | 9,254 | **6.9%** |
| Services | 3,969 | **8.1%** |

The combined under-25 and 65+ group was only 4.2% of calls but converted at **32.9%**. Students and retired clients are therefore useful positive-priority markers.

However, age and occupation should be used carefully and in line with bank policy, fairness requirements, and local regulation. I would **not** create hard exclusions based only on demographic characteristics. The stronger, more defensible rules are prior campaign response, contactability/channel, and contact fatigue.

### 5) Economic and campaign timing matter

Subscription rates varied dramatically over the history of the file. For example, calls logged in the first fifth of the dataset converted at **3.1%**, compared with **30.8%** in the final fifth. The supplied macroeconomic variables also carry substantial predictive information.

That variation means economic conditions, offer design, list composition, and campaign phase matter greatly. It also means the historic rates should not be treated as guaranteed forecasts for next quarter. The propensity model should be refreshed before each campaign wave with current economic values and the most recent response data.

---

## 2. Which segments to prioritize—and which to stop calling?

### Priority order

1. **Previous campaign successes and recently engaged clients**  
   - Historic conversion: **65.1%** for previous successes.  
   - Make this a dedicated reactivation queue, preferably cellular-first.  
   - Follow up quickly while interest is current.

2. **Cellular contacts, especially on attempts 1–3**  
   - “Cellular + attempt 1–3” represents 21,740 calls (52.8% of the file) and converted at **15.8%**.  
   - This is a strong scalable core audience, not just a small niche.

3. **High-propensity clients from a pre-call score**  
   - Use prior outcome, recency, contact channel, previous attempts, age/job/education, month/day, and current economic indicators.  
   - Do **not** use duration in the pre-call score.

4. **Students, retired clients, under-25s and over-65s as positive routing features**  
   - These segments are attractive, but should augment—not replace—the behavioral score.

### Down-rank or suppress

- **Sixth and subsequent campaign attempts**, unless the client has a previous successful response or a high model score.  
  - Historic rate: **5.5%**.
- **Cold telephone/landline contacts with no previous campaign relationship.**  
  - Historic rate: **4.7%** across a very large volume.
- **Known credit-default clients** should be suppressed subject to bank policy; there were only three such records here, so this dataset cannot quantify the practical impact.
- Do not make hard “never call” rules for blue-collar or services clients solely from their historic average. Their rates are lower, but behavioral signals provide a better and fairer targeting basis.

As an illustration, calls that were either **telephone contacts or sixth-plus attempts** comprised **41.0%** of activity and converted at just **5.4%**. If those calls had simply been removed from the historical mix, the remaining calls would have converted at **15.4%**, rather than 11.3%. This comes at the cost of volume—those calls still generated 906 subscriptions historically—so the better approach is to redeploy capacity to new, higher-scored prospects rather than merely eliminate activity.

---

## 3. Does how and when we call matter?

### Day of week: a modest but usable effect

| Day | Subscription rate |
|---|---:|
| Thursday | **12.1%** |
| Tuesday | 11.8% |
| Wednesday | 11.7% |
| Friday | 10.8% |
| Monday | **9.9%** |

Shift flexible call capacity away from Monday and toward Tuesday–Thursday. The maximum observed difference is only **2.2 percentage points**, so this is a scheduling optimization, not a primary targeting lever.

### Month: strong historical variation, but treat it cautiously

Historical conversion was particularly high in March (50.5%), December (48.9%), September (44.9%), and October (43.9%). But those months had small samples—just 182 to 718 calls each—and their rates are intertwined with economic conditions and different campaign waves. May, by contrast, was the largest month (13,769 calls) and converted at 6.4%.

Use these figures for campaign planning, but do not assume the calendar itself causes the change. For next quarter, run a modest timing test by splitting otherwise similar scored leads across call windows and comparing conversion.

### Call duration: important diagnostically, not for targeting

Duration is highly associated with outcome:

| Duration | Subscription rate |
|---|---:|
| Under 1 minute | 0.0% |
| 1–2 minutes | 1.9% |
| 2–5 minutes | 7.8% |
| 5–10 minutes | 18.5% |
| 10+ minutes | 48.6% |

Subscribers had a median call length of **449 seconds** (7.5 minutes), compared with **164 seconds** (2.7 minutes) for non-subscribers.

But duration is known only after the call and is partly a result of client interest. It would be data leakage to use it for targeting, and it would be wrong to instruct agents simply to make calls longer. Instead, use it as a **conversation-quality diagnostic**: very short calls likely signal poor connection, poor opening, or immediate lack of fit. Coach agents on early qualification and value articulation, then measure whether more calls reach a meaningful conversation stage.

---

## 4. Recommended actions for next quarter

1. **Deploy a pre-call propensity score and call the top half first.**  
   In five-fold out-of-sample validation, the top 50% of ranked calls converted at **18.3%**—a **7.0-point lift** over the 11.3% baseline. The top 25% converted at **30.3%**, although that is a smaller, highly selective audience. Refresh the score each campaign wave.

2. **Create a “prior positive response” reactivation stream.**  
   Previous successes should receive rapid follow-up, cellular-first contact, and experienced agents. This group’s historic 65.1% rate makes it the highest-return use of call capacity.

3. **Make cellular the default; sharply reduce cold telephone calling.**  
   Move telephone-only/no-history contacts behind scored cellular prospects. Test any necessary telephone program against a cellular control group, because the historic difference may partly reflect list and timing differences.

4. **Adopt a three-attempt standard and a sixth-attempt stop rule.**  
   Allow attempts 4–5 only where the score is high or engagement history is positive. Suppress attempt 6+ by default.

5. **Use Tuesday–Thursday as the default calling window and monitor conversation quality.**  
   Treat duration as a post-call quality metric, not a targeting variable. Investigate short-call outcomes by agent, script, and list source.

## Expected lift

The most defensible planning estimate is:

- **Broad prioritized program (top 50% scored leads): ~18% conversion**, up from 11.3%  
  - **+7 percentage points**
  - **~63% relative improvement**
- **Highly selective program (top 25%): ~30% conversion**  
  - **+19 percentage points**
  - **~2.7× the historical average**

These are historical validation estimates, not guaranteed causal outcomes. They should be treated as targets for a next-quarter pilot with randomized holdout groups—especially for channel and attempt-cap changes. The likely business benefit is not only more efficient conversion, but also substantially fewer low-value calls and a better client-contact experience.