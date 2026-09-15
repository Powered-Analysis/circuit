# Bike-share daily demand analysis: 2011–2012

## Executive takeaways

1. **Weather materially affects demand, especially wet-weather days.** After accounting for season, year, temperature, humidity, wind, and day type, mist/cloud reduces daily rentals by an estimated **9%** versus clear conditions; light rain/snow reduces them by **62%**. The latter estimate is based on only 21 days, so it is directionally strong but less precise.

2. **Temperature is the largest regular weather driver.** Holding the other model inputs constant, a **10°C increase from 10°C to 20°C** is associated with **84% more rentals** (95% confidence interval: **69%–99%**). The relationship flattens around **26°C**, so it should not be extrapolated as a constant “per 10°C” rule.

3. **Demand grew extremely quickly.** Annual rentals rose from **1.243 million in 2011** to **2.050 million in 2012**—a raw increase of **64.9%**. Adjusting statistically for observed weather, season, and calendar composition still leaves an estimated **55.1% increase** in typical daily demand (95% CI: **45.5%–65.3%**).

4. **A mechanical 2013 planning case is ~3.18 million annual rentals** (about **8,710/day**) if the adjusted 2011–12 growth rate repeats and weather/calendar resemble 2012. This is a useful capacity-stress scenario, **not a reliable stand-alone forecast**: only two years of data are available, and growth rates often decelerate as systems mature.

5. **High-demand days are clear, warm, late-spring-to-fall days, and both rider groups matter.** The 74 highest-demand days (top 10%, at least 7,290 rentals) averaged **7,670 rentals**: **6,079 registered** and **1,591 casual**. Registered riders are the larger absolute availability risk; casual demand adds substantial weekend/leisure surges.

---

## Charts for the deck

1. **Daily trend and weather volatility:** `figures/01_daily_demand_weather.png`  
2. **Adjusted weather and temperature effects:** `figures/02_adjusted_weather_temperature.png`  
3. **Peak-demand risk conditions and rider mix:** `figures/03_peak_risk_rider_mix.png`  
4. **Observed growth and 2013 planning case:** `figures/04_growth_forecast.png`  

---

## 1. How weather and season drive demand

### Observed seasonal pattern

The raw daily averages show the system’s strong warm-season cycle:

| Season | Mean daily rentals | Casual share of rentals |
|---|---:|---:|
| Winter | 2,604 | 12.9% |
| Spring | 4,992 | 22.2% |
| Summer | 5,644 | 21.3% |
| Fall | 4,728 | 15.4% |

Summer demand was therefore **2.17 times** winter demand on an unadjusted basis. Spring and summer also have the largest casual-user mix, consistent with leisure and discretionary riding.

However, raw seasonal averages blend together temperature, weather, year-over-year system growth, and calendar composition. To separate these associations, I estimated a daily log-demand regression using:

- year;
- season;
- weather category;
- temperature and temperature squared;
- humidity and wind;
- working-day and holiday indicators.

The log specification is appropriate here because rental counts are positive and effects are more plausibly proportional than fixed-number changes. I used heteroskedasticity- and short-run-autocorrelation-robust standard errors.

### Weather effects, adjusted for other observed conditions

Relative to a clear/few-clouds day:

| Weather condition | Estimated change in rentals | 95% confidence interval | Days in sample |
|---|---:|---:|---:|
| Mist/cloudy | **−9.2%** | −13.6% to −4.5% | 247 |
| Light rain/snow | **−61.5%** | −75.1% to −40.7% | 21 |

The operational implication is clear: **forecasting a light-rain/snow day should trigger a large downward revision to systemwide demand**, while mist/cloud should cause a modest reduction rather than a major capacity change.

The “light rain/snow” category is not a clean rain-only measure—it includes light snow—and it has just 21 observations. It is still a large and statistically distinct signal, but the interval is wide. There are **no weather-category-4 observations** (heavy rain, ice, or thunderstorm), so this dataset cannot quantify the effect of severe-weather closures or disruptions.

### Temperature effect: do not use one constant “10-degree rule”

The estimated temperature response is nonlinear:

- **5°C → 15°C:** **+140%** rentals (95% CI: +112% to +173%)
- **10°C → 20°C:** **+84%** (95% CI: +69% to +99%)
- **15°C → 25°C:** **+40%** (95% CI: +33% to +48%)
- **20°C → 30°C:** **+7%** (95% CI: roughly 0% to +15%)

The fitted demand maximum is near **26°C**. Above that point, the fitted curve declines modestly, though there are fewer very hot days and this part of the curve should be treated more cautiously.

For board use, I would phrase the answer as:

> “Around typical spring conditions, a 10°C warmer day—from 10°C to 20°C—is associated with roughly 84% more rentals, before accounting for the independent effect of rain, humidity, wind, season, year, and day type. The temperature response is strong but flattens in hot weather.”

Even after temperature and weather are included, the model estimates higher demand in spring (**+30%**), summer (**+37%**), and fall (**+45%**) than winter. These seasonal terms may capture daylight, tourism, school/work patterns, and other omitted seasonal factors. They should **not** be interpreted as a causal effect of the season label itself.

---

## 2. Underlying growth and 2013 planning

### What changed from 2011 to 2012?

| Year | Total rentals | Average daily rentals |
|---|---:|---:|
| 2011 | 1,243,103 | 3,406 |
| 2012 | 2,049,576 | 5,600 |

That is a **64.9% raw annual increase**.

After adjusting for the measured weather, temperature, season, humidity, wind, holiday, and working-day mix, the model estimates that typical 2012 daily demand was **55.1% higher** than typical 2011 demand (95% CI: **45.5% to 65.3%**). This means favorable weather composition was not the main explanation for the increase; most of the increase remains associated with the year/system-growth term.

