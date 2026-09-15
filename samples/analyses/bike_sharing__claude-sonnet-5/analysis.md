# Bike-Share Demand Analysis: 2011–2012 Daily Data

**To:** Operations leadership | **From:** Data analysis | **Re:** Board deck inputs on weather, growth, and capacity risk

I analyzed all 731 days of the 2011–2012 dataset (daily totals of casual, registered, and total rentals `cnt`, plus weather and calendar fields). Below are the four answers you asked for, each with the numbers behind it, plus the two charts and two supporting charts you can drop straight into the deck.

**Method note:** To separate "it's a growth trend" from "it's just nicer weather," I ran a multiple regression of daily rentals on a linear time trend, temperature, humidity, windspeed, season, weather condition, and working-day/holiday flags (R² = 0.79, meaning these factors explain ~79% of day-to-day variation in rentals). Coefficients below are the model's estimated effect of each factor *holding the others constant* — this is what lets me answer "how much of the 2012 growth is real growth vs. warmer weather."

---

## 1. How much do weather and season drive demand?

A lot — but not as much as the underlying business growth. Season and weather condition together shift daily rentals by thousands of riders:

- **Season:** Spring/summer/fall average 4,700–5,650 rentals/day; winter averages only 2,604/day — a **~2,150/day (45%) gap** between winter and summer, the single biggest lever in the data.
- **Weather condition:** Clear days average 4,877 rentals/day, mist/cloudy days average 4,036 (**−841, −17%**), and light snow/rain days average just 1,803 (**−1,901 net of everything else in the model, −60% raw**). We had zero days of the worst category (heavy rain/ice/storm) in two years, so we can't quantify that tail from this data — treat any extreme-weather-day forecast as guesswork until we have observations.
- **Temperature, holding season/weather/trend constant:** each **+10°C is worth about +1,270 rentals/day** (coefficient 127/°C, p<0.001). This isn't linear forever — see the "surprising" section below.
- **Humidity and wind also matter independently:** +10 points of humidity costs ~174 rentals/day; +10 km/h of wind costs ~425 rentals/day. Windy days are a bigger drag than you'd guess from casual observation.

**Chart 1 — `02_weather_effect.png`:** average daily rentals by weather condition, with sample sizes labeled (rain days are rare — only 21 of 731 — so plan around the mist/cloudy category as the routine "bad weather" case, not full rain).

**Chart 2 — `04_temp_vs_demand_by_season.png`:** scatter of daily rentals vs. temperature, colored by season, showing the relationship is real but season still separates the clusters (e.g., a 15°C day in spring behaves differently from a 15°C day in fall).

