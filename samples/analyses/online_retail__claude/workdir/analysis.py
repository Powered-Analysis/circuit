import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Set style
sns.set_style('whitegrid')
plt.rcParams['figure.figsize'] = (12, 6)
plt.rcParams['font.size'] = 10

# Load and prepare data
df = pd.read_csv('data/online_retail_II.csv')
df['InvoiceDate'] = pd.to_datetime(df['InvoiceDate'], format='mixed')
df['IsCancel'] = df['Invoice'].astype(str).str.startswith('C')
df['Revenue'] = df['Quantity'] * df['Price']
df['YearMonth'] = df['InvoiceDate'].dt.strftime('%Y-%m')
df['Year'] = df['InvoiceDate'].dt.year
df['Month'] = df['InvoiceDate'].dt.month

# Split into cancelled and normal transactions
df_cancelled = df[df['IsCancel']]
df_normal = df[~df['IsCancel']]

print("=" * 80)
print("2. CANCELLATIONS & RETURNS ANALYSIS")
print("=" * 80)

# By-invoice analysis for cancellations
cancel_by_invoice = df_cancelled.groupby('Invoice').agg({
    'Revenue': 'sum',
    'Quantity': 'sum',
    'Country': 'first'
}).reset_index()

print("\nCancellation Overview:")
print(f"  Total cancelled transactions (line items): {len(df_cancelled):,}")
print(f"  Total unique cancelled invoices: {df_cancelled['Invoice'].nunique():,}")
print(f"  Total value of cancellations: GBP {df_cancelled['Revenue'].sum():,.2f}")
print(f"  Avg cancellation per invoice: GBP {cancel_by_invoice['Revenue'].mean():.2f}")

# Cancellation rate by country
country_stats = []
for country in df_normal['Country'].unique():
    normal_val = df_normal[df_normal['Country'] == country]['Revenue'].sum()
    cancel_val = abs(df_cancelled[df_cancelled['Country'] == country]['Revenue'].sum())
    total_gross = normal_val + cancel_val
    if total_gross > 0:
        cancel_rate = cancel_val / total_gross * 100
        country_stats.append({
            'Country': country,
            'Cancel_Rate': cancel_rate,
            'Normal_Revenue': normal_val,
            'Cancelled_Value': cancel_val
        })

cancel_by_country = pd.DataFrame(country_stats).sort_values('Cancel_Rate', ascending=False)
print("\nTOP 10 COUNTRIES BY CANCELLATION RATE:")
for i, row in cancel_by_country.head(10).iterrows():
    print(f"  {row['Country']:20s} {row['Cancel_Rate']:6.1f}%")

# Cancellation by product
product_cancel = df_cancelled.groupby('StockCode').agg({
    'Revenue': 'sum',
    'Quantity': 'sum'
}).reset_index()
product_cancel['Revenue'] = product_cancel['Revenue'].abs()
product_cancel = product_cancel.sort_values('Revenue', ascending=False)

print("\nTOP 15 MOST CANCELLED PRODUCTS (by value):")
for i, (idx, row) in enumerate(product_cancel.head(15).iterrows(), 1):
    sku = row['StockCode']
    product_desc = df[df['StockCode'] == sku]['Description'].iloc[0] if len(df[df['StockCode'] == sku]) > 0 else 'Unknown'
    product_desc = product_desc[:45]
    print(f"{i:2d}. GBP {row['Revenue']:10,.0f} - {sku:10s}")

# Cancellation rate as % of transactions for top products
print("\nCANCELLATION RATE FOR TOP 15 PRODUCTS (by normal revenue):")
top_products = df_normal.groupby('StockCode')['Revenue'].sum().sort_values(ascending=False).head(15)
for i, (sku, normal_rev) in enumerate(top_products.items(), 1):
    cancel_rev = abs(df_cancelled[df_cancelled['StockCode'] == sku]['Revenue'].sum())
    total = normal_rev + cancel_rev
    cancel_pct = cancel_rev / total * 100 if total > 0 else 0
    print(f"{i:2d}. {cancel_pct:5.1f}% - {sku:10s}")

