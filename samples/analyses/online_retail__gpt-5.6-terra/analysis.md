# QBR analysis: Online Retail, Dec 2009–9 Dec 2011

## Executive takeaways

1. **The business generated £19.43m of net commercial revenue** over the period, after £1.53m of cancellation credits. The UK is the business: **£16.53m, or 85.1% of net revenue**.
2. Revenue is **extremely concentrated by country but only moderately concentrated by product and customer**. The top five countries account for **94.9%** of sales; the top 100 identified customers account for **31.5%**.
3. **Cancellations are material and worsening:** credits rose from **5.8% of gross sales** in Dec 2009–Nov 2010 to **7.2%** in the comparable following year. However, over half of all cancellation value is in administrative/manual/fee codes, so this is as much a process and data-control issue as a product-return issue.
4. The customer base is not expanding: active registered customers were essentially flat year on year (**4,336 to 4,331**). The very largest accounts are growing, but the £10k+ account segment shrank slightly.
5. The most actionable growth plan is: protect and grow named wholesale accounts, fix high-value cancellation workflows, increase registration/CRM coverage, and deliberately expand proven overseas markets without becoming dependent on one buyer.

---

## Scope and method

I treated a line’s value as **Quantity × Price** in GBP. Invoices beginning with `C` were treated as cancellation/credit transactions. I excluded six `A`-prefixed accounting postings from commercial revenue analysis; these are bad-debt adjustments and one reversal with a net impact of **–£147.6k**. Including those postings, the dataset’s total net value is £19.29m.

To make the annual comparison fair, I compare:

- **Year 1:** 1 Dec 2009–30 Nov 2010  
- **Year 2:** 1 Dec 2010–30 Nov 2011  

The final nine days of December 2011 are included in the overall totals but not the year-on-year comparison.

This is sales-value analysis, not profitability analysis: no product costs, delivery costs, VAT treatment, or gross margin fields were supplied.

---

# 1. Where revenue comes from—and how concentrated it is

## Geography: UK-led, with a narrow international base

| Country | Net revenue | Share of total net revenue | Cancellation credits as % of gross |
|---|---:|---:|---:|
| United Kingdom | £16.530m | 85.1% | 7.4% |
| EIRE | £0.616m | 3.2% | 7.4% |
| Netherlands | £0.549m | 2.8% | 1.0% |
| Germany | £0.418m | 2.2% | 3.1% |
| France | £0.328m | 1.7% | 8.1% |
| Australia | £0.167m | 0.9% | 1.7% |

There are 43 countries in the data, but the **top five account for 94.9% of net revenue** and the top ten for **97.5%**. This makes the commercial exposure clear:

- The UK is the core business and deserves the bulk of retention, account-management, and merchandising focus.
- International trade is valuable but highly concentrated. In particular, **one Dutch customer (ID 14646) produced £523.3k**, equal to roughly **95% of Dutch revenue**.
- EIRE generated £615.5k from only **five registered customers**, another concentration risk.
- Germany and France look more scalable: they generated £418.0k and £328.2k respectively from **107 and 95 registered customers**, rather than relying on a single large buyer.

## Products: a broad catalogue, with a handful of proven heroes

The data contains 5,304 stock codes (and 5,655 stock-code/description combinations). Product revenue is much less concentrated than country revenue:

- Top 10 products: **8.9%** of net revenue
- Top 50: **19.5%**
- Top 100: **28.3%**
- Top 500: **61.4%**

The leading physical giftware lines by net sales were:

| Product | Net revenue | Cancellation rate on gross sales |
|---|---:|---:|
| REGENCY CAKESTAND 3 TIER | £327.8k | 4.9% |
| WHITE HANGING HEART T-LIGHT HOLDER | £253.5k | 3.6% |
| PARTY BUNTING | £147.9k | 0.8% |
| JUMBO BAG RED RETROSPOT | £146.7k | 1.4% |
| ASSORTED COLOUR BIRD ORNAMENT | £131.4k | 0.6% |
| PAPER CHAIN KIT 50’S CHRISTMAS | £121.7k | 1.2% |

These five hero products alone generated **£1.01m**, or **5.2% of total net commercial revenue**. They are clear candidates for availability protection, wholesale bundles, cross-sell placement, and seasonal campaigns.

