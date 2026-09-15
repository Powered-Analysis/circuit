import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

pd.set_option('display.width', 140)

df = pd.read_csv('data/online_retail_II.csv', parse_dates=['InvoiceDate'],
                  dtype={'Customer ID': 'string'})

print('rows', len(df))
print(df.dtypes)
print(df['InvoiceDate'].min(), df['InvoiceDate'].max())

df['IsCancel'] = df['Invoice'].astype(str).str.startswith('C')
df['Revenue'] = df['Quantity'] * df['Price']

# Basic sanity checks
print('n missing customer id', df['Customer ID'].isna().sum())
print('n cancelled rows', df['IsCancel'].sum())
print('negative qty non-cancel', ((df['Quantity']<0) & (~df['IsCancel'])).sum())
print('zero/neg price rows', (df['Price']<=0).sum())
print('price<=0 breakdown by cancel', df.loc[df['Price']<=0,'IsCancel'].value_counts())

# Look at stockcodes that aren't real products (e.g. POST, ADJUST, M, D etc.)
print(df['StockCode'].astype(str).str.upper().value_counts().head(20))
