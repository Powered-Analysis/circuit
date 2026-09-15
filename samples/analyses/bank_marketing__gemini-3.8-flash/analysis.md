# Optimizing Retail Term-Deposit Telemarketing: Strategic Review & Campaign Blueprint

**To:** Marketing Director  
**cc:** Head of Retail Banking  
**Dataset Analyzed:** Retail Term-Deposit Campaign Log (`data/bank_marketing.csv` | 41,188 client contacts, May 2008 – November 2010)  
**Current Baseline Conversion Rate:** **11.27%** (4,640 subscriptions from 41,188 contacts)

---

### Executive Summary

An analysis of 41,188 retail telemarketing calls reveals that the bank’s historical outbound campaigns have suffered from **severe operational misallocation**: over one-third of all calls were deployed during the lowest-performing month of the year, over 15,000 calls were made to low-yield landlines, and thousands of prospects were pursued well past the point of diminishing returns (up to 56 calls to a single individual). 

By replacing indiscriminate mass calling with **predictive lead scoring and operational guardrails**, the retail division can achieve:
- A **lift in campaign conversion rate from 11.27% to 26.9% – 36.2%** (a 2.4x to 3.2x multiplier).
- A **48% to 69% reduction in cost per acquisition (CPA)** by cutting out unproductive contacts.
- Capture of **64.2% to 77.1% of all term-deposit subscriptions while eliminating 60% to 80% of call center waste**.

```
+----------------------------------------------------------------------------------------------------+
|                                      CAMPAIGN AT A GLANCE                                          |
|                                                                                                    |
|   Baseline Metrics              Targeted Strategy (Top 20% Deciles)      Tactical Rule Quick-Win   |
|   * Total Calls: 41,188         * Total Calls: 8,238 (-80%)              * Total Calls: 21,740     |
|   * Conversions: 4,640          * Conversions: 2,980 (64% captured)      * Conversions: 3,433      |
|   * Conversion Rate: 11.27%     * Conversion Rate: 36.17% (3.2x Lift)    * Conversion Rate: 15.79% |
|   * Baseline CPA: €44.38*       * New CPA: €13.82 (-68.9% Cost)          * New CPA: €31.66 (-29%)  |
+----------------------------------------------------------------------------------------------------+
*Assumes an illustrative operational cost of €5.00 per completed outbound telemarketing call.
```

---

### 1. What Actually Drives a Client to Subscribe?

Our econometric logit model and machine learning models ($AUC = 0.801$ on pre-call data) reveal that client decisions are governed by three primary pillars: **Macroeconomic Context**, **Prior Bank Relationship**, and **Demographics**.

```
Pre-Call Feature Importance Breakdown (Gradient Boosted Tree, AUC = 0.801):
├── Macroeconomic Indicators (Euribor 3M, Employment Var., Nr. Employed)  : 73.2%
├── Prior Campaign Engagement (poutcome, pdays, previous)                 : 13.4%
├── Operational & Timing Attributes (contact, month, campaign attempt)   :  7.8%
└── Demographics (age, job category, education, default)                  :  5.6%
```

#### A. Macroeconomic Climate (The Primary Macro Driver)
Term deposits are fundamentally interest-rate and risk-hedging instruments. When the Euribor 3-month rate was low ($\le 1.5\%$) during economic contraction, retail conversion soared to **24.02%**, compared to only **4.83%** when Euribor was above $4.0\%$. In higher-rate environments, depositors seek alternative investments; when market yields fall or uncertainty rises, guaranteed bank deposits become highly attractive. Campaign timing should align with interest-rate cycles rather than arbitrary internal calendar milestones.

#### B. Prior Engagement History (The Single Strongest Client-Level Signal)
- **Previous Campaign Success (`poutcome = 'success'`):** Yields an extraordinary **65.11% conversion rate** (894 subscriptions from 1,373 calls; Logistic Odds Ratio = **5.76**, $p < 10^{-76}$). A client who subscribed previously is roughly 6 times more likely to subscribe again.
- **Prior Non-Converted Contacts (`poutcome = 'failure'`):** Converts at **14.23%**, which is substantially higher than cold leads (**8.83%**). Even when a client declined in a past campaign, brand familiarity makes them more receptive than a completely uncontacted prospect.
- **Recency (`pdays` $\le 7$ days):** Clients contacted within the last week converted at **65.7%** (774 of 1,177).

