import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import matplotlib.dates as mdates

pd.set_option('display.width', 160)
pd.set_option('display.max_columns', 20)

# ---------- palette (brand-neutral placeholder, per dataviz guidance) ----------
C_PRIMARY = '#3B82F6'
C_SECOND  = '#F59E0B'
C_NEG     = '#EF4444'
C_GREY    = '#9CA3AF'
C_DARK    = '#111827'
CAT = ['#3B82F6','#F59E0B','#10B981','#8B5CF6','#EF4444','#06B6D4','#EC4899','#84CC16']

plt.rcParams.update({
    'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False,
    'axes.edgecolor': '#D1D5DB', 'axes.labelcolor': '#374151', 'text.color': '#111827',
    'xtick.color': '#374151', 'ytick.color': '#374151', 'figure.facecolor': 'white',
    'axes.facecolor': 'white', 'axes.grid': True, 'grid.color': '#E5E7EB', 'grid.linewidth': 0.7,
})

df = pd.read_csv('data/online_retail_II.csv', parse_dates=['InvoiceDate'], dtype={'Customer ID':'string'})
df['StockCode_u'] = df['StockCode'].astype(str).str.upper()
df['IsCancel'] = df['Invoice'].astype(str).str.upper().str.startswith('C')
df['Revenue'] = df['Quantity'] * df['Price']

ADMIN_CODES = {'POST','D','DOT','M','C2','BANK CHARGES','ADJUST','ADJUST2','AMAZONFEE','PADS','CRUK','TEST001','TEST002','GIFT'}
df['IsAdmin'] = df['StockCode_u'].isin(ADMIN_CODES) | df['StockCode_u'].str.startswith('GIFT_0001')

print('=== SCOPE ===')
print('date range', df['InvoiceDate'].min(), 'to', df['InvoiceDate'].max())
print('total rows', len(df))
print('admin/fee rows', df['IsAdmin'].sum(), 'revenue', df.loc[df['IsAdmin'],'Revenue'].sum())

# Real product sales lines = not admin
prod = df[~df['IsAdmin']].copy()

# ---------- headline revenue ----------
gross_sales_rev = prod.loc[~prod['IsCancel'], 'Revenue'].sum()
cancel_rev = prod.loc[prod['IsCancel'], 'Revenue'].sum()  # negative
net_rev = prod['Revenue'].sum()
print('\n=== HEADLINE ===')
print('gross product sales revenue (excl cancels, excl admin/fees):', round(gross_sales_rev,2))
print('cancellation revenue (negative):', round(cancel_rev,2))
print('net product revenue:', round(net_rev,2))
print('total incl admin/fees (POST/DOT/etc):', round(df['Revenue'].sum(),2))
print('cancel rev as % of gross sales:', round(-cancel_rev/gross_sales_rev*100,2))

sales = prod[~prod['IsCancel']].copy()  # positive sales only, for revenue-source analysis

# =========================================================
# Q1: revenue concentration by country / product / customer
# =========================================================
print('\n=== BY COUNTRY ===')
by_country = sales.groupby('Country')['Revenue'].sum().sort_values(ascending=False)
print((by_country/1e6).round(3).head(15))
print('UK share of revenue: %.1f%%' % (by_country.get('United Kingdom',0)/by_country.sum()*100))
print('top 5 countries share: %.1f%%' % (by_country.head(5).sum()/by_country.sum()*100))
print('n countries', by_country.shape[0])

print('\n=== BY PRODUCT (StockCode) ===')
by_prod = sales.groupby('StockCode_u').agg(Revenue=('Revenue','sum'), Qty=('Quantity','sum'),
    Description=('Description', lambda s: s.dropna().mode().iat[0] if s.dropna().shape[0] else ''))
by_prod = by_prod.sort_values('Revenue', ascending=False)
print(by_prod.head(15))
total_prod_rev = by_prod['Revenue'].sum()
n_products = by_prod.shape[0]
top_n = max(1,int(np.ceil(n_products*0.2)))
print('n distinct stockcodes', n_products)
print('top 20%% of SKUs (%d) share of revenue: %.1f%%' % (top_n, by_prod['Revenue'].head(top_n).sum()/total_prod_rev*100))
print('top 100 SKUs share: %.1f%%' % (by_prod['Revenue'].head(100).sum()/total_prod_rev*100))
print('top 10 SKUs share: %.1f%%' % (by_prod['Revenue'].head(10).sum()/total_prod_rev*100))

print('\n=== BY CUSTOMER ===')
has_cust = sales.dropna(subset=['Customer ID'])
print('revenue with known customer id: %.1f%%' % (has_cust['Revenue'].sum()/sales['Revenue'].sum()*100))
by_cust = has_cust.groupby('Customer ID')['Revenue'].sum().sort_values(ascending=False)
n_cust = by_cust.shape[0]
print('n distinct customers', n_cust)
for pct in [0.01,0.05,0.1,0.2]:
    k = max(1,int(np.ceil(n_cust*pct)))
    print(f'top {pct*100:.0f}% of customers ({k}) share of known-customer revenue: {by_cust.head(k).sum()/by_cust.sum()*100:.1f}%')