Two cautions when interpreting the product table:

- **DOTCOM POSTAGE** is the second-largest net “product” at **£322.6k**; it is a service charge, not merchandise.
- **POSTAGE** contributed **£112.3k** net. These should be kept separate from product performance dashboards.

## Customers: meaningful wholesale concentration, but not a single-account business

There were **5,942 registered customer IDs** over the full period. Registered customers generated **£16.65m (85.7%)** of net commercial revenue; unregistered/blank-ID orders generated **£2.79m (14.3%)**.

Customer concentration is significant but manageable:

- Largest customer: **£598.2k**, or **3.1%** of total revenue
- Top 10 registered customers: **£2.71m**, or **13.9%** of all revenue
- Top 100: **£6.13m**, or **31.5%**
- Top 500: **£10.07m**, or **51.8%**

Top customers across the full period:

| Customer ID | Country | Net revenue | Invoices |
|---:|---|---:|---:|
| 18102 | UK | £598.2k | 153 |
| 14646 | Netherlands | £523.3k | 164 |
| 14156 | EIRE | £296.6k | 202 |
| 14911 | EIRE | £270.2k | 510 |
| 17450 | UK | £233.6k | 61 |
| 13694 | UK | £190.8k | 164 |
| 17511 | UK | £171.9k | 85 |
| 12415 | Australia | £143.3k | 33 |

**Implication:** build a formal named-account plan for the top 100, but do not neglect the long tail—almost 69% of revenue comes from outside that group.

---

# 2. Cancellations and returns

## Overall size and trend

Across the full period:

- Gross positive sales: **£20.96m**
- Cancellation-credit value (`C` invoices): **–£1.527m**
- Net commercial revenue: **£19.435m**
- Cancellation credits as a share of gross sales: **7.3%**
- Cancellation invoices: **8,292**

The trend has deteriorated:

| Comparable period | Gross sales | Cancellation credits | Credit rate | Net revenue |
|---|---:|---:|---:|---:|
| Dec 2009–Nov 2010 | £9.867m | –£568.9k | 5.8% | £9.299m |
| Dec 2010–Nov 2011 | £10.456m | –£753.1k | 7.2% | £9.703m |

Gross sales rose **6.0%**, but net revenue rose only **4.3%** because cancellation credits increased **32.4%**.

## This is partly an operational-control problem, not just a returns problem

The cancellation total is distorted by administrative/service codes:

- `Manual`: **–£423.9k** in cancellation value
- `AMAZONFEE`: **–£294.8k**
- Bank Charges: **–£36.1k**
- Discounts: **–£13.9k**
- CRUK Commission: **–£7.9k**

Together with postage adjustments, these codes account for **£0.79m, or 52% of all cancellation credits**. They should not be reported as conventional product returns. Leadership should require a separate cancellation taxonomy: customer return, order cancellation before dispatch, pricing correction, marketplace fee, bad debt, freight adjustment, and manual correction.

The remaining credits still deserve attention. **194 cancellation invoices worth at least £1,000 account for 71.7% of all cancellation value**, so prevention should focus on large orders rather than on a broad low-value return initiative.

### Main cancellation hotspots

- **UK:** £1.330m of credits, **87.1% of the total**; this is mostly a scale effect, though its 7.4% credit rate is above Germany and the Netherlands.
- **Norway:** 34.7% credit rate, but only £60.1k gross sales—small base, investigate before acting.
- **Spain:** 15.9% credit rate on £109.2k gross sales.
- **France:** 8.1% credit rate on £356.9k gross sales.

At customer level, the five largest identified credit sources account for **22.4% of all credits**. The most notable are:

- Customer **16446**: –£168.5k credits, essentially reversing prior purchases
- Customer **12346**: –£77.6k credits, also effectively a full reversal
- Customer **15098**: –£39.3k
- Customer **16029**: –£30.4k, a 24.9% credit rate on £122.2k gross sales
- Customer **14911**: –£25.7k

Also, **£431.5k (28.3%)** of cancellation credits are attached to blank customer IDs. This limits root-cause analysis and is a strong reason to improve customer identification at order creation.