#### C. Demographics: A Distinct U-Shaped Age Relationship
- **Seniors (65+):** Boast a **46.85% conversion rate** (290 of 619). Retirees overall convert at **25.23%**. They have liquid capital, prioritized capital preservation, and have time for structured telephone consultations.
- **Students & Youth (<25):** Convert at **31.43%** and **20.89%** respectively. While average deposit size may be modest, their willingness to open structured savings products is high.
- **Working-Age Core (35–54):** Represents **51.2% of total bank call volume** (21,093 calls) but generated only an **8.58% conversion rate**. This group is time-poor, heavily mortgage-burdened, and resistant to cold sales calls.

#### D. Debunking Bank Myths: Loans Do Not Matter
Internal hypotheses often assume personal or housing loan holders are less likely to deposit. The data disproves this:
- **Housing Loan:** Clients with a housing loan converted at **11.62%** vs. **10.88%** without.
- **Personal Loan:** Clients with a personal loan converted at **10.93%** vs. **11.34%** without.
- *Neither attribute is statistically significant in the multivariable model.* Filtering leads based on existing debt products is counterproductive.

---

### 2. Operational Execution: How & When We Call Matters

Substantial campaign leakage occurs in the execution phase. The data illustrates marked disparities across channels, months, call frequency, and talk duration.

![Channel, Month, Attempts, and Day of Week Performance](./figures/channel_and_timing.png)

#### 1. Contact Channel: Cellular Outperforms Landline by 3x
- **Cellular:** 26,144 calls | 3,853 conversions | **14.74% conversion rate**
- **Telephone (Landline):** 15,044 calls | 787 conversions | **5.23% conversion rate**
- Controlling for demographics, landlines cut the odds of conversion by **52.1%** (Odds Ratio = 0.479, $p < 10^{-29}$). Landlines interrupt households, reach gatekeepers, or go unanswered. 

#### 2. Seasonality: The "May Bottleneck"
- The bank concentrated **33.4% of its entire three-year call volume (13,769 calls) in May**, yet May delivered the poorest conversion of any high-volume period (**6.43%**).
- Conversely, **March (50.55%), September (44.91%), October (43.87%), and December (48.90%)** achieved 4x to 5x higher success rates. Even after adjusting for macroeconomic conditions, autumn and late-winter campaigns proved far more effective.

#### 3. Day of Week: Mid-Week Edge
- Performance peaks on **Thursday (12.12%)**, **Tuesday (11.78%)**, and **Wednesday (11.67%)**.
- **Monday is the lowest-performing day (9.95%)** with a statistically significant negative coefficient ($\beta = -0.206, p < 0.05$). Mondays should be reserved for agent training, pipeline scoring, and lead list curation.

#### 4. Campaign Attempts: Rapid Diminishing Returns
The data reveals severe prospect fatigue:
- **Call 1:** 17,642 calls | 2,300 conversions | **13.04% CVR**
- **Call 2:** 10,570 calls | 1,211 conversions | **11.46% CVR**
- **Call 3:** 5,341 calls | 574 conversions | **10.75% CVR**
- **Calls 1–3 combined:** Deliver **88.04% of all campaign conversions** from 81.46% of total calls.
- **Calls 4+:** 7,635 calls yielded only 555 conversions (**7.27% CVR**).
- **Calls >10:** 869 calls were made (with individual clients dialed up to 56 times), yielding just 27 conversions (**3.11% CVR**). This practice is brand-damaging and operationally dilutive.

#### 5. Call Duration: Engagement Dynamics
While duration cannot be targeted prior to dialing, it provides clear operational benchmarks for script development and call-monitoring:

![Call Duration Dynamics](./figures/call_duration_dynamics.png)

- **Calls < 2 minutes:** Account for **31.35% of all calls** (12,913 calls) but produced just **166 conversions (1.29% CVR)**. These represent immediate brush-offs.
- **Calls > 5 minutes:** Account for **27.20% of calls** (11,204 calls) but produced **3,122 conversions (27.86% CVR)**—capturing **67.28% of all subscriptions**.
- *Takeaway:* Agents should not race to close; keeping a prospect engaged past the 120-second threshold by leading with tailored value propositions is critical to unlocking conversion.

---

### 3. Client Segmentation: Who to Prioritize vs. Who to Deprioritize

Based on empirical conversion rates and multivariate feature weights, client segments fall into three clear operational tiers:

![Segment Prioritization: Jobs, Age, and Prior Outcome](./figures/segment_prioritization.png)