print('top 10 customers:')
print(by_cust.head(10))

# Gini-ish / HHI for country concentration
shares = by_country/by_country.sum()
hhi = (shares**2).sum()*10000
print('country HHI (revenue):', round(hhi,1))

# Figure 1: revenue by country (top 8) + rest
fig, ax = plt.subplots(figsize=(8,5))
top8 = by_country.head(8)
rest = by_country.iloc[8:].sum()
vals = list((top8/1e6).values) + [rest/1e6]
labels = list(top8.index) + ['All other (%d countries)'%(by_country.shape[0]-8)]
colors = [C_PRIMARY]*8 + [C_GREY]
ax.barh(range(len(vals)), vals[::-1], color=colors[::-1])
ax.set_yticks(range(len(vals)))
ax.set_yticklabels(labels[::-1])
ax.set_xlabel('Revenue (£m)')
ax.set_title('Revenue by country, Dec 2009–Dec 2011', loc='left', fontweight='bold')
for i,v in enumerate(vals[::-1]):
    ax.text(v+0.05, i, f'£{v:.2f}m', va='center', fontsize=9)
plt.tight_layout()
plt.savefig('figures/revenue_by_country.png', dpi=150)
plt.close()

# Figure 2: Pareto of customer revenue
by_cust_sorted = by_cust.sort_values(ascending=False).reset_index(drop=True)
cum = by_cust_sorted.cumsum()/by_cust_sorted.sum()*100
pct_cust = (np.arange(1,len(by_cust_sorted)+1))/len(by_cust_sorted)*100
fig, ax = plt.subplots(figsize=(8,5))
ax.plot(pct_cust, cum, color=C_PRIMARY, linewidth=2)
ax.axhline(80, color=C_GREY, linestyle='--', linewidth=1)
# find pct of customers reaching 80%
idx80 = np.searchsorted(cum.values, 80)
ax.axvline(pct_cust[idx80], color=C_GREY, linestyle='--', linewidth=1)
ax.scatter([pct_cust[idx80]],[cum.values[idx80]], color=C_SECOND, zorder=5)
ax.annotate(f'{pct_cust[idx80]:.0f}% of customers\n= 80% of revenue', xy=(pct_cust[idx80],80),
            xytext=(pct_cust[idx80]+8,55), fontsize=9, color=C_DARK,
            arrowprops=dict(arrowstyle='->', color=C_GREY))
ax.set_xlabel('% of customers (ranked by revenue)')
ax.set_ylabel('Cumulative % of revenue')
ax.set_title('Customer revenue concentration', loc='left', fontweight='bold')
ax.set_xlim(0,100); ax.set_ylim(0,100)
plt.tight_layout()
plt.savefig('figures/customer_pareto.png', dpi=150)
plt.close()

print('SAVE1 idx80 pct_cust', pct_cust[idx80])

# =========================================================
# Q2: cancellations / returns
# =========================================================
print('\n=== CANCELLATIONS ===')
cancels = prod[prod['IsCancel']].copy()
n_cancel_invoices = cancels['Invoice'].nunique()
n_sale_invoices = prod.loc[~prod['IsCancel'],'Invoice'].nunique()
print('n cancellation invoices', n_cancel_invoices, 'vs n sale invoices', n_sale_invoices,
      '-> %.1f%% of invoices are cancellations' % (n_cancel_invoices/(n_cancel_invoices+n_sale_invoices)*100))
print('cancelled revenue (abs): %.2f, = %.2f%% of gross sales revenue' % (-cancel_rev, -cancel_rev/gross_sales_rev*100))

# by country
cancel_by_country = cancels.groupby('Country')['Revenue'].sum().abs().sort_values(ascending=False)
sales_by_country = sales.groupby('Country')['Revenue'].sum()
rate_country = (cancel_by_country / sales_by_country * 100).sort_values(ascending=False)
country_tbl = pd.DataFrame({'cancel_rev': cancel_by_country, 'sales_rev': sales_by_country, 'cancel_rate_pct': rate_country}).dropna()
country_tbl = country_tbl[country_tbl['sales_rev']>5000].sort_values('cancel_rate_pct', ascending=False)
print(country_tbl.head(12))

# by product
cancel_by_prod = cancels.groupby('StockCode_u').agg(CancelRev=('Revenue', lambda s: s.sum()))
cancel_by_prod['CancelRev'] = cancel_by_prod['CancelRev'].abs()
cancel_by_prod = cancel_by_prod.sort_values('CancelRev', ascending=False)
cancel_by_prod = cancel_by_prod.join(by_prod[['Description']])
print('\ntop products by cancelled revenue:')
print(cancel_by_prod.head(10))

