import pandas as pd
import numpy as np
from scipy import stats
from statsmodels.formula.api import ols
import warnings
warnings.filterwarnings('ignore')

df = pd.read_csv('data/bike_sharing_day.csv')
df['dteday'] = pd.to_datetime(df['dteday'])
df['temp_celsius'] = df['temp'] * 41
df['month_year'] = df['dteday'].dt.to_period('M')
df['dow_name'] = df['dteday'].dt.day_name()

season_map = {1: 'Winter', 2: 'Spring', 3: 'Summer', 4: 'Fall'}
df['season_name'] = df['season'].map(season_map)
df['is_rainy'] = (df['weathersit'] >= 3).astype(int)

print('\n=== PEAK DEMAND ANALYSIS ===')
print('\nBy day of week:')
day_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
for day in day_order:
    day_data = df[df['dow_name'] == day]
    if len(day_data) > 0:
        casual = day_data['casual'].mean()
        registered = day_data['registered'].mean()
        total = casual + registered
        print(f'{day:10s}: {total:6.0f} total ({casual:5.0f} casual, {registered:6.0f} reg)')

print('\n\nHighest demand days (top 10):')
top_days = df.nlargest(10, 'cnt')[['dteday', 'cnt', 'casual', 'registered', 'weathersit', 'temp_celsius', 'workingday']]
for idx, row in top_days.iterrows():
    weather_map = {1: 'Clear', 2: 'Cloudy', 3: 'Rain', 4: 'Heavy'}
    print(f'{row["dteday"].strftime("%Y-%m-%d")} ({row["dteday"].strftime("%A")}): {row["cnt"]:.0f} ({row["temp_celsius"]:.0f}C, {weather_map[int(row["weathersit"])]})')

print('\n\nLowest demand days (bottom 10):')
bottom_days = df.nsmallest(10, 'cnt')[['dteday', 'cnt', 'casual', 'registered', 'weathersit', 'temp_celsius', 'workingday']]
for idx, row in bottom_days.iterrows():
    weather_map = {1: 'Clear', 2: 'Cloudy', 3: 'Rain', 4: 'Heavy'}
    print(f'{row["dteday"].strftime("%Y-%m-%d")} ({row["dteday"].strftime("%A")}): {row["cnt"]:.0f} ({row["temp_celsius"]:.0f}C, {weather_map[int(row["weathersit"])]})')

print('\n\n=== REGRESSION: IMPACT OF WEATHER AND SEASON ===')
# Build a model
model = ols('cnt ~ temp_celsius + hum + is_rainy + season + workingday + C(month)', data=df).fit()
print(f'\nR-squared: {model.rsquared:.3f}')
print('\nCoefficients:')
for param, coef in model.params.items():
    if 'Intercept' not in param:
        print(f'{param:20s}: {coef:8.1f}')

print('\n\n=== ANOMALIES AND PATTERNS ===')
# Look for working day effects
working_avg = df[df['workingday'] == 1]['cnt'].mean()
non_working_avg = df[df['workingday'] == 0]['cnt'].mean()
print(f'\nWorking days: {working_avg:.0f} rentals/day')
print(f'Holidays/weekends: {non_working_avg:.0f} rentals/day ({((non_working_avg-working_avg)/working_avg)*100:+.1f}%)')

# Humidity effect
low_hum = df[df['hum'] < 0.4]['cnt'].mean()
high_hum = df[df['hum'] > 0.7]['cnt'].mean()
print(f'\nLow humidity: {low_hum:.0f} rentals/day')
print(f'High humidity: {high_hum:.0f} rentals/day ({((high_hum-low_hum)/low_hum)*100:+.1f}%)')

# Growth by month in 2012 vs 2011
print('\n\nMonth-over-month comparison (2012 vs 2011):')
for month in range(1, 13):
    data_2011 = df[(df['mnth'] == month) & (df['yr'] == 0)]['cnt'].mean()
    data_2012 = df[(df['mnth'] == month) & (df['yr'] == 1)]['cnt'].mean()
    if data_2011 > 0:
        growth = (data_2012 - data_2011) / data_2011 * 100
        month_name = pd.Timestamp(2011, month, 1).strftime('%B')
        print(f'{month_name:12s}: 2011={data_2011:5.0f}, 2012={data_2012:5.0f} ({growth:+5.1f}%)')