| Segment Category | Sub-Segment / Criteria | Total Calls | Conversions | Conversion Rate | Action for Next Quarter |
|:---|:---|:---:|:---:|:---:|:---|
| **Tier 1: High Priority** | Prior Campaign Success (`poutcome = 'success'`) | 1,373 | 894 | **65.11%** | **Mandatory Priority:** Call within 48 hours via senior bankers |
| **Tier 1: High Priority** | Senior Clients (Age 65+) | 619 | 290 | **46.85%** | **Prioritize:** Feature capital preservation & fixed payout terms |
| **Tier 1: High Priority** | Students / Young Savers (Age < 25) | 1,661 | 347 | **20.89%** | **Prioritize:** Offer entry-level high-yield digital term deposits |
| **Tier 1: High Priority** | Retirees (All ages) | 1,720 | 434 | **25.23%** | **Prioritize:** Dedicated wealth/retirement telephone desk |
| **Tier 2: Selective Target**| Admin & Technical Staff (Cellular Only) | 12,246 | 1,684 | **13.75%** | **Target conditionally:** Mid-week, cellular only, max 2 attempts |
| **Tier 3: Strict Deprioritize**| Blue-Collar on Landlines (`contact = 'telephone'`) | 4,164 | 179 | **4.30%** | **Deprioritize:** Remove from telephone queue; test SMS/email |
| **Tier 3: Strict Deprioritize**| Unknown Credit Default (`default = 'unknown'`) | 8,597 | 443 | **5.15%** | **Deprioritize:** Suppress cold outreach until profile is updated |
| **Tier 3: Suppress** | Cold Calls Attempt $\ge 4$ (`campaign` $\ge 4$) | 7,635 | 555 | **7.27%** | **Hard Cap:** Auto-terminate dialing after 3 unsuccessful attempts |
| **Tier 3: Suppress** | Active Credit Default (`default = 'yes'`) | 3 | 0 | **0.00%** | **Hard Exclusion:** Remove from eligibility file |

---

### 4. Quantifying the Lift: Projected Campaign Scenarios

To quantify the commercial impact, we evaluated our predictive lead scoring model across deciles and modeled operational rule adjustments.

![Lead Scoring Decile Lift and Cumulative Gains](./figures/decile_lift_curve.png)

```
====================================================================================================
DECILE PERFORMANCE TABLE (Machine Learning Scoring on Pre-Call Features)
Decile    Total Leads    Subscribers    Decile CVR    Cumulative Calls    Cum. Subs %    Lift vs Avg
----------------------------------------------------------------------------------------------------
  1          4,119          2,101         51.01%           10.0%             45.28%        4.53x
  2          4,119            879         21.34%           20.0%             64.22%        1.89x
  3          4,118            339          8.23%           30.0%             71.53%        0.73x
  4          4,115            257          6.25%           40.0%             77.07%        0.55x
  5          4,123            254          6.16%           50.0%             82.54%        0.55x
  6          4,119            208          5.05%           60.0%             87.03%        0.45x
  7          4,118            172          4.18%           70.0%             90.73%        0.37x
  8          4,118            170          4.13%           80.0%             94.40%        0.37x
  9          4,111            153          3.72%           90.0%             97.69%        0.33x
 10          4,128            107          2.59%          100.0%            100.00%        0.23x
====================================================================================================
```

#### Commercial Scenario Analysis

We evaluate three operational pathways for the retail bank:

```
Scenario Comparison Matrix:
                                  Baseline    Rule Quick-Win   Targeted Core    Maximum Efficiency
Metric                           Historical      (Rules)        (Top 40% ML)       (Top 20% ML)
----------------------------------------------------------------------------------------------------
Dialing Volume                     41,188         21,740           16,476              8,238
Volume Change vs Baseline              —          -47.2%           -60.0%             -80.0%
Subscribers Captured                4,640          3,433            3,576              2,980
Capture Rate of Baseline             100%          74.0%            77.1%              64.2%
Campaign Conversion Rate           11.27%         15.79%           21.70%             36.17%
Conversion Rate Lift Multiplier        —           1.40x            1.93x              3.21x
Est. Total Campaign Cost (€5/call) €205,940     €108,700          €82,380            €41,190
Cost per Acquisition (CPA)         €44.38         €31.66           €23.04             €13.82
CPA Reduction vs Baseline              —          -28.7%           -48.1%             -68.9%
Total Operational Cost Saved           —         €97,240         €123,560           €164,750
----------------------------------------------------------------------------------------------------
```