**Bottom line for the board:** a single rainy day costs the system roughly 1,900 rides (~40% of a typical day's volume), and the winter-to-summer swing is worth over 2,000 rides/day. Rebalancing/maintenance staffing and marketing spend should flex with both.

---

## 2. Underlying growth trend, and what to plan for 2013

Raw average daily rentals went from **3,406/day in 2011 to 5,600/day in 2012 — a 64% jump.** But 2012 wasn't uniformly warmer or luckier with weather than 2011 (e.g., average rentals on clear days alone rose from 3,695 to 6,004, and on mist/cloudy days from 3,088 to 4,991 — the growth shows up inside every weather bucket, not just because 2012 happened to have nicer weather).

The regression's trend term — which holds season, weather, temperature, humidity, wind, and calendar effects constant — estimates underlying growth at **+4.93 rentals/day, per day**, which compounds to **≈+1,800 rentals/day per year net of weather**. That's very close to the raw year-over-year gain, telling us the 64% jump is mostly *real* organic/systemic growth (new stations, membership growth, awareness), not a weather artifact.

**Planning implication for 2013:** if the linear trend continues, expect average daily volume to climb from ~5,600/day (2012 average) toward roughly **7,000–7,400/day** on average across 2013, with summer/fall peak days pushing well past the 2012 peak of 8,714/day (2012-09-15) — plausibly into the 9,500–10,500/day range on the best days. Treat this as a planning band, not a forecast guarantee: a 2-year linear trend is a thin base for extrapolation, and growth this fast (64% YoY) rarely stays linear — watch for saturation as the system matures. Recommend: (a) budget capacity expansion (docks, bikes, rebalancing trucks) for at least +25–30% peak-day throughput over 2012's peak, and (b) revisit this trend line at the Q1 2013 board update once fresh data can confirm whether growth is decelerating.

**Chart 3 — `01_monthly_trend_by_year.png`:** monthly average rentals for 2011 vs. 2012, same seasonal shape both years but the 2012 line sits well above 2011 in every single month — visual proof the growth isn't seasonal timing.

---

## 3. Capacity risk: which days, and casual vs. registered differences

**Highest-risk days for running out of bikes** are clustered in a very specific profile: **clear, warm (mid-20s °C), working days in late summer/early fall.** Looking at the top decile of demand (≥7,290 rentals/day, 74 days):
- 74% fall in summer/fall (33 summer + 22 fall of 74)
- 81% are clear weather
- 72% are working days (53 of 74)
- Average temperature on these days is 25.3°C vs. 20.3°C system-wide

The single highest-demand day in the dataset was **2012-09-15 at 8,714 rentals** (clear, summer Saturday) — and 12 of the top 15 demand days are all in September–October 2012, suggesting early fall (post-summer-heat, still warm, back-to-work commuting resumes) is your true peak stress window, not mid-summer.

**Casual vs. registered riders behave very differently — this matters for rebalancing strategy:**

| | Weekend/Holiday | Working day | Ratio |
|---|---|---|---|
| Registered (members) | 2,959/day | 3,978/day | 0.74x on weekends |
| Casual (non-members) | 1,371/day | 607/day | **2.26x on weekends** |

Registered riders are steady, commute-driven demand — predictable, peaks Tue–Thu (~3,950–4,080/day), dips on weekends. Casual riders are leisure-driven — they **more than double on weekends** and are far more sensitive to weather and season (casual share of total rentals is 21% in spring/summer vs. only 12% in winter). This means:
- **Weekday risk** is a registered-rider/commuter problem — concentrated morning/evening, predictable station-level shortages near transit hubs and offices.
- **Weekend risk** is a casual-rider/leisure problem — concentrated at recreational/tourist stations on clear warm days, and much harder to forecast because it's weather-contingent.

**Chart 4 — `03_casual_vs_registered.png`:** stacked bar of average casual vs. registered rentals by day type, showing both the volume split and the 2.3x weekend swing in casual ridership.

**Recommendation:** run two separate rebalancing playbooks — a steady weekday commuter pattern, and a weather-triggered weekend surge protocol (e.g., pre-position extra bikes at leisure stations whenever the forecast calls for clear skies + temp >20°C on a weekend).

---

## 4. Surprising patterns worth flagging to the board

1. **Hurricane Sandy is visible in the data as a single-day collapse.** October 29, 2012 recorded only **22 total rentals** — the lowest day in the entire two-year dataset by a wide margin (next-lowest is 431). This is a real external shock (Superstorm Sandy hit the U.S. East Coast that day), not a data error, and it's a useful illustration for the board of how exposed daily revenue is to acute weather events — one storm day erased essentially 100% of expected volume.
2. **Demand doesn't just rise with temperature — it plateaus and dips past ~30°C.** Chart 4 shows the cloud of points bending over above roughly 30°C: extreme heat suppresses ridership almost like cold does. If summers trend hotter, don't assume more heat = more riders indefinitely.
3. **Holidays are a net negative for total volume, but a boost for casual riders.** Average rentals on holidays (3,735/day) are notably *lower* than non-holidays (4,527/day) — driven by registered/commuter riders staying home — even though casual ridership is actually higher on holidays (1,065 vs. 842/day). Net effect in the regression: holidays cost about **686 rentals/day** even after controlling for weather and season. This means holiday staffing should lean toward leisure-station rebalancing, not commuter routes.
4. **Working-day effect is weak and not statistically significant once weather/season are controlled for** (coefficient +125/day, p=0.09) — the strong weekday/weekend differences you see in raw casual/registered splits are really driven by the *composition* of riders (commuters vs. leisure), not an independent "working day" effect on total volume. Total volume is fairly stable across the week; who's riding changes a lot.
5. **No heavy-rain/storm days occurred in two years of data (weathersit=4, n=0).** Every rain-related statistic above (the ~1,900/day rain penalty) is based on "light snow/light rain" only. Genuine severe-weather demand impact is unmeasured — the Sandy day is the only real evidence of a severe-weather scenario, and it's a single data point.

---

## Files delivered
- `figures/01_monthly_trend_by_year.png` — monthly demand, 2011 vs 2012
- `figures/02_weather_effect.png` — average rentals by weather condition
- `figures/03_casual_vs_registered.png` — casual vs. registered by day type
- `figures/04_temp_vs_demand_by_season.png` — temperature/season/demand scatter

**Assumptions made:** normalized temp/humidity/windspeed columns were rescaled to their natural units (°C, %, km/h) per the vendor's stated divisors for readability. The regression uses a simple linear time trend for the growth estimate — good enough for a directional board number, but I'd recommend a proper time-series model (e.g., with autocorrelation correction — the current model's Durbin-Watson of 0.91 indicates residual autocorrelation) before using this for a formal 2013 revenue forecast.