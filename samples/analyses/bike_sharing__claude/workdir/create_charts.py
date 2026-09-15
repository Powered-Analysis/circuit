import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime

# Set style
sns.set_style("whitegrid")
plt.rcParams['figure.facecolor'] = 'white'
plt.rcParams['font.size'] = 10

# Load data
df = pd.read_csv('data/bike_sharing_day.csv')
df['dteday'] = pd.to_datetime(df['dteday'])
df['temp_celsius'] = df['temp'] * 41
df['month_year'] = df['dteday'].dt.to_period('M')

# ===== CHART 1: Weather & Season Impact =====
fig, ax = plt.subplots(1, 2, figsize=(14, 5))

# Weather impact
weather_map = {1: 'Clear', 2: 'Cloudy', 3: 'Rain/Snow', 4: 'Heavy Rain'}
df['weather_name'] = df['weathersit'].map(weather_map)

weather_stats = df.groupby('weathersit')['cnt'].agg(['mean', 'std']).reset_index()
weather_stats['weather_name'] = weather_stats['weathersit'].map(weather_map)
colors_weather = ['#2ecc71', '#f39c12', '#e74c3c', '#c0392b']

ax[0].bar(weather_stats['weather_name'], weather_stats['mean'], 
          color=colors_weather, alpha=0.8, edgecolor='black', linewidth=1.2)
ax[0].set_ylabel('Rentals per Day', fontsize=11, fontweight='bold')
ax[0].set_title('Weather Impact on Demand', fontsize=12, fontweight='bold')
ax[0].set_ylim(0, 5500)
for i, (name, val) in enumerate(zip(weather_stats['weather_name'], weather_stats['mean'])):
    ax[0].text(i, val + 150, f'{val:.0f}', ha='center', fontweight='bold', fontsize=10)

# Season impact
season_map = {1: 'Winter', 2: 'Spring', 3: 'Summer', 4: 'Fall'}
df['season_name'] = df['season'].map(season_map)

season_stats = df.groupby('season')['cnt'].agg(['mean', 'std']).reset_index()
season_stats['season_name'] = season_stats['season'].map(season_map)
colors_season = ['#3498db', '#2ecc71', '#f39c12', '#e67e22']

ax[1].bar(season_stats['season_name'], season_stats['mean'], 
          color=colors_season, alpha=0.8, edgecolor='black', linewidth=1.2)
ax[1].set_ylabel('Rentals per Day', fontsize=11, fontweight='bold')
ax[1].set_title('Seasonal Demand', fontsize=12, fontweight='bold')
ax[1].set_ylim(0, 6500)
for i, (name, val) in enumerate(zip(season_stats['season_name'], season_stats['mean'])):
    ax[1].text(i, val + 150, f'{val:.0f}', ha='center', fontweight='bold', fontsize=10)

plt.tight_layout()
plt.savefig('figures/01_weather_season_impact.png', dpi=300, bbox_inches='tight')
plt.close()

print('Chart 1: Weather & Season Impact - SAVED')

# ===== CHART 2: Year-over-Year Growth Trend =====
fig, ax = plt.subplots(figsize=(12, 6))

monthly = df.groupby([df['dteday'].dt.to_period('M')])['cnt'].mean()
monthly.index = monthly.index.to_timestamp()

# Split by year
monthly_2011 = df[df['yr'] == 0].groupby([df[df['yr'] == 0]['dteday'].dt.to_period('M')])['cnt'].mean()
monthly_2011.index = monthly_2011.index.to_timestamp()

monthly_2012 = df[df['yr'] == 1].groupby([df[df['yr'] == 1]['dteday'].dt.to_period('M')])['cnt'].mean()
monthly_2012.index = monthly_2012.index.to_timestamp()

ax.plot(monthly_2011.index, monthly_2011.values, marker='o', linewidth=2.5, 
        markersize=8, label='2011', color='#3498db')
ax.plot(monthly_2012.index, monthly_2012.values, marker='s', linewidth=2.5, 
        markersize=8, label='2012', color='#e74c3c')

ax.set_xlabel('Month', fontsize=11, fontweight='bold')
ax.set_ylabel('Average Daily Rentals', fontsize=11, fontweight='bold')
ax.set_title('Growth Trajectory: 2011 vs 2012 (64% YoY growth)', fontsize=12, fontweight='bold')
ax.legend(fontsize=10, loc='upper left')
ax.grid(True, alpha=0.3)
ax.set_ylim(1000, 8000)

plt.tight_layout()
plt.savefig('figures/02_growth_trend.png', dpi=300, bbox_inches='tight')
plt.close()

print('Chart 2: Year-over-Year Growth - SAVED')

