import pandas as pd, numpy as np
import statsmodels.api as sm
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

df = pd.read_pickle('df.pkl')

# ---- Logistic regression WITHOUT duration (pre-call actionable factors only)
cat_cols = ['job','marital','education','default','housing','loan','contact','month','day_of_week','poutcome']
num_cols = ['age','campaign','pdays','previous','emp.var.rate','cons.price.idx','cons.conf.idx','euribor3m','nr.employed']

X = pd.get_dummies(df[cat_cols+num_cols], columns=cat_cols, drop_first=True)
X = sm.add_constant(X.astype(float))
y = df['y_bin']

model = sm.Logit(y, X).fit(disp=0, maxiter=200)
params = model.params.drop('const').sort_values()
print('=== Top negative coefficients (pre-call model, no duration) ===')
print(params.head(10))
print('=== Top positive coefficients ===')
print(params.tail(10))
print()
print('Pseudo R2:', model.prsquared)
print()

# Odds ratios for key vars
or_table = np.exp(params).sort_values()
print('Odds ratios (sorted):')
print(or_table)

# ---- Segment: prior success x job x contact
seg = df[(df.poutcome=='success')]
print()
print('Prior-success clients: n=%d, subscribe rate=%.1f%%' % (len(seg), seg.y_bin.mean()*100))

# top combined segment: student/retired + cellular + not previously failed
df['age_group'] = np.where(df.age<=25,'young(<=25)', np.where(df.age>=60,'senior(60+)','middle(26-59)'))
print()
print('By age_group x contact:')
print(df.groupby(['age_group','contact'])['y_bin'].agg(['mean','count']))

# best segment definition for recommendation: age_group in young/senior OR job in student/retired, cellular contact
df['priority_segment'] = (
    ((df.age_group!='middle(26-59)') | (df.job.isin(['student','retired']))) & (df.contact=='cellular')
)
print()
print('Priority segment (young/senior or student/retired, cellular):')
print(df.groupby('priority_segment')['y_bin'].agg(['mean','count']))

# de-prioritize segment: blue-collar/services/entrepreneur, telephone, no prior success, high campaign count already
df['deprioritize_segment'] = (
    df.job.isin(['blue-collar','services','entrepreneur']) & (df.contact=='telephone') & (df.poutcome!='success')
)
print()
print('Deprioritize segment:')
print(df.groupby('deprioritize_segment')['y_bin'].agg(['mean','count']))

# campaign attempts >=5 outcome overall
print()
print('Attempts>=5 vs <5:')
df['many_attempts'] = df.campaign>=5
print(df.groupby('many_attempts')['y_bin'].agg(['mean','count']))

# ---- Simulated lift calc: what if we (a) drop bottom 20% least responsive combos and reallocate to top, keep total calls same
# simpler: compute weighted rate achievable if we shift mix toward cellular + favorable months + avoid >5 attempts + prioritize prior-success/student/retired
baseline_rate = df.y_bin.mean()

# scenario: restrict to cellular channel only (drop telephone), keep same n calls proportion is moot -> report rate diff
cellular_rate = df[df.contact=='cellular'].y_bin.mean()
telephone_rate = df[df.contact=='telephone'].y_bin.mean()
print()
print(f'Baseline rate {baseline_rate:.4f}, cellular-only rate {cellular_rate:.4f}, telephone-only {telephone_rate:.4f}')

# scenario: cap attempts at 3
capped = df[df.campaign<=3]
print('Rate if we only count calls where campaign<=3 (i.e. stop after 3 attempts):', capped.y_bin.mean(), 'covering', len(capped),'/',len(df),'calls')

# favorable months (mar,sep,oct,dec) vs rest
fav_months = ['mar','sep','oct','dec']
fav = df[df.month.isin(fav_months)]
unfav = df[~df.month.isin(fav_months)]
print('Favorable months rate:', fav.y_bin.mean(), 'n=',len(fav))
print('Unfavorable months rate:', unfav.y_bin.mean(), 'n=',len(unfav))

# ---- Figures
fig, axes = plt.subplots(2,2, figsize=(13,10))

# 1. subscription rate by job
job_rate = df.groupby('job')['y_bin'].mean().sort_values(ascending=False)
sns.barplot(x=job_rate.values*100, y=job_rate.index, ax=axes[0,0], color='#4C72B0')
axes[0,0].set_title('Subscription rate by job (%)')
axes[0,0].set_xlabel('Subscription rate (%)')

# 2. by month in calendar order
month_order = ['mar','apr','may','jun','jul','aug','sep','oct','nov','dec']
month_rate = df.groupby('month')['y_bin'].mean().reindex(month_order)*100
sns.barplot(x=month_rate.index, y=month_rate.values, ax=axes[0,1], color='#55A868')
axes[0,1].set_title('Subscription rate by month (%)')
axes[0,1].set_ylabel('Subscription rate (%)')

# 3. by campaign attempt count
camp_rate = df.assign(campaign_capped=df.campaign.clip(upper=10)).groupby('campaign_capped')['y_bin'].mean()*100
sns.barplot(x=camp_rate.index, y=camp_rate.values, ax=axes[1,0], color='#C44E52')
axes[1,0].set_title('Subscription rate by # contact attempts (10=10+)')
axes[1,0].set_xlabel('Number of attempts this campaign')
axes[1,0].set_ylabel('Subscription rate (%)')

# 4. poutcome + contact
pt = df.groupby(['poutcome','contact'])['y_bin'].mean().unstack()*100
pt.plot(kind='bar', ax=axes[1,1], color=['#4C72B0','#DD8452'])
axes[1,1].set_title('Subscription rate: prior outcome x channel (%)')
axes[1,1].set_ylabel('Subscription rate (%)')
axes[1,1].legend(title='channel')

plt.tight_layout()
plt.savefig('figures/drivers_overview.png', dpi=130)
print('saved figure')