---

# 3. Most valuable customers: growing or shrinking?

Overall net revenue rose **4.3%** year on year, from £9.299m to £9.703m. However, the active registered customer count was flat:

- Year 1 active registered customers: **4,336**
- Year 2: **4,331**
- Customers active in both years: **2,753**
- Year-1-only customers: **1,583**
- New/re-activated Year-2 customers: **1,578**

In other words, acquisition/reactivation roughly offset attrition, but did not expand the active base.

The higher-value segment is mixed:

| Annual net-spend segment | Year 1 customers | Year 2 customers | Year 2 revenue |
|---|---:|---:|---:|
| £10k+ | 101 | 99 | £3.163m |
| £25k+ | 28 | 34 | £2.272m |
| £50k+ | 11 | 16 | £1.686m |
| £100k+ | 5 | 6 | £1.096m |

The best news is at the top: **£25k+ customers grew from 28 to 34**, and their revenue grew **14.7%** from £1.982m to £2.272m. But the £10k+ segment fell from 101 to 99 accounts; 37 of Year 1’s £10k+ customers did not remain in that band, while 35 entered it.

Notable Year-2 account movements:

- **17450 (UK): £187.9k**, up £143.9k year on year
- **12415 (Australia): £123.7k**, up £104.2k
- **14646 (Netherlands): £267.8k**, up 9.8%
- **18102 (UK): £272.8k**, down £41.2k (–13.1%)
- **14156 (EIRE): £113.7k**, down £69.2k (–37.8%)
- **13694 (UK): £60.4k**, down £67.0k (–52.6%)

These declining accounts should be treated as immediate commercial-recovery opportunities.

---

# 4. Recommended actions for next year

## 1. Put the top 100 accounts into a named wholesale growth programme
The top 100 represent **31.5% of revenue**. Assign ownership, quarterly targets, replenishment prompts, and tailored ranges to these customers. Start with the six-figure accounts that declined—especially 18102, 14156, and 13694—and investigate assortment, price, stock availability, delivery, and competitor switching.

**Success measure:** retain at least 95% of current top-100 revenue and grow the £25k+ account base from 34 to 40+.

## 2. Establish a high-value cancellation-control process
Credits rose **32.4%** year on year, and just 194 cancellations over £1,000 create **71.7%** of cancellation value. Require pre-dispatch validation for unusually large/manual orders, clear approval for discounts and manual adjustments, and root-cause review of every £1,000+ credit.

**Success measure:** reduce the credit rate from 7.2% to below 6.0%, worth roughly **£125k+** in protected revenue on the current sales base.

## 3. Separate genuine returns from accounting and fee adjustments
Over half of `C`-invoice value is manual, marketplace fee, bank-charge, discount, commission, or postage activity. Create mandatory reason codes and report three metrics separately: product return rate, order cancellation rate, and non-merchandise adjustment value.

This will stop management from reacting to misleading aggregate “returns” and will identify whether the real issue is product quality, order accuracy, pricing, or finance operations.

**Success measure:** 95%+ of credits carry a structured reason code; monthly exception review covers all material manual postings.

## 4. Use hero products to increase wholesale basket value
Protect availability and feature the strongest proven products—REGENCY CAKESTAND, WHITE HANGING HEART T-LIGHT HOLDER, PARTY BUNTING, JUMBO BAG RED RETROSPOT, and ASSORTED COLOUR BIRD ORNAMENT—in trade offers and recommended-order bundles.

The aim is not to over-focus the range—the top 100 SKUs are only 28.3% of sales—but to use these proven items as acquisition and cross-sell anchors into the long tail.

**Success measure:** increase attachment of complementary items and grow average revenue per invoice within the top-100 accounts.

## 5. Improve customer identification and scale the right overseas markets
Blank customer IDs represent **14.3% of revenue** and **28.3% of cancellation credits**. Make registration/account capture the default for wholesale-sized orders. Internationally, protect large Netherlands and EIRE relationships but diversify them; prioritize Germany and France for scalable account acquisition because their revenue is distributed across many more buyers.

**Success measure:** reduce blank-ID revenue below 10%, and add 15–20 active German/French wholesale accounts while monitoring country-level credit rates.