# ===== CHART 3: Casual vs Registered by Weather =====
fig, ax = plt.subplots(1, 2, figsize=(14, 5))

# By weather
weather_casual_reg = df.groupby('weathersit')[['casual', 'registered']].mean()
weather_casual_reg.index = [weather_map[i] for i in weather_casual_reg.index]

x = np.arange(len(weather_casual_reg))
width = 0.35

bars1 = ax[0].bar(x - width/2, weather_casual_reg['casual'], width, 
                   label='Casual', color='#f39c12', alpha=0.8, edgecolor='black', linewidth=1.2)
bars2 = ax[0].bar(x + width/2, weather_casual_reg['registered'], width, 
                   label='Registered', color='#3498db', alpha=0.8, edgecolor='black', linewidth=1.2)

ax[0].set_ylabel('Rentals per Day', fontsize=11, fontweight='bold')
ax[0].set_title('User Type Response to Weather', fontsize=12, fontweight='bold')
ax[0].set_xticks(x)
ax[0].set_xticklabels(weather_casual_reg.index, rotation=15, ha='right')
ax[0].legend(fontsize=10)
ax[0].set_ylim(0, 4500)

for bars in [bars1, bars2]:
    for bar in bars:
        height = bar.get_height()
        ax[0].text(bar.get_x() + bar.get_width()/2., height + 100,
                  f'{height:.0f}', ha='center', va='bottom', fontsize=9)

# By season
season_casual_reg = df.groupby('season')[['casual', 'registered']].mean()
season_casual_reg.index = [season_map[i] for i in season_casual_reg.index]

x_season = np.arange(len(season_casual_reg))
bars3 = ax[1].bar(x_season - width/2, season_casual_reg['casual'], width, 
                   label='Casual', color='#f39c12', alpha=0.8, edgecolor='black', linewidth=1.2)
bars4 = ax[1].bar(x_season + width/2, season_casual_reg['registered'], width, 
                   label='Registered', color='#3498db', alpha=0.8, edgecolor='black', linewidth=1.2)

ax[1].set_ylabel('Rentals per Day', fontsize=11, fontweight='bold')
ax[1].set_title('User Type Response to Season', fontsize=12, fontweight='bold')
ax[1].set_xticks(x_season)
ax[1].set_xticklabels(season_casual_reg.index)
ax[1].legend(fontsize=10)
ax[1].set_ylim(0, 5500)

for bars in [bars3, bars4]:
    for bar in bars:
        height = bar.get_height()
        ax[1].text(bar.get_x() + bar.get_width()/2., height + 100,
                  f'{height:.0f}', ha='center', va='bottom', fontsize=9)

plt.tight_layout()
plt.savefig('figures/03_user_segments.png', dpi=300, bbox_inches='tight')
plt.close()

print('Chart 3: User Segments by Weather & Season - SAVED')

# ===== CHART 4: Peak Demand Patterns =====
fig, ax = plt.subplots(figsize=(12, 6))

df['dow_num'] = df['dteday'].dt.dayofweek
df['dow_name'] = df['dteday'].dt.day_name()
day_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

day_stats = df.groupby('dow_name')['cnt'].agg(['mean', 'std']).reindex(day_order)

colors_days = ['#3498db' if d not in ['Saturday', 'Sunday'] else '#e74c3c' for d in day_order]

bars = ax.bar(range(len(day_order)), day_stats['mean'], 
              color=colors_days, alpha=0.8, edgecolor='black', linewidth=1.2,
              yerr=day_stats['std'], capsize=5, error_kw={'linewidth': 1.5})

ax.set_xticks(range(len(day_order)))
ax.set_xticklabels(day_order, rotation=45, ha='right')
ax.set_ylabel('Average Daily Rentals', fontsize=11, fontweight='bold')
ax.set_title('Weekly Demand Pattern (Blue=Weekday, Red=Weekend)', fontsize=12, fontweight='bold')
ax.set_ylim(3500, 5000)

for i, (day, val, std) in enumerate(zip(day_order, day_stats['mean'], day_stats['std'])):
    ax.text(i, val + std + 50, f'{val:.0f}', ha='center', fontweight='bold', fontsize=10)

# Add legend
from matplotlib.patches import Patch
legend_elements = [Patch(facecolor='#3498db', alpha=0.8, edgecolor='black', label='Weekday'),
                   Patch(facecolor='#e74c3c', alpha=0.8, edgecolor='black', label='Weekend')]
ax.legend(handles=legend_elements, fontsize=10, loc='lower left')

plt.tight_layout()
plt.savefig('figures/04_weekly_pattern.png', dpi=300, bbox_inches='tight')
plt.close()

print('Chart 4: Weekly Demand Pattern - SAVED')
print('\nAll charts created successfully!')