# by customer
cancel_by_cust = cancels.dropna(subset=['Customer ID']).groupby('Customer ID')['Revenue'].sum().abs().sort_values(ascending=False)
sales_by_cust = sales.dropna(subset=['Customer ID']).groupby('Customer ID')['Revenue'].sum()
cust_tbl = pd.DataFrame({'cancel_rev': cancel_by_cust, 'sales_rev': sales_by_cust}).dropna()
cust_tbl['cancel_rate_pct'] = cust_tbl['cancel_rev']/cust_tbl['sales_rev']*100
cust_tbl_f = cust_tbl[cust_tbl['sales_rev']>1000].sort_values('cancel_rate_pct', ascending=False)
print('\ncustomers w/ sales>1000, highest cancel rate:')
print(cust_tbl_f.head(10))
print('n customers with any cancellation:', (cust_tbl['cancel_rev']>0).sum(), 'of', cust_tbl.shape[0])
print('top 10 cancelling customers share of total cancel rev:', cancel_by_cust.head(10).sum()/cancel_by_cust.sum()*100)

# monthly cancellation rate trend
prod['Month'] = prod['InvoiceDate'].dt.to_period('M').dt.to_timestamp()
monthly = prod.groupby(['Month','IsCancel'])['Revenue'].sum().unstack(fill_value=0)
monthly.columns = ['Sales','CancelNeg']
monthly['CancelAbs'] = -monthly['CancelNeg']
monthly['CancelRatePct'] = monthly['CancelAbs']/monthly['Sales']*100
print('\nmonthly cancel rate (last 14 rows):')
print(monthly.tail(14)[['Sales','CancelAbs','CancelRatePct']])

fig, ax1 = plt.subplots(figsize=(9,5))
ax1.bar(monthly.index, monthly['Sales']/1e6, width=20, color=C_PRIMARY, label='Gross sales revenue')
ax2 = ax1.twinx()
ax2.plot(monthly.index, monthly['CancelRatePct'], color=C_NEG, marker='o', markersize=3, linewidth=1.8, label='Cancellation rate (%)')
ax1.set_ylabel('Gross sales revenue (£m)')
ax2.set_ylabel('Cancellation rate (% of sales revenue)', color=C_NEG)
ax2.tick_params(axis='y', colors=C_NEG)
ax1.set_title('Monthly revenue and cancellation rate', loc='left', fontweight='bold')
ax1.xaxis.set_major_formatter(mdates.DateFormatter('%b-%y'))
fig.autofmt_xdate()
plt.tight_layout()
plt.savefig('figures/monthly_cancel_rate.png', dpi=150)
plt.close()

# investigate the 16446 / 23843 anomaly and 12346
for cid in ['16446.0','12346.0']:
    sub = prod[prod['Customer ID']==cid]
    print(f'\ncustomer {cid}: n invoices {sub["Invoice"].nunique()}, date range {sub["InvoiceDate"].min()} to {sub["InvoiceDate"].max()}')
    print(sub.groupby('IsCancel')['Revenue'].sum())

# =========================================================
# Q3: most valuable customers, growing or shrinking
# =========================================================
print('\n=== CUSTOMER VALUE OVER TIME ===')
sales_c = sales.dropna(subset=['Customer ID']).copy()
sales_c['Month'] = sales_c['InvoiceDate'].dt.to_period('M').dt.to_timestamp()

# define top-value customers using first ~20 months as a stable base period (exclude final partial month)
last_full_month = pd.Timestamp('2011-11-01')
first_month = sales_c['Month'].min()
print('data spans', first_month, 'to', sales_c['Month'].max())

# Overall top decile customers by total lifetime revenue
cust_total = sales_c.groupby('Customer ID')['Revenue'].sum().sort_values(ascending=False)
top_decile_cutoff = cust_total.quantile(0.90)
top_decile_ids = cust_total[cust_total>=top_decile_cutoff].index
print('top-decile customer count', len(top_decile_ids), 'revenue threshold >= %.2f' % top_decile_cutoff)
print('top decile share of total known-customer revenue: %.1f%%' % (cust_total[top_decile_ids].sum()/cust_total.sum()*100))

# monthly revenue contributed by top-decile vs rest
sales_c['IsTopDecile'] = sales_c['Customer ID'].isin(top_decile_ids)
monthly_seg = sales_c.groupby(['Month','IsTopDecile'])['Revenue'].sum().unstack(fill_value=0)
monthly_seg.columns = ['Rest','TopDecile']
print(monthly_seg.tail(15))

