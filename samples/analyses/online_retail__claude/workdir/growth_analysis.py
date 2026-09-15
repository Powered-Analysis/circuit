import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

# Load and prepare data
df = pd.read_csv('data/online_retail_II.csv')
df['InvoiceDate'] = pd.to_datetime(df['InvoiceDate'], format='mixed')
df['IsCancel'] = df['Invoice'].astype(str).str.startswith('C')
df['Revenue'] = df['Quantity'] * df['Price']
df['YearMonth'] = df['InvoiceDate'].dt.strftime('%Y-%m')
df['Year'] = df['InvoiceDate'].dt.year

df_cancelled = df[df['IsCancel']]
df_normal = df[~df['IsCancel']]

print("=" * 80)
print("STRATEGIC GROWTH ANALYSIS")
print("=" * 80)

# 1. International Growth Opportunity
print("\n1. INTERNATIONAL MARKET OPPORTUNITY:")
uk_revenue = df_normal[df_normal['Country'] == 'United Kingdom']['Revenue'].sum()
intl_revenue = df_normal[df_normal['Country'] != 'United Kingdom']['Revenue'].sum()
print(f"  UK Revenue: GBP {uk_revenue:,.0f} ({uk_revenue/(uk_revenue+intl_revenue)*100:.1f}%)")
print(f"  International Revenue: GBP {intl_revenue:,.0f} ({intl_revenue/(uk_revenue+intl_revenue)*100:.1f}%)")
print(f"  Top intl market: EIRE at GBP {df_normal[df_normal['Country']=='EIRE']['Revenue'].sum():,.0f}")
print(f"  International expansion represents {intl_revenue/uk_revenue*100:.1f}% of UK revenue opportunity")

# 2. Product Performance & Opportunity
print("\n2. PRODUCT PERFORMANCE:")
product_revenue = df_normal.groupby('StockCode').agg({'Revenue': 'sum', 'Quantity': 'sum'}).sort_values('Revenue', ascending=False)
print(f"  Top 20 products: GBP {product_revenue.head(20)['Revenue'].sum():,.0f} ({product_revenue.head(20)['Revenue'].sum()/product_revenue['Revenue'].sum()*100:.1f}% of total)")
print(f"  Bottom 50% products: GBP {product_revenue.iloc[len(product_revenue)//2:]['Revenue'].sum():,.0f} ({product_revenue.iloc[len(product_revenue)//2:]['Revenue'].sum()/product_revenue['Revenue'].sum()*100:.1f}% of total)")

# Most cancelled products
cancel_rates = []
for sku in product_revenue.index[:50]:
    normal_rev = product_revenue.loc[sku, 'Revenue']
    cancel_rev = abs(df_cancelled[df_cancelled['StockCode'] == sku]['Revenue'].sum())
    total = normal_rev + cancel_rev
    if total > 10000:
        rate = cancel_rev / total * 100
        cancel_rates.append({'SKU': sku, 'Cancel_Rate': rate, 'Normal_Rev': normal_rev})

cancel_df = pd.DataFrame(cancel_rates).sort_values('Cancel_Rate', ascending=False)
if len(cancel_df) > 0:
    print("\n  High-cancel products (top 50 by revenue, >10k gross):")
    for i, row in cancel_df.head(5).iterrows():
        print(f"    - SKU {row['SKU']}: {row['Cancel_Rate']:.1f}% cancel rate")

# 3. Customer Acquisition & Retention
print("\n3. CUSTOMER ACQUISITION & RETENTION:")
cust_df = pd.read_csv('customer_analysis.csv')
analysis_date = pd.to_datetime('2011-12-09')

# Cohort analysis - when did customers first purchase
df_normal_cust = df_normal[df_normal['Customer ID'].notna()].copy()
cohort_data = []
for cust_id in cust_df['Customer_ID'].values:
    cust_transactions = df_normal_cust[df_normal_cust['Customer ID'] == cust_id]
    first_purchase = cust_transactions['InvoiceDate'].min()
    if pd.notna(first_purchase):
        cohort_month = first_purchase.strftime('%Y-%m')
        cohort_data.append({'Month': cohort_month, 'Customer_ID': cust_id})

cohort_df = pd.DataFrame(cohort_data)
cohort_count = cohort_df.groupby('Month').size()
print(f"  New customers acquired per month (average): {cohort_count.mean():.0f}")
print(f"  New customers by year:")
print(f"    2009-12: {cohort_count.get('2009-12', 0)}")
print(f"    2010 total: {cohort_count[cohort_count.index.str.startswith('2010')].sum()}")
print(f"    2011 total: {cohort_count[cohort_count.index.str.startswith('2011')].sum()}")

# Repeat customer rate
repeat_cust = cust_df[cust_df['Transactions'] > 1]
print(f"\n  Repeat customer rate: {len(repeat_cust)/len(cust_df)*100:.1f}%")
print(f"  One-time buyers: {len(cust_df[cust_df['Transactions'] == 1])} ({len(cust_df[cust_df['Transactions'] == 1])/len(cust_df)*100:.1f}%)")

# 4. Seasonality
print("\n4. SEASONALITY PATTERNS:")
monthly_avg = df_normal.groupby(df_normal['InvoiceDate'].dt.month)['Revenue'].mean()
print("  Average revenue by month:")
months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
for month_num, avg_rev in monthly_avg.items():
    print(f"    {months[int(month_num)-1]}: GBP {avg_rev:,.0f}")

peak_month = monthly_avg.idxmax()
low_month = monthly_avg.idxmin()
print(f"\n  Peak season: {months[int(peak_month)-1]} ({monthly_avg[peak_month]/monthly_avg[low_month]:.1f}x low month)")
print(f"  Low season: {months[int(low_month)-1]}")

# Year on year comparison
fy2010 = df_normal[df_normal['Year'] == 2010]['Revenue'].sum()
fy2011_partial = df_normal[df_normal['Year'] == 2011]['Revenue'].sum()
print(f"\n  2010 Full Year: GBP {fy2010:,.0f}")
print(f"  2011 (Jan-Dec 9): GBP {fy2011_partial:,.0f}")
print(f"  Growth: {(fy2011_partial/fy2010 - 1)*100:+.1f}%")

# 5. Wholesale opportunity
print("\n5. B2B/WHOLESALE OPPORTUNITY:")
high_volume = df_normal[df_normal['Quantity'] > df_normal['Quantity'].quantile(0.9)]
print(f"  High-volume transactions (top 10% by qty): {len(high_volume):,} ({len(high_volume)/len(df_normal)*100:.1f}%)")
print(f"  Value: GBP {high_volume['Revenue'].sum():,.0f} ({high_volume['Revenue'].sum()/df_normal['Revenue'].sum()*100:.1f}%)")
print(f"  Avg order value (high volume): GBP {high_volume['Revenue'].sum()/len(high_volume):,.0f}")
print(f"  Avg order value (overall): GBP {df_normal['Revenue'].sum()/len(df_normal):,.0f}")
