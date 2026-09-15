import pandas as pd
import numpy as np
from scipy import stats
import warnings
warnings.filterwarnings('ignore')

df = pd.read_csv('data/bike_sharing_day.csv')
df['dteday'] = pd.to_datetime(df['dteday'])

df['temp_celsius'] = df['temp'] * 41
df['hum_percent'] = df['hum'] * 100

season_map = {1: 'Winter', 2: 'Spring', 3: 'Summer', 4: 'Fall'}
weather_map = {1: 'Clear', 2: 'Cloudy', 3: 'Rain/Snow', 4: 'Heavy Rain'}
df['season_name'] = df['season'].map(season_map)
df['weather_name'] = df['weathersit'].map(weather_map)

print('\n=== WEATHER IMPACT ===')
clear_avg = df[df['weathersit'] == 1]['cnt'].mean()
rainy_avg = df[df['weathersit'] == 3]['cnt'].mean()
cloudy_avg = df[df['weathersit'] == 2]['cnt'].mean()

print(f'Clear days: {clear_avg:.0f} rentals/day')
print(f'Cloudy: {cloudy_avg:.0f}/day ({((cloudy_avg - clear_avg) / clear_avg) * 100:+.1f}%)')
print(f'Rain/Snow: {rainy_avg:.0f}/day ({((rainy_avg - clear_avg) / clear_avg) * 100:+.1f}%)')

print('\n=== SEASON ANALYSIS ===')
for season in ['Winter', 'Spring', 'Summer', 'Fall']:
    season_data = df[df['season_name'] == season]
    print(f'{season}: {season_data["cnt"].mean():.0f} rentals/day')

print('\n=== YEAR-OVER-YEAR GROWTH ===')
avg_2011 = df[df['yr'] == 0]['cnt'].mean()
avg_2012 = df[df['yr'] == 1]['cnt'].mean()
growth = (avg_2012 - avg_2011) / avg_2011 * 100
print(f'2011: {avg_2011:.0f} rentals/day')
print(f'2012: {avg_2012:.0f} rentals/day')
print(f'Growth: {growth:.1f}%')

print('\n=== TEMPERATURE SENSITIVITY ===')
slope, intercept, r_value, p_val, std_err = stats.linregress(df['temp_celsius'], df['cnt'])
print(f'Per 1C increase: +{slope:.0f} rentals')
print(f'Per 10C increase: +{slope*10:.0f} rentals')
print(f'R-squared: {r_value**2:.3f}')

print('\n=== CASUAL VS REGISTERED ===')
casual_pct = (df['casual'].mean() / df['cnt'].mean()) * 100
reg_pct = (df['registered'].mean() / df['cnt'].mean()) * 100
print(f'Casual: {df["casual"].mean():.0f}/day ({casual_pct:.1f}%)')
print(f'Registered: {df["registered"].mean():.0f}/day ({reg_pct:.1f}%)')

print('\n=== WEATHER SENSITIVITY BY USER TYPE ===')
casual_clear = df[df['weathersit'] == 1]['casual'].mean()
casual_rain = df[df['weathersit'] == 3]['casual'].mean()
reg_clear = df[df['weathersit'] == 1]['registered'].mean()
reg_rain = df[df['weathersit'] == 3]['registered'].mean()

print(f'Casual on clear: {casual_clear:.0f}, rain: {casual_rain:.0f} ({((casual_rain-casual_clear)/casual_clear)*100:+.1f}%)')
print(f'Registered on clear: {reg_clear:.0f}, rain: {reg_rain:.0f} ({((reg_rain-reg_clear)/reg_clear)*100:+.1f}%)')
