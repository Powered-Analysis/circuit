import pandas as pd
import numpy as np

pd.set_option('display.width', 140)
pd.set_option('display.max_columns', 30)

df = pd.read_csv('data/bank_marketing.csv', sep=';')
df['y_bin'] = (df['y'] == 'yes').astype(int)

print('N rows:', len(df))
print('Overall subscription rate: %.2f%%' % (df.y_bin.mean()*100))
print()

# ---- Basic missing / unknown check
for c in ['job','marital','education','default','housing','loan']:
    print(c, 'unknown count:', (df[c]=='unknown').sum())
print()

# ---- Duration note: duration only known after call, drop from 'actionable driver' framing but report
print('Duration by outcome:')
print(df.groupby('y')['duration'].describe()[['mean','50%']])
print()

# ---- pdays / previous / poutcome
print('poutcome counts:')
print(df.poutcome.value_counts())
print()
print('Subscription rate by poutcome:')
print(df.groupby('poutcome')['y_bin'].mean().sort_values(ascending=False))
print()

print('previous contact (pdays==999 = never contacted before):')
df['prior_contact'] = np.where(df.pdays==999, 'never_contacted_before', 'contacted_before')
print(df.groupby('prior_contact')['y_bin'].agg(['mean','count']))
print()

# ---- job
print('Subscription rate by job:')
print(df.groupby('job')['y_bin'].agg(['mean','count']).sort_values('mean', ascending=False))
print()

# ---- age bins
df['age_bin'] = pd.cut(df.age, bins=[17,25,30,40,50,60,70,100])
print('Subscription rate by age bin:')
print(df.groupby('age_bin')['y_bin'].agg(['mean','count']))
print()

# ---- education
print('Subscription rate by education:')
print(df.groupby('education')['y_bin'].agg(['mean','count']).sort_values('mean', ascending=False))
print()

# ---- marital
print('Subscription rate by marital:')
print(df.groupby('marital')['y_bin'].agg(['mean','count']).sort_values('mean', ascending=False))
print()

# ---- default/housing/loan
for c in ['default','housing','loan']:
    print(f'Subscription rate by {c}:')
    print(df.groupby(c)['y_bin'].agg(['mean','count']))
    print()

# ---- contact channel
print('Subscription rate by contact channel:')
print(df.groupby('contact')['y_bin'].agg(['mean','count']))
print()

# ---- month
month_order = ['mar','apr','may','jun','jul','aug','sep','oct','nov','dec']
print('Subscription rate by month:')
print(df.groupby('month')['y_bin'].agg(['mean','count']).reindex(month_order))
print()

# ---- day of week
dow_order = ['mon','tue','wed','thu','fri']
print('Subscription rate by day_of_week:')
print(df.groupby('day_of_week')['y_bin'].agg(['mean','count']).reindex(dow_order))
print()

# ---- campaign (number of contacts this campaign)
print('Subscription rate by campaign (# contacts), capped at 10:')
df['campaign_capped'] = df.campaign.clip(upper=10)
print(df.groupby('campaign_capped')['y_bin'].agg(['mean','count']))
print()

# ---- economic indicators correlation
print('Correlation of econ indicators with y_bin:')
for c in ['emp.var.rate','cons.price.idx','cons.conf.idx','euribor3m','nr.employed']:
    print(c, df[c].corr(df.y_bin).round(3))
print()

df.to_pickle('df.pkl')
