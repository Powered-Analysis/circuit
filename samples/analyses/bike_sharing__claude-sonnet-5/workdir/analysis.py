import pandas as pd
import numpy as np
import statsmodels.api as sm

pd.set_option('display.width', 140)
df = pd.read_csv('data/bike_sharing_day.csv', parse_dates=['dteday'])

season_map = {1:'Winter',2:'Spring',3:'Summer',4:'Fall'}
weather_map = {1:'Clear', 2:'Mist/Cloudy', 3:'Light Snow/Rain', 4:'Heavy Rain/Storm'}
df['season_name'] = df['season'].map(season_map)
df['weather_name'] = df['weathersit'].map(weather_map)
df['temp_c'] = df['temp']*41
df['atemp_c'] = df['atemp']*50
df['hum_pct'] = df['hum']*100
df['wind_kph'] = df['windspeed']*67
df['year'] = df['dteday'].dt.year

print("=== BASIC STATS ===")
print(df[['cnt','casual','registered']].describe())

print("\n=== BY YEAR ===")
print(df.groupby('year')['cnt'].agg(['mean','sum','count']))

print("\n=== BY SEASON ===")
print(df.groupby('season_name')['cnt'].agg(['mean','count']).reindex(['Winter','Spring','Summer','Fall']))

print("\n=== BY WEATHER ===")
print(df.groupby('weather_name')['cnt'].agg(['mean','count']))

print("\n=== BY WEATHER x YEAR ===")
print(df.groupby(['weather_name','year'])['cnt'].agg(['mean','count']))

print("\n=== Correlations with cnt ===")
print(df[['temp_c','atemp_c','hum_pct','wind_kph','cnt']].corr()['cnt'])

# ---- Regression model: control for weather/season/trend ----
# trend var = days since start (for growth trend)
df['t'] = (df['dteday'] - df['dteday'].min()).dt.days

X = df[['t','temp_c','hum_pct','wind_kph','workingday','holiday']].copy()
# season dummies (winter baseline)
for s in ['Spring','Summer','Fall']:
    X[f'season_{s}'] = (df['season_name']==s).astype(int)
# weather dummies (clear baseline)
for w in ['Mist/Cloudy','Light Snow/Rain','Heavy Rain/Storm']:
    X[f'weather_{w}'] = (df['weather_name']==w).astype(int)

X = sm.add_constant(X)
y = df['cnt']
model = sm.OLS(y, X.astype(float)).fit()
print("\n=== OLS MODEL: cnt ~ trend + weather + season + temp + hum + wind + workingday + holiday ===")
print(model.summary())

# Effect of 10C warmer day (marginal, holding others constant) -> since temp_c coefficient is per 1C, multiply by 10
temp_coef = model.params['temp_c']
print(f"\nEffect of +10C temp on cnt: {temp_coef*10:.1f} rentals/day")

# Effect of rainy day (weather 3) vs clear
rain_coef = model.params['weather_Light Snow/Rain']
mist_coef = model.params['weather_Mist/Cloudy']
print(f"Effect of Light Snow/Rain vs Clear: {rain_coef:.1f} rentals/day")
print(f"Effect of Mist/Cloudy vs Clear: {mist_coef:.1f} rentals/day")

# trend per day and per year
trend_coef = model.params['t']
print(f"Trend: {trend_coef:.2f} rentals/day per day => {trend_coef*365:.0f} rentals/day per year (net of weather/season)")

# Compare to raw yoy growth
y2011 = df[df.year==2011]['cnt'].mean()
y2012 = df[df.year==2012]['cnt'].mean()
print(f"\nRaw avg daily rentals 2011: {y2011:.0f}, 2012: {y2012:.0f}, raw YoY change: {(y2012/y2011-1)*100:.1f}%")

# ---- Casual vs Registered patterns ----
print("\n=== Casual vs Registered by workingday ===")
print(df.groupby('workingday')[['casual','registered','cnt']].mean())

print("\n=== Casual vs Registered by weekday (0=Sun) ===")
print(df.groupby('weekday')[['casual','registered','cnt']].mean())

print("\n=== Casual share of total ===")
df['casual_share'] = df['casual']/df['cnt']
print(df.groupby('workingday')['casual_share'].mean())
print(df.groupby('season_name')['casual_share'].mean())

# ---- Capacity risk: top demand days ----
print("\n=== Top 15 highest demand days ===")
top = df.nlargest(15, 'cnt')[['dteday','season_name','weather_name','workingday','holiday','temp_c','cnt','casual','registered']]
print(top)

print("\n=== 95th/99th percentile cnt ===")
print(df['cnt'].quantile([0.9,0.95,0.99]))

# What conditions correlate with high-demand days (top decile)?
thresh = df['cnt'].quantile(0.9)
high = df[df['cnt']>=thresh]
print(f"\nHigh-demand days (>= {thresh:.0f}), n={len(high)}")
print(high['season_name'].value_counts())
print(high['weather_name'].value_counts())
print(high['workingday'].value_counts())
print("avg temp_c on high days:", high['temp_c'].mean(), "vs overall:", df['temp_c'].mean())

# Registered vs Casual growth yoy
print("\n=== Casual/Registered YoY ===")
print(df.groupby('year')[['casual','registered']].mean())

# Weekend vs weekday split for casual/registered
print("\n=== weekday(1) vs weekend(0) workingday avg ===")
wd = df.groupby('workingday')[['casual','registered']].mean()
print(wd)
print("casual weekend/weekday ratio:", wd.loc[0,'casual']/wd.loc[1,'casual'])
print("registered weekend/weekday ratio:", wd.loc[0,'registered']/wd.loc[1,'registered'])

# holiday effect
print("\n=== holiday effect ===")
print(df.groupby('holiday')[['casual','registered','cnt']].mean())

# extreme weather / windspeed outliers - any weathersit 4?
print("\nweathersit==4 days:", (df['weathersit']==4).sum())
print(df[df['weathersit']==4][['dteday','cnt','weather_name']])

# check windspeed effect
print("\nwind coef:", model.params['wind_kph'], "per 10kph:", model.params['wind_kph']*10)
print("hum coef:", model.params['hum_pct'], "per 10pct:", model.params['hum_pct']*10)

model.save('model.pickle') if False else None
