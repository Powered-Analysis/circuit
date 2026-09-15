import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import os

os.makedirs('figures', exist_ok=True)

BLUE = '#2a78d6'
ORANGE = '#eb6834'
AQUA = '#1baf7a'
YELLOW = '#eda100'
RED = '#e34948'
GRAY_TEXT = '#52514e'
GRAY_AXIS = '#c9c8c0'

plt.rcParams.update({
    'font.size': 11,
    'axes.edgecolor': GRAY_AXIS,
    'axes.labelcolor': '#0b0b0b',
    'text.color': '#0b0b0b',
    'xtick.color': GRAY_TEXT,
    'ytick.color': GRAY_TEXT,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.grid': True,
    'grid.color': '#eceae4',
    'grid.linewidth': 0.8,
    'figure.facecolor': 'white',
    'axes.facecolor': 'white',
})

df = pd.read_csv('data/bike_sharing_day.csv', parse_dates=['dteday'])
season_map = {1:'Winter',2:'Spring',3:'Summer',4:'Fall'}
weather_map = {1:'Clear', 2:'Mist/Cloudy', 3:'Light Snow/Rain', 4:'Heavy Rain/Storm'}
df['season_name'] = df['season'].map(season_map)
df['weather_name'] = df['weathersit'].map(weather_map)
df['temp_c'] = df['temp']*41
df['month'] = df['dteday'].dt.month
df['year'] = df['dteday'].dt.year

# ---------- Chart 1: Monthly average rentals, 2011 vs 2012 ----------
monthly = df.groupby(['year','month'])['cnt'].mean().reset_index()
fig, ax = plt.subplots(figsize=(7.5,4.5))
months = range(1,13)
m2011 = monthly[monthly.year==2011].set_index('month')['cnt'].reindex(months)
m2012 = monthly[monthly.year==2012].set_index('month')['cnt'].reindex(months)
ax.plot(months, m2011, color=BLUE, linewidth=2.5, marker='o', markersize=4, label='2011')
ax.plot(months, m2012, color=ORANGE, linewidth=2.5, marker='o', markersize=4, label='2012')
ax.set_xticks(list(months))
ax.set_xticklabels(['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'])
ax.set_ylabel('Avg daily rentals')
ax.set_title('Demand grew ~64% year-over-year, same seasonal shape', loc='left', fontweight='bold', fontsize=12)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))
ax.legend(frameon=False, loc='upper left')
ax.set_ylim(bottom=0)
fig.tight_layout()
fig.savefig('figures/01_monthly_trend_by_year.png', dpi=160)
plt.close(fig)

# ---------- Chart 2: Effect of weather on rentals (bar, model-adjusted context via raw avg + N) ----------
weather_order = ['Clear','Mist/Cloudy','Light Snow/Rain']
w = df[df.weather_name.isin(weather_order)].groupby('weather_name')['cnt'].agg(['mean','count']).reindex(weather_order)
fig, ax = plt.subplots(figsize=(7,4.5))
colors = [BLUE, AQUA, RED]
bars = ax.bar(w.index, w['mean'], color=colors, width=0.55)
for b, (idx, row) in zip(bars, w.iterrows()):
    ax.text(b.get_x()+b.get_width()/2, row['mean']+120, f"{row['mean']:,.0f}\n(n={int(row['count'])})",
            ha='center', va='bottom', fontsize=9.5, color=GRAY_TEXT)
ax.set_ylabel('Avg daily rentals')
ax.set_title('Rain cuts daily rentals by ~1,900 vs. clear skies', loc='left', fontweight='bold', fontsize=12)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))
ax.set_ylim(0, 5700)
fig.tight_layout()
fig.savefig('figures/02_weather_effect.png', dpi=160)
plt.close(fig)

# ---------- Chart 3: Casual vs Registered by day type ----------
wd = df.groupby('workingday')[['casual','registered']].mean()
labels = ['Weekend / Holiday', 'Working day']
casual_vals = [wd.loc[0,'casual'], wd.loc[1,'casual']]
reg_vals = [wd.loc[0,'registered'], wd.loc[1,'registered']]
fig, ax = plt.subplots(figsize=(7,4.5))
x = np.arange(2)
width = 0.5
b1 = ax.bar(x, reg_vals, width, color=BLUE, label='Registered (members)')
b2 = ax.bar(x, casual_vals, width, bottom=reg_vals, color=YELLOW, label='Casual (non-members)')
for i in range(2):
    total = reg_vals[i]+casual_vals[i]
    ax.text(x[i], total+80, f'{total:,.0f}', ha='center', fontweight='bold', fontsize=10)
    ax.text(x[i], reg_vals[i]/2, f'{reg_vals[i]:,.0f}', ha='center', va='center', color='white', fontsize=9)
    ax.text(x[i], reg_vals[i]+casual_vals[i]/2, f'{casual_vals[i]:,.0f}', ha='center', va='center', color='#0b0b0b', fontsize=9)
ax.set_xticks(x)
ax.set_xticklabels(labels)
ax.set_ylabel('Avg daily rentals')
ax.set_title('Casual riders are 2.3x more common on weekends', loc='left', fontweight='bold', fontsize=12)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))
ax.legend(frameon=False, loc='upper left')
ax.set_ylim(0, 5600)
fig.tight_layout()
fig.savefig('figures/03_casual_vs_registered.png', dpi=160)
plt.close(fig)

# ---------- Chart 4: Temperature vs rentals scatter, colored by season ----------
fig, ax = plt.subplots(figsize=(7.5,4.8))
season_colors = {'Winter':BLUE, 'Spring':AQUA, 'Summer':ORANGE, 'Fall':RED}
for s, c in season_colors.items():
    sub = df[df.season_name==s]
    ax.scatter(sub['temp_c'], sub['cnt'], s=16, color=c, alpha=0.7, label=s, edgecolors='none')
ax.set_xlabel('Temperature (°C)')
ax.set_ylabel('Daily rentals')
ax.set_title('Rentals rise with temperature, but flatten and drop past ~30°C', loc='left', fontweight='bold', fontsize=12)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))
ax.legend(frameon=False, loc='upper left', ncol=2)
fig.tight_layout()
fig.savefig('figures/04_temp_vs_demand_by_season.png', dpi=160)
plt.close(fig)

print("Charts saved to figures/")
