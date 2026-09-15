import pandas as pd
import numpy as np
from scipy import stats
from statsmodels.formula.api import ols
import warnings
warnings.filterwarnings('ignore')

df = pd.read_csv('data/bike_sharing_day.csv')
df['dteday'] = pd.to_datetime(df['dteday'])
df['temp_celsius'] = df['temp'] * 41
df['dow_name'] = df['dteday'].dt.day_name()
df['is_rainy'] = (df['weathersit'] >= 3).astype(int)

print('\n=== REGRESSION: IMPACT OF WEATHER AND SEASON ===')
model = ols('cnt ~ temp_celsius + hum + is_rainy + C(season) + workingday', data=df).fit()
print(f'\nModel R-squared: {model.rsquared:.3f}')
print('\nEffect sizes (each unit):\n')
for param, coef in model.params.items():
    if 'Intercept' not in param:
        print(f'{param:20s}: {coef:8.1f}')

print('\n\n=== SPECIAL PATTERNS ===')
# Working day effect
working_avg = df[df['workingday'] == 1]['cnt'].mean()
non_working_avg = df[df['workingday'] == 0]['cnt'].mean()
print(f'Working days: {working_avg:.0f} rentals/day')
print(f'Non-working: {non_working_avg:.0f} rentals/day ({((non_working_avg-working_avg)/working_avg)*100:+.1f}%)')

# Humidity effect
low_hum = df[df['hum'] < 0.4]['cnt'].mean()
high_hum = df[df['hum'] > 0.7]['cnt'].mean()
print(f'\nLow humidity (<40%): {low_hum:.0f} rentals/day')
print(f'High humidity (>70%): {high_hum:.0f} rentals/day ({((high_hum-low_hum)/low_hum)*100:+.1f}%)')

# Month over month growth
print('\n\nMonth-to-month growth (2012 vs 2011):')
for month in range(1, 13):
    d11 = df[(df['mnth'] == month) & (df['yr'] == 0)]['cnt'].mean()
    d12 = df[(df['mnth'] == month) & (df['yr'] == 1)]['cnt'].mean()
    if d11 > 0:
        growth = (d12 - d11) / d11 * 100
        month_name = pd.Timestamp(2011, month, 1).strftime('%b')
        print(f'{month_name}: {d11:5.0f} -> {d12:5.0f} ({growth:+6.1f}%)')