Possible real drivers include network expansion, fleet availability, membership growth, market awareness, pricing, economic conditions, and changes in operations. Those drivers are not in this file, so the model cannot identify which one caused the growth.

### 2013 plan

Applying the estimated 55.1% adjusted growth rate to 2012’s actual annual volume produces:

- **Central planning case: 3.18 million rentals in 2013**
- Equivalent to approximately **8,710 rentals per day**
- Conditional statistical range: **2.98–3.39 million**

This range quantifies uncertainty in the estimated 2011–12 growth coefficient. It **does not include** the much larger strategic uncertainty of whether growth will slow, whether the network changes, or whether weather differs materially from 2012.

**Recommended planning use:**

- Treat **~3.18m** as an **aggressive capacity-planning case**, not the budget baseline.
- Use a scenario range: **3.0m (lower), 3.18m (central continuation), 3.4m (high)**.
- Reforecast monthly in 2013 using actual member growth, fleet/station changes, and weather forecasts. A two-year annual series is insufficient to confidently assert that 55% growth will persist.

---

## 3. Days with the greatest availability risk—and rider differences

The dataset does not record fleet size, station inventories, denied rentals, trip durations, or time of day. Therefore, it cannot directly measure “running out of bikes.” I use the **top 10% of historical daily rentals** as a practical systemwide capacity-risk proxy: **74 days with at least 7,290 rentals**.

These days averaged:

- **7,670 total rentals**
- **6,079 registered rentals** (79.3%)
- **1,591 casual rentals** (20.7%)

For comparison, the other 90% of days averaged **4,148 rentals**.

### Conditions associated with high-demand days

The highest-demand days were disproportionately:

- **Clear:** 13.0% of clear days were in the historical top decile, versus 5.7% of mist/cloudy days and **0%** of light-rain/snow days.
- **Warm:** top-decile days averaged **25.3°C**, versus **19.7°C** on other days.
- **Late spring through fall:** 17.6% of summer days, 12.4% of fall days, and 9.8% of spring days were top-decile days. Winter was effectively absent.
- **In 2012:** all 74 top-decile days occurred in 2012 because system growth shifted the entire demand distribution upward.

For immediate operations, flag days with a forecast combination of **clear weather, roughly 20–27°C, and spring/summer/fall calendar position** for proactive rebalancing and bike availability checks. In a growing system, use a **forward-looking threshold** rather than the historic 7,290 threshold; it will become too low as demand rises.

### Casual vs. registered operating pattern

The groups respond very differently to day type:

| Effect of working day, after weather/season controls | Casual | Registered | Total |
|---|---:|---:|---:|
| Estimated change vs. non-working day | **−59.1%** | **+31.8%** | **+4.8%** |

This is a notable operational result:

- **Registered demand is the core weekday volume risk.** It rises on working days and forms the majority of rentals even on peak days.
- **Casual demand is strongly leisure-oriented.** It falls sharply on working days, but increases the need for bikes on attractive non-working days.
- The total is only slightly higher on working days because the two rider groups offset one another.

Operationally, this argues against one generic allocation rule. Use separate demand profiles:

1. **Weekday clear-weather plan:** prioritize registered commuter availability, likely requiring station-level morning/evening flow management.
2. **Weekend/holiday warm-weather plan:** protect leisure/tourism areas and destinations, with extra bikes for casual surges.
3. **Rain plan:** reduce anticipated systemwide demand, but do not assume station-level balance will be easy—commuter patterns and trip durations may change.

---

## 4. Surprising patterns worth noting

1. **Total demand hides a major rider-mix shift.** Workdays barely change total rentals after controls, but registered and casual riders move in opposite directions. This makes segment-specific operations more valuable than total-demand-only forecasting.

2. **Fall remains unusually strong after temperature adjustment.** Fall’s raw average is below summer’s, but its adjusted seasonal association is the strongest relative to winter. This suggests non-temperature seasonal contributors—potentially daylight, commuting routines, or events—are important.

3. **The single lowest-volume day was extraordinary.** On **2012-10-29**, rentals fell to **22** (2 casual and 20 registered), compared with a dataset average of 4,504. It is coded as light rain/snow with 88% humidity. This observation is operationally important as a disruption case, but it also contributes to the non-normal residuals in the statistical model.

---

## Data checks, limitations, and confidence

**Data quality checks passed:** the file has **731 consecutive daily records** from 2011-01-01 through 2012-12-31, no missing values in the supplied columns, no duplicate dates, and `cnt = casual + registered` on every day.

**Important limitations:**

- This is observational data. Effects described above are **associations**, not definitive causal effects. For example, weather may co-move with unmeasured events, tourism, or operational decisions.
- Daily aggregation masks the periods when stock-outs actually occur. Station-level, hourly, trip-duration, fleet, and denied-rental data are needed for an availability model.
- Temperature, season, and weather are naturally correlated; the model disentangles them statistically but cannot perfectly isolate their real-world mechanisms.
- Only two years are available. The weather findings are reasonably well supported for clear/mist conditions; the annual growth extrapolation is substantially less certain.
- There are no severe-weather-category observations, so no defensible estimate exists for category 4 events.

**Confidence assessment:** high that clear/warm conditions coincide with high demand and light rain/snow sharply reduces it; high that 2012 demand exceeded 2011 substantially even after measured controls; moderate that the fitted temperature peak is near the mid-20s °C; and low-to-moderate that the 2011–12 growth rate will repeat unchanged in 2013.