Report for Quarterly Business Review
To: Head of E‑commerce
Period analysed: 1 Dec 2009 – 9 Dec 2011
Dataset: data/online_retail_II.csv (1,067,371 transaction lines)

Executive summary (TL;DR)
- Net revenue (sales less returns) over the period: £19.29M. Gross sales were £20.97M and returns (value of negative lines/cancelled invoices) were £1.686M (8.04% of gross sales).
- Geography: the business is overwhelmingly UK‑centric — United Kingdom accounts for ~85% of net revenue (£16.38M). The next five countries (Eire, Netherlands, Germany, France, Australia) are each <4% of net revenue.
- Customers: revenue is moderately concentrated — the top 10 customers account for 16.3% of customer‑registered revenue and the top 50 customers account for ~29.7% of customer revenue. Top single customer ≈ 3.6% of customer revenue.
- Products: the top 20 SKUs (excluding postage/fees) account for ~10.5% of net revenue. The long tail is real — there are many mid/low‑selling SKUs.
- Returns and cancellations are significant: 2.15% of transaction rows are returns/cancellations (22,951 lines), but these represent 8.04% of gross sales value (~£1.686M). A 1 percentage‑point reduction in returns (i.e. from 8.04% to 7.04% of gross) would increase net revenue by ≈ £210k.
- Top customers are not clearly growing faster than the rest: the top‑50 customer group roughly held steady as a share of company revenue (share fluctuated 23–29% by quarter) and ended slightly lower in the latest full quarter.
- Data quality issues (postage lines, manual adjustments, fee/credit lines) affect product/returns metrics — these should be cleaned before running operational SKU performance dashboards.

What I did (short)
- Computed revenue per row = Quantity × Price.
- Flagged returns/cancellations where Invoice starts with 'C' or Quantity < 0.
- Aggregated revenue by Country, by product (StockCode + Description) excluding obvious postage/adjustment lines for product-level reporting, and by Customer ID (registered customers only).
- Measured concentration (top‑X shares, Gini, HHI), returns by value, and quarterly trends for the top 50 customers.
- Produced charts (files referenced in the report) for leadership slides.

Numbers behind the headlines

A. Overall P&L style picture (all transactions)
- Gross sales (sum of positive revenue lines): £20,972,968.
- Returns (absolute sum of negative revenue lines): £1,685,717.57.
- Net revenue (gross − returns) = £19,287,250.57.

B. Revenue by country (top 10)
Top 10 countries by net revenue (highest first). See figure: figures/top10_countries.png
- United Kingdom: net £16,382,583.90 (≈ 84.94% of net revenue)
- EIRE (Ireland): net £615,519.55 (≈ 3.19%)
- Netherlands: net £548,524.95 (≈ 2.85%)
- Germany: net £417,988.56 (≈ 2.17%)
- France: net £328,191.80 (≈ 1.70%)
- Australia, Switzerland, Spain, Sweden, Denmark fill out the rest of the top 10.

Return rates vary by country (returns as % of that country’s gross sales):
- Spain shows a high returns rate by value (~15.9% of gross sales), the UK ~8.33%, France ~8.06%.
Actionable takeaway: the UK dominates—any growth plan must protect and grow UK account relationships first. International growth should prioritise the nearby markets where there is already traction (Eire, Netherlands, Germany, France) and address local return or logistics friction (Spain appears problematic).

C. Revenue by product (top SKUs)
- I excluded postage/fee/manual adjustment lines from the SKU ranking (these inflate or distort SKU concentration).
- Top SKU by net revenue (excluding postage/fees): REGENCY CAKESTAND 3 TIER (StockCode 22423): net ≈ £327,814 (≈ 1.70% of total net revenue).
- Top 20 SKUs (excluding postage/fees) sum to ≈ 10.5% of net revenue — i.e. revenue is long‑tailed rather than concentrated in a handful of SKUs. See figure: figures/top20_products.png