# monthly count of DISTINCT top-decile customers active (placing an order) that month
active_top = sales_c[sales_c['IsTopDecile']].groupby('Month')['Customer ID'].nunique()
active_all = sales_c.groupby('Month')['Customer ID'].nunique()
print('\nactive top-decile customers per month:')
print(active_top)
print('\ntotal active customers per month:')
print(active_all)

# new vs returning customers per month (first purchase month = acquisition)
first_purchase = sales_c.groupby('Customer ID')['Month'].min()
sales_c['CohortMonth'] = sales_c['Customer ID'].map(first_purchase)
new_cust_per_month = first_purchase.value_counts().sort_index()
print('\nnew customers acquired per month (last 15):')
print(new_cust_per_month.tail(15))

# repeat purchase rate: of customers acquired in a given month, % who bought again in a later month
# simple overall repeat rate
n_orders_per_cust = sales_c.groupby('Customer ID')['Invoice'].nunique()
print('\nPct of customers with >1 invoice (repeat buyers): %.1f%%' % ((n_orders_per_cust>1).mean()*100))

# monthly avg revenue per active top-decile customer (average order value trend)
avg_rev_top = (monthly_seg['TopDecile']/active_top).rename('avg_rev_per_top_cust')
print('\navg monthly revenue per active top-decile customer (last 15):')
print(avg_rev_top.tail(15))

# RFM-lite: recency in days as of dataset max date, for top-decile customers
max_date = sales_c['InvoiceDate'].max()
recency = (max_date - sales_c.groupby('Customer ID')['InvoiceDate'].max()).dt.days
top_recency = recency[top_decile_ids]
print('\ntop-decile customers recency (days since last purchase) stats:')
print(top_recency.describe())
print('top-decile customers inactive >90 days:', (top_recency>90).sum(), '/', len(top_decile_ids),
      '= %.1f%%' % ((top_recency>90).mean()*100))
print('ALL customers inactive >90 days: %.1f%%' % ((recency>90).mean()*100))

# YoY comparison: Dec-Nov 12-month windows (avoid partial Dec 2011)
win1 = sales_c[(sales_c['Month']>='2009-12-01') & (sales_c['Month']<='2010-11-01')]
win2 = sales_c[(sales_c['Month']>='2010-12-01') & (sales_c['Month']<='2011-11-01')]
print('\n12-month window Dec09-Nov10 revenue (known cust): %.2f' % win1['Revenue'].sum())
print('12-month window Dec10-Nov11 revenue (known cust): %.2f' % win2['Revenue'].sum())
print('YoY growth: %.1f%%' % ((win2['Revenue'].sum()/win1['Revenue'].sum()-1)*100))
print('unique customers win1:', win1['Customer ID'].nunique(), ' win2:', win2['Customer ID'].nunique())
print('top-decile revenue win1: %.2f (%.1f%% of window)' % (win1[win1['IsTopDecile']]['Revenue'].sum(), win1[win1['IsTopDecile']]['Revenue'].sum()/win1['Revenue'].sum()*100))
print('top-decile revenue win2: %.2f (%.1f%% of window)' % (win2[win2['IsTopDecile']]['Revenue'].sum(), win2[win2['IsTopDecile']]['Revenue'].sum()/win2['Revenue'].sum()*100))

# Figure 3: top-decile vs rest stacked area, full history
fig, ax = plt.subplots(figsize=(9,5))
ms = monthly_seg.copy()/1e3
ax.stackplot(ms.index, ms['TopDecile'], ms['Rest'], labels=['Top 10% of customers','Remaining 90%'],
             colors=[C_PRIMARY, C_GREY], alpha=0.9)
ax.set_ylabel('Revenue (£ thousands)')
ax.set_title('Monthly revenue: top-decile customers vs. the rest', loc='left', fontweight='bold')
ax.legend(loc='upper left', frameon=False)
ax.xaxis.set_major_formatter(mdates.DateFormatter('%b-%y'))
fig.autofmt_xdate()
ax.annotate('Dec-11 partial\n(to the 9th)', xy=(ms.index[-1], ms.iloc[-1].sum()), xytext=(-70,15),
            textcoords='offset points', fontsize=8, color=C_GREY)
plt.tight_layout()
plt.savefig('figures/top_decile_revenue_trend.png', dpi=150)
plt.close()

# Figure 4: new customers acquired per month
fig, ax = plt.subplots(figsize=(9,4.5))
nc = new_cust_per_month[new_cust_per_month.index>='2010-01-01']
ax.bar(nc.index, nc.values, width=20, color=C_SECOND)
ax.set_ylabel('New customers acquired')
ax.set_title('New customer acquisition by month', loc='left', fontweight='bold')
ax.xaxis.set_major_formatter(mdates.DateFormatter('%b-%y'))
fig.autofmt_xdate()
plt.tight_layout()
plt.savefig('figures/new_customers_by_month.png', dpi=150)
plt.close()

print('\nDONE')