# Overall cancellation metrics
print("\n" + "=" * 80)
print("3. CUSTOMER VALUE ANALYSIS")
print("=" * 80)

# RFM-style analysis for customers
df_normal_cust = df_normal[df_normal['Customer ID'].notna()].copy()
analysis_date = df_normal_cust['InvoiceDate'].max()

customer_stats = []
for cust_id in df_normal_cust['Customer ID'].unique():
    cust_data = df_normal_cust[df_normal_cust['Customer ID'] == cust_id]
    customer_stats.append({
        'Customer_ID': cust_id,
        'Revenue': cust_data['Revenue'].sum(),
        'Transactions': len(cust_data),
        'Units': cust_data['Quantity'].sum(),
        'First_Purchase': cust_data['InvoiceDate'].min(),
        'Last_Purchase': cust_data['InvoiceDate'].max(),
        'Recency_Days': (analysis_date - cust_data['InvoiceDate'].max()).days,
    })

cust_df = pd.DataFrame(customer_stats).sort_values('Revenue', ascending=False)

print("\nTOP 20 CUSTOMERS BY REVENUE:")
for i, row in cust_df.head(20).iterrows():
    print(f"{i+1:2d}. Customer {int(row['Customer_ID']):6d} - GBP {row['Revenue']:11,.0f} ({int(row['Transactions']):4d} transactions, {int(row['Recency_Days']):3d} days ago)")

print("\nCUSTOMER SEGMENTATION:")
print(f"  Total registered customers: {len(cust_df)}")
print(f"  Avg revenue per customer: GBP {cust_df['Revenue'].mean():,.0f}")
print(f"  Median revenue per customer: GBP {cust_df['Revenue'].median():,.0f}")

# VIP customer analysis
vip_threshold = cust_df['Revenue'].quantile(0.95)
standard_threshold = cust_df['Revenue'].quantile(0.50)

vip_cust = cust_df[cust_df['Revenue'] >= vip_threshold]
standard_cust = cust_df[(cust_df['Revenue'] < vip_threshold) & (cust_df['Revenue'] >= standard_threshold)]
volume_cust = cust_df[cust_df['Revenue'] < standard_threshold]

print(f"\nCUSTOMER TIERS:")
print(f"  VIP (top 5%): {len(vip_cust)} customers, GBP {vip_cust['Revenue'].sum():,.0f} ({vip_cust['Revenue'].sum()/cust_df['Revenue'].sum()*100:.1f}%)")
print(f"  Standard (50-95%): {len(standard_cust)} customers, GBP {standard_cust['Revenue'].sum():,.0f} ({standard_cust['Revenue'].sum()/cust_df['Revenue'].sum()*100:.1f}%)")
print(f"  Volume (bottom 50%): {len(volume_cust)} customers, GBP {volume_cust['Revenue'].sum():,.0f} ({volume_cust['Revenue'].sum()/cust_df['Revenue'].sum()*100:.1f}%)")

# Churn analysis
cut_off = analysis_date - pd.Timedelta(days=90)
churned = cust_df[cust_df['Last_Purchase'] < cut_off]
active = cust_df[cust_df['Last_Purchase'] >= cut_off]

print(f"\nACTIVITY STATUS (as of {analysis_date.date()}):")
print(f"  Active (purchased in last 90 days): {len(active)} customers, GBP {active['Revenue'].sum():,.0f}")
print(f"  Churned (no purchase in 90+ days): {len(churned)} customers, GBP {churned['Revenue'].sum():,.0f}")
print(f"  Churn rate: {len(churned)/len(cust_df)*100:.1f}%")

print("\n" + "=" * 80)
print("4. REVENUE TRENDS OVER TIME")
print("=" * 80)

monthly_revenue = df_normal.groupby('YearMonth')['Revenue'].sum().sort_index()
print("\nMONTHLY REVENUE TREND:")
for month, rev in monthly_revenue.items():
    print(f"  {month}: GBP {rev:12,.0f}")

# Save key dataframes for visualization
cust_df.to_csv('customer_analysis.csv', index=False)
monthly_revenue.to_csv('monthly_revenue.csv')
cancel_by_country.to_csv('cancellation_by_country.csv', index=False)

print("\nData saved for visualization...")
