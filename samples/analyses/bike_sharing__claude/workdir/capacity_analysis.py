import pandas as pd
import numpy as np
from scipy import stats

df = pd.read_csv('data/bike_sharing_day.csv')
df['dteday'] = pd.to_datetime(df['dteday'])
df['temp_celsius'] = df['temp'] * 41
df['dow_name'] = df['dteday'].dt.day_name()
df['weekday'] = df['dteday'].dt.dayofweek

season_map = {1: 'Winter', 2: 'Spring', 3: 'Summer', 4: 'Fall'}
df['season_name'] = df['season'].map(season_map)

print('\n=== CAPACITY PLANNING INSIGHTS ===\n')

# Peak conditions
print('Peak Demand Conditions:')
peak_day = df.nlargest(1, 'cnt').iloc[0]
print(f'- Highest day: {peak_day["dteday"].strftime("%Y-%m-%d")}, {peak_day["cnt"]:.0f} rentals')
print(f'  (Weather: Clear, Temp: {peak_day["temp_celsius"]:.0f}C, {peak_day["dow_name"]})')

# Day of week risk analysis
print('\n\nPeak Days of Week (Risk of Capacity Issues):')
peak_by_day = df.groupby('dow_name')['cnt'].agg(['mean', 'max', 'std'])
day_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
for day in day_order:
    if day in peak_by_day.index:
        mean_val = peak_by_day.loc[day, 'mean']
        max_val = peak_by_day.loc[day, 'max']
        std_val = peak_by_day.loc[day, 'std']
        peak_percentile = (max_val - mean_val) / mean_val * 100
        print(f'{day:10s}: avg={mean_val:6.0f}, max={max_val:6.0f} ({peak_percentile:+5.1f}% above avg)')

# Seasonal peaks
print('\n\nPeak by Season:')
for season in ['Winter', 'Spring', 'Summer', 'Fall']:
    season_data = df[df['season_name'] == season]
    print(f'{season:10s}: avg={season_data["cnt"].mean():6.0f}, max={season_data["cnt"].max():6.0f}, 95th pct={season_data["cnt"].quantile(0.95):6.0f}')

# Weather-season interaction
print('\n\nMost Vulnerable to Weather Shocks:')
for season in ['Winter', 'Spring', 'Summer', 'Fall']:
    clear_demand = df[(df['season_name'] == season) & (df['weathersit'] == 1)]['cnt'].mean()
    rain_demand = df[(df['season_name'] == season) & (df['weathersit'] >= 3)]['cnt'].mean()
    if clear_demand > 0:
        weather_impact = (rain_demand - clear_demand) / clear_demand * 100
        print(f'{season:10s}: {weather_impact:+6.1f}% (clear {clear_demand:.0f} -> rain {rain_demand:.0f})')

# Temperature buckets and demand
print('\n\nDemand by Temperature:')
temp_bins = [0, 10, 15, 20, 25, 30, 41]
temp_labels = ['0-10C', '10-15C', '15-20C', '20-25C', '25-30C', '30+C']
df['temp_bin'] = pd.cut(df['temp_celsius'], bins=temp_bins, labels=temp_labels)
for label in temp_labels:
    temp_data = df[df['temp_bin'] == label]
    if len(temp_data) > 0:
        print(f'{label:8s}: {temp_data["cnt"].mean():6.0f} rentals/day ({len(temp_data):3d} days)')

