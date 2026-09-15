import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Set style
sns.set_style('whitegrid')
plt.rcParams['font.size'] = 9
plt.rcParams['axes.labelsize'] = 9
plt.rcParams['xtick.labelsize'] = 8
plt.rcParams['ytick.labelsize'] = 8

# Load and prepare data
df = pd.read_csv('data/online_retail_II.csv')
df['InvoiceDate'] = pd.to_datetime(df['InvoiceDate'], format='mixed')
df['IsCancel'] = df['Invoice'].astype(str).str.startswith('C')
df['Revenue'] = df['Quantity'] * df['Price']
df['YearMonth'] = df['InvoiceDate'].dt.strftime('%Y-%m')

df_cancelled = df[df['IsCancel']]
df_normal = df[~df['IsCancel']]

# Load pre-computed analyses
cancel_by_country = pd.read_csv('cancellation_by_country.csv')
cust_df = pd.read_csv('customer_analysis.csv')
monthly_revenue_df = pd.read_csv('monthly_revenue.csv')

# Figure 1: Revenue by Country (Pareto)
fig, ax = plt.subplots(figsize=(14, 6))
country_revenue = df_normal.groupby('Country')['Revenue'].sum().sort_values(ascending=False).head(15)
cumsum = country_revenue.cumsum() / country_revenue.sum() * 100

colors = sns.color_palette('Blues', len(country_revenue))
x = range(len(country_revenue))
ax.bar(x, country_revenue.values, color=colors, alpha=0.8, edgecolor='navy', linewidth=0.5)
ax2 = ax.twinx()
ax2.plot(x, cumsum.values, 'ro-', linewidth=2, markersize=6, label='Cumulative %')
ax2.set_ylabel('Cumulative Revenue %', fontsize=10, fontweight='bold')
ax2.set_ylim(0, 105)
ax2.axhline(y=80, color='gray', linestyle='--', alpha=0.5, label='80% threshold')

ax.set_xlabel('Country', fontsize=10, fontweight='bold')
ax.set_ylabel('Revenue (GBP)', fontsize=10, fontweight='bold')
ax.set_title('Revenue Concentration by Country (Top 15)', fontsize=12, fontweight='bold', pad=20)
ax.set_xticks(x)
ax.set_xticklabels(country_revenue.index, rotation=45, ha='right')
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'£{x/1e6:.1f}M'))
ax2.legend(loc='upper right', fontsize=9)
plt.tight_layout()
plt.savefig('figures/01_revenue_by_country.png', dpi=150, bbox_inches='tight')
plt.close()

# Figure 2: Cancellation Rate by Country
fig, ax = plt.subplots(figsize=(12, 6))
top_cancel_countries = cancel_by_country.head(15).sort_values('Cancel_Rate')
colors_cancel = sns.color_palette('Reds', len(top_cancel_countries))
ax.barh(range(len(top_cancel_countries)), top_cancel_countries['Cancel_Rate'].values, color=colors_cancel, edgecolor='darkred', linewidth=0.5)
ax.set_yticks(range(len(top_cancel_countries)))
ax.set_yticklabels(top_cancel_countries['Country'].values)
ax.set_xlabel('Cancellation Rate (%)', fontsize=10, fontweight='bold')
ax.set_title('Countries with Highest Cancellation Rates', fontsize=12, fontweight='bold', pad=20)
ax.axvline(x=10, color='orange', linestyle='--', alpha=0.7, linewidth=1.5, label='10% threshold')
ax.legend()
plt.tight_layout()
plt.savefig('figures/02_cancellation_rates.png', dpi=150, bbox_inches='tight')
plt.close()

# Figure 3: Top 20 Customers by Revenue
fig, ax = plt.subplots(figsize=(12, 8))
top_cust = cust_df.head(20).sort_values('Revenue')
colors_cust = sns.color_palette('Greens', len(top_cust))
ax.barh(range(len(top_cust)), top_cust['Revenue'].values, color=colors_cust, edgecolor='darkgreen', linewidth=0.5)
ax.set_yticks(range(len(top_cust)))
ax.set_yticklabels([f"Customer {int(cid)}" for cid in top_cust['Customer_ID'].values])
ax.set_xlabel('Revenue (GBP)', fontsize=10, fontweight='bold')
ax.set_title('Top 20 Customers by Revenue', fontsize=12, fontweight='bold', pad=20)
ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'£{x/1e3:.0f}K'))
plt.tight_layout()
plt.savefig('figures/03_top_customers.png', dpi=150, bbox_inches='tight')
plt.close()