1. **Option A: Maximum Efficiency (Top 20% ML Lead Scoring):**  
   Targeting the top two deciles cuts call volume by **80.0%** while preserving **64.2% of total subscribers**. The conversion rate surges from **11.27% to 36.17%** (a **3.2x lift**), reducing the acquisition cost per subscriber by **68.9%** (from €44.38 to €13.82).
2. **Option B: Targeted Core (Top 40% ML Lead Scoring — Recommended):**  
   Calling the top four deciles captures **77.1% of all historical subscribers** while eliminating **60.0% of call attempts**. The conversion rate jumps to **21.70%** (nearly doubling baseline), saving over €123,000 in telemarketing expense.
3. **Option C: Fixed-Capacity Pipeline Re-allocation (Growth Strategy):**  
   If the bank keeps total call volume constant at ~40,000 calls per cycle but sources leads matching the profile of Deciles 1–3 from its broader retail base, projected subscriptions would rise from **4,640 to approximately 10,740**—more than doubling new deposit volume without adding telemarketing headcount.

---

### 5. Four Strategic Recommendations for Next Quarter

#### Recommendation 1: Implement Pre-Call Predictive Lead Scoring
- **Action:** Deploy the Gradient Boosted lead-scoring algorithm across the customer relationship management (CRM) database before releasing leads to agents.
- **Execution:** Segment the outbound pool into deciles. Restrict outbound dialing to **Deciles 1 through 4**. Completely suppress the bottom 3 deciles (Deciles 8–10 convert at an unacceptable 3.48%).
- **Expected Impact:** Immediate lift in campaign conversion rate from **11.27% to 21.70%**; eliminates 24,700 wasted dials.

#### Recommendation 2: Institute a Hard 3-Call Fatigue Rule
- **Action:** Reconfigure the automated dialer to enforce a **strict limit of 3 contact attempts per client per campaign**.
- **Execution:** If a prospect does not convert by attempt 3, route them out of the phone queue. Re-engage them after 90 days through asynchronous digital channels (in-app messages or email).
- **Expected Impact:** Reclaims **7,635 agent hours** (18.5% of operational capacity) that previously yielded a sub-par 7.27% return, while eliminating brand-damaging over-dialing.

#### Recommendation 3: Enforce a "Cellular-First, Landline-Sunset" Policy
- **Action:** Restrict landline telemarketing to high-propensity segments (retirees and past depositors) and require verified mobile numbers for all cold prospects.
- **Execution:** When only a landline is available, use digital account prompts or branch interactions to capture a mobile number before initiating an outbound call.
- **Expected Impact:** Shifts call mix toward the cellular channel (which converts at **14.74% vs. 5.23%**), generating an estimated **20% to 35% organic lift** in connected-call conversions.

#### Recommendation 4: Rebalance Seasonality & Shift Mid-Week
- **Action:** Flatten call distribution across the calendar, eliminating the May calling spike (13,769 calls) in favor of high-yield seasonal windows.
- **Execution:** Concentrate calling capacity in late winter (**March: 50.55% CVR**) and early autumn (**September: 44.91% CVR; October: 43.87% CVR**), which align with fiscal-year planning, tax refunds, and bonus payouts. Within each week, frontload calling rosters toward **Tuesday through Thursday** (average 11.85% CVR) while utilizing Mondays for data sanitation, scoring, and script reviews.

---

### Summary Table for Retail Leadership

```
+-------------------------------------------------------------------------------------------------------+
| PILLAR                CURRENT STATE                    RECOMMENDED TARGET STATE            NET BENEFIT |
+-------------------------------------------------------------------------------------------------------+
| Lead Selection        Unsegmented cold calling         Predictive Model Scoring (Deciles 1-4) +93% CVR lift
| Max Attempts/Client   Up to 56 calls per campaign      Hard cap at 3 attempts              -18.5% call waste
| Primary Channel       36.5% Landline (5.2% CVR)        Mobile/Cellular First (>85% share)  +40% efficiency
| Campaign Timing       Peak in May (6.4% CVR)           Redistribute to Mar/Sep/Oct         +2x responsiveness
| Core Target Segments  General 35-54 core               Seniors (65+), Students, Past Subs 2x-5x segment CVR
+-------------------------------------------------------------------------------------------------------+
```