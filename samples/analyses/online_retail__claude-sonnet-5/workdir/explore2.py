import pandas as pd
df = pd.read_csv('data/online_retail_II.csv', parse_dates=['InvoiceDate'], dtype={'Customer ID':'string'})
df['IsCancel'] = df['Invoice'].astype(str).str.startswith('C')
df['Revenue'] = df['Quantity']*df['Price']

nonprod = df[df['StockCode'].astype(str).str.upper().isin(['POST','D','M','MANUAL','BANK CHARGES','PADS','DOT','CRUK','AMAZONFEE','C2','ADJUST','ADJUST2','SAMPLES','TEST001','TEST002'])]
print(nonprod['StockCode'].value_counts())
print(nonprod.groupby(nonprod['StockCode'])['Revenue'].sum())

# negative qty, non-cancel invoices
negnc = df[(df['Quantity']<0) & (~df['IsCancel'])]
print(negnc[['Invoice','StockCode','Description','Quantity','Price']].head(20))
print(negnc['StockCode'].value_counts().head(10))

# price<=0 rows
print(df[df['Price']<=0]['StockCode'].value_counts().head(10))
print(df[df['Price']<=0][['Invoice','StockCode','Description','Quantity','Price']].head(10))

# unique stockcodes that are purely alphabetic / special
import re
codes = df['StockCode'].astype(str).unique()
special = [c for c in codes if not re.match(r'^\d', c)]
print(len(special), special[:40])