# Figure 4: Monthly Revenue Trend
fig, ax = plt.subplots(figsize=(14, 6))
monthly_data = monthly_revenue_df.set_index('YearMonth')['Revenue']
monthly_data.index = pd.to_datetime(monthly_data.index)
monthly_data = monthly_data.sort_index()
ax.plot(monthly_data.index, monthly_data.values, 'o-', linewidth=2.5, markersize=6, color='steelblue')
ax.fill_between(monthly_data.index, monthly_data.values, alpha=0.3, color='steelblue')
ax.set_xlabel('Month', fontsize=10, fontweight='bold')
ax.set_ylabel('Revenue (GBP)', fontsize=10, fontweight='bold')
ax.set_title('Monthly Revenue Trend (Dec 2009 - Dec 2011)', fontsize=12, fontweight='bold', pad=20)
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'£{x/1e6:.1f}M'))
ax.grid(True, alpha=0.3)
plt.xticks(rotation=45, ha='right')
plt.tight_layout()
plt.savefig('figures/04_monthly_revenue.png', dpi=150, bbox_inches='tight')
plt.close()

# Figure 5: Customer Value Distribution
fig, ax = plt.subplots(figsize=(12, 6))
ax.hist(cust_df['Revenue'], bins=100, color='skyblue', edgecolor='navy', alpha=0.7)
ax.axvline(x=cust_df['Revenue'].median(), color='red', linestyle='--', linewidth=2, label=f"Median: £{cust_df['Revenue'].median():.0f}")
ax.axvline(x=cust_df['Revenue'].mean(), color='orange', linestyle='--', linewidth=2, label=f"Mean: £{cust_df['Revenue'].mean():.0f}")
ax.set_xlabel('Customer Revenue (GBP)', fontsize=10, fontweight='bold')
ax.set_ylabel('Number of Customers', fontsize=10, fontweight='bold')
ax.set_title('Distribution of Customer Revenue', fontsize=12, fontweight='bold', pad=20)
ax.legend(fontsize=9)
ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'£{x/1e3:.0f}K'))
plt.tight_layout()
plt.savefig('figures/05_customer_distribution.png', dpi=150, bbox_inches='tight')
plt.close()

# Figure 6: Customer Tiers
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

vip_threshold = cust_df['Revenue'].quantile(0.95)
standard_threshold = cust_df['Revenue'].quantile(0.50)

vip_cust = cust_df[cust_df['Revenue'] >= vip_threshold]
standard_cust = cust_df[(cust_df['Revenue'] < vip_threshold) & (cust_df['Revenue'] >= standard_threshold)]
volume_cust = cust_df[cust_df['Revenue'] < standard_threshold]

# Pie chart - count
counts = [len(vip_cust), len(standard_cust), len(volume_cust)]
labels = ['VIP (Top 5%)', 'Standard (50-95%)', 'Volume (Bottom 50%)']
colors_pie = ['#2ecc71', '#3498db', '#95a5a6']
ax1.pie(counts, labels=labels, autopct='%1.1f%%', colors=colors_pie, startangle=90)
ax1.set_title('Customer Count by Tier', fontsize=11, fontweight='bold')

# Pie chart - revenue
revenues = [vip_cust['Revenue'].sum(), standard_cust['Revenue'].sum(), volume_cust['Revenue'].sum()]
ax2.pie(revenues, labels=labels, autopct='%1.1f%%', colors=colors_pie, startangle=90)
ax2.set_title('Revenue by Tier', fontsize=11, fontweight='bold')

plt.suptitle('Customer Segmentation', fontsize=12, fontweight='bold', y=1.02)
plt.tight_layout()
plt.savefig('figures/06_customer_tiers.png', dpi=150, bbox_inches='tight')
plt.close()

print("All visualizations created successfully!")