D. Customer concentration and “who matters”
- Registered customers (rows where Customer ID is present): 5,942 unique customers.
- Top 1 customer = 3.59% of (registered‑customer) revenue; top 10 customers = 16.25%; top 50 customers = 29.7%.
- Gini coefficient on customer revenue ≈ 0.075 (this reflects many customers with small contributions and a gentle concentration rather than a single dominant buyer), HHI ≈ 0.00435 (low).
- Top 10 customers (by net revenue) examples:
  - Customer 18102: net ≈ £598,215 (largest single customer).
  - Customer 14646: net ≈ £523,342.
  - Customer 14156: net ≈ £296,565.
(Full top‑50 list is available if required; I included the top 50 in analysis and used the top 50 to check trends.)

E. Is the most valuable-customer group growing?
I tracked quarterly net revenue for:
- total company and the top 50 customers (top 50 defined by total net revenue across the whole dataset).
Figure: figures/top50_quarterly.png
Numbers (quarter examples)
- Company net revenue by quarter: 2009Q4 £0.80M → 2010Q4 £3.59M → 2011Q4 £2.97M.
- Top50 net revenue by quarter: 2009Q4 £0.21M → 2010Q4 £0.85M → 2011Q4 £0.69M.
- Top50 as a share of total: fluctuated roughly 23–29% across quarters; 2009Q4: 26.2% → 2011Q4: 23.4% (slight drop).
Conclusion: the top‑50 cohort grew in absolute terms between the start and middle of the period but did not consistently outgrow the rest of the business — their share is stable to slightly declining in the latest quarter. My interpretation: top customer relationships are very important (≈30% of revenue) and should be actively managed, but the company’s growth is not purely driven by concentration in an expanding top cohort.

F. Cancellations & returns — how big a problem and who drives them
- Transaction count: 1,067,371 rows; return/cancel rows (invoice starts with ‘C’ or negative quantity): 22,951 rows (≈ 2.15% of rows).
- Value: returns account for £1,685,717.57 or ≈ 8.04% of gross sales.
- If returns were reduced by 1 percentage point of gross sales (≈ 1% * £20.97M ≈ £209.7k), net revenue would improve by that amount — a high ROI target for operational improvement.
- Returns are not uniformly distributed:
  - Countries: Spain stands out with ~15.9% returns rate by value; UK ~8.3%; France ~8.06%.
  - SKUs: most high‑volume SKUs show modest return rates (2–5%). There are anomalies (e.g. some rows labelled "Manual", "AMAZON FEE", "ADJUST BAD DEBT" or single‑transaction SKUs showing 100% return) — these are bookkeeping/adjustment rows and must be excluded when investigating product quality issues.
  - Customers: a small number of customers have returns in excess of their own purchases (these are low‑transaction customers or adjustments). Among the top‑50 customers, return rates are generally modest (examples above show returns in low thousands compared to tens/hundreds of thousands purchased).

Data quality note (important for returns work): a few non‑product lines (postage, manual adjustments, fees) materially distort SKU return rates if not excluded. Before starting SKU‑level return remediation, clean the feed to remove these lines.

3–5 concrete recommendations to grow revenue next year (prioritised, with numbers)
1) Protect & grow the top 50 customers (highest ROI for effort)
   - Why: top 50 = ≈ 29.7% of customer revenue. Small improvements in retention/upsell here produce outsized returns.
   - Actions: assign key account managers to top 50 (or top 20), roll out tailored B2B pricing tiers or volume discounts, quarterly business reviews, and a simple early‑payment incentive.
   - Target: increase top50 revenue by 10% → ~£69k per quarter extra (last‑quarter baseline ~£693k), annualised roughly £280–300k additional net revenue.

2) Reduce returns by focusing on the high‑value opportunity (~£210k per 1% improvement)
   - Why: returns are 8.04% of gross value (~£1.69M). A modest 2 percentage point reduction would free ~£420k of revenue.
   - Actions:
     - Quick wins: fix product descriptions & images for SKUs with above‑average returns and high volume; improve size/packaging/fulfilment checks.
     - Operational: improve pick/pack accuracy, add quality checks on fragile items, and change courier options where Spain or other countries have high returns.
     - Analytics: remove postage/adjustment lines and rebuild an SKU returns dashboard (return rate by SKU with a minimum sales threshold).
   - Target: 1 pp reduction = +£210k net; 2 pp reduction = +£420k net.

3) Clean the data feed and separate accounting lines (postage, fees, adjustments)
   - Why: postage and manual adjustment lines (e.g. DOT, POST, AMAZON FEE, Manual) distort SKU and returns analyses and could lead to mis‑allocated operational effort.
   - Actions: update ingestion rules so that lines with Description containing POSTAGE, DOTCOM, AMAZON FEE, ADJUST, MANUAL and obvious accounting SKUs are tagged and excluded from SKU mix/returns/fulfilment KPIs. This is low cost and immediate.

4) International growth: focus on the nearest existing markets and resolve country‑specific returns
   - Why: non‑UK currently ≈ 15% of net revenue. Eire, Netherlands, Germany and France show traction (Eire ≈ £0.62M; Netherlands ≈ £0.55M; Germany ≈ £0.42M).
   - Actions: market abroad with localized shipping & returns messaging, review Spanish logistics & return reasons (Spain return rate high), and trial localized promotions in Netherlands/Germany/France.
   - Target: grow non‑UK share from 15% to 20% over 12 months would add ≈ £1M annual net revenue at current scale (approximation; scaled to annual run‑rate).

5) Product & merchandising optimization (consistent, medium‑term lift)
   - Why: top 20 SKUs are only ≈10.5% of revenue — there is a broad catalogue. There are opportunities to increase average order value and conversion by promoting high‑margin mid‑tail SKUs and improving cross‑sell.
   - Actions: run a focused cross‑sell & A/B test campaign featuring the top 20 SKUs plus 50 mid‑performers with high margin and low return rates. Put the top performing SKU (REGENCY CAKESTAND, ~£327k net revenue) into targeted bundles (10% uplift target).
   - Target: a 5–10% uplift on a handful of top SKUs and cross‑sell could generate tens of thousands of incremental revenue per SKU.

Quick wins (implement in 30–90 days)
- Fix ingestion so postage/fees/adjustments are out of SKU analytics.
- Implement dashboard(s): top SKUs by net sales, SKU return rate (with minimum £/transactions threshold), and top customers by net sales + returns.
- Assign account coverage to top 20–50 customers and run retention/upsell outreach with dedicated offers.
- Investigate Spain return issues and the top 10 SKUs in Spain for product description/packaging/shipping problems.

Files and visual aids
- figures/top10_countries.png — top 10 countries by net revenue (use on slides when talking geography).
- figures/top20_products.png — top 20 products (excluding postage/fees).
- figures/top50_quarterly.png — quarterly net revenue: total vs top 50 customers (shows top50 trend and company growth).
- figures/lorenz_customers.png — Lorenz curve of customer revenue (visualises concentration).

Limitations and assumptions
- I used Invoice string starting with 'C' and Quantity < 0 to flag returns/cancellations. Some returns or credits might be represented differently; operations should confirm rules.
- I excluded postage/fee/manual adjustment lines from product SKU analysis but left them in company P&L (they are part of gross sales/returns). Some lines in the dataset are bookkeeping/adjustments (e.g. AMAZON FEE, ADJUST BAD DEBT) — these should be cleaned in the operational ETL.
- The dataset ends 9 Dec 2011; quarter 2011Q4 is nearly complete but not exactly aligned with year end.

Next steps I can take (I can deliver within 1–2 weeks)
- Produce a cleaned SKU returns dashboard that excludes accounting lines, and identify the top 50 SKUs by revenue with their return % (filtered to SKUs with >£5k gross sales).
- Deliver a top‑50 customers playbook: CLTV analytics, churn risk (quarter‑on‑quarter drop), and 10 tailored retention/expansion actions.
- Build an A/B test plan for returns reduction interventions (e.g. improved packing for fragile SKUs, better sizing info).

If you want, my immediate follow up will:
- Provide the cleaned top 50 SKUs by return rate (with gross sales threshold) so you can target the highest‑impact SKUs.
- Produce a slide deck (4–6 slides) summarising the above for your quarterly review using the figures saved.

–––––
If you want the raw tables I used (top 50 customers list, top 100 SKUs, country table, quarter table), I can export them as CSVs for your finance/operations teams.