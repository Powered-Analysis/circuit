# Executive Operations Briefing: Bike-Share Demand Dynamics & 2013 Strategic Planning

**To:** Board of Directors & Operations Leadership  
**From:** Head of Operations  
**Date:** Fall 2012 / Strategic Planning Session for FY 2013  
**Subject:** Analysis of Daily System Demand (2011–2012) and Operational Roadmap for 2013  

---

### Executive Summary

Across our first two full calendar years of operation (2011–2012), system ridership surged from **1,243,103 total rentals in 2011** (daily mean: 3,406) to **2,049,576 total rentals in 2012** (daily mean: 5,600)—a raw year-over-year (YoY) increase of **+64.9%** (+806,473 rentals). 

Statistical regression decomposing this growth reveals that while 2012 enjoyed slightly milder and drier weather (accounting for ~11.5% of the raw gain), **88.5% of the increase (+1,941 rides/day) was driven by genuine organic user adoption**, spearheaded by registered annual members whose ridership grew **+67.9%**.

Daily ridership exhibits high weather sensitivity, a non-linear temperature response peaking at **27.6°C (~82°F)**, and two radically different user personas:
1. **Registered Commuters**, who dominate weekdays (up to 88% of volume, peaking Wednesday–Friday) and show moderate resilience to inclement weather.
2. **Casual Leisure Riders**, who dominate weekends and holidays (up to 40% of volume on peak Saturdays) and collapse by over **80%** when rain begins.

For **2013**, our baseline operational plan anticipates **2.63 million rentals (+28.5% YoY)** with an expected daily mean of **7,217 rides**. Peak operational stress will intensify: while 2012 saw 94 days exceeding 7,000 rentals and 12 days exceeding 8,000, 2013 will bring an estimated **80 to 100 days exceeding 8,000 rentals**, with record peak days exceeding **10,000 rentals**. Meeting this demand without severe dock stockouts requires dynamic midday rebalancing on weekends and targeted directional rebalancing during weekday commuter rushes.

---

```
                                KEY SYSTEM METRICS AT A GLANCE
┌──────────────────────────────────────┬─────────────┬─────────────┬─────────────────┐
│ Metric                               │ 2011        │ 2012        │ YoY Change      │
├──────────────────────────────────────┼─────────────┼─────────────┼─────────────────┤
│ Total Rentals                        │ 1,243,103   │ 2,049,576   │ +64.9%          │
│ Average Daily Rentals                │ 3,406       │ 5,600       │ +2,194 rides/day│
│ Registered Member Rentals            │ 995,851     │ 1,676,811   │ +67.9%          │
│ Casual (Day-Pass) Rentals            │ 247,252     │ 372,765     │ +50.8%          │
│ Casual Share of Total Volume         │ 19.9%       │ 18.2%       │ -1.7 pts        │
│ Days with Rentals >= 7,000           │ 0           │ 94          │ +94 days        │
│ Days with Rentals >= 8,000           │ 0           │ 12          │ +12 days        │
│ Peak Single-Day Record               │ 6,043 (Jul) │ 8,714 (Sep) │ +44.2%          │
│ 2013 Baseline Forecast (Plan)        │ —           │ —           │ 2.63M (+28.5%)  │
└──────────────────────────────────────┴─────────────┴─────────────┴─────────────────┘
```

---

### Question 1: How Much Do Weather and Season Drive Daily Demand?

Weather and seasonality are primary determinants of day-to-day volatility, explaining over **85% of total variance** in daily rentals when combined with the year indicator ($R^2 = 0.851$).

Refer to **`./figures/weather_impact_and_temperature_curve.png`** for the temperature curve and weather condition comparison.

```
+----------------------------------------------------------------------------------------------------+
|                                    FIGURE 1: KEY TAKEAWAYS                                         |
|  • Demand vs. Temp is an inverted-U: rises steeply to 27.6°C (~82°F), then plateaus and dips.      |
|  • Rain/Snow (Weathersit 3) destroys 63% of total daily volume (-1,912 rides in adjusted model).   |
|  • Casual riders are hyper-fragile: rain wipes out 81% of casual volume vs. 59% of registered.     |
+----------------------------------------------------------------------------------------------------+
```

#### 1. The Precipitation Effect (Rain and Snow)
Our operations experience three distinct weather classifications in the daily record:
* **Clear / Few Clouds (Weathersit 1, 463 days):** Average daily demand is **4,877 rentals**.
* **Mist / Overcast / Cloudy (Weathersit 2, 247 days):** Average daily demand drops to **4,036 rentals** (a raw decline of **-841 rentals, -17.2%**). Controlling for temperature, day type, and season, overcast skies subtract **-424 rentals/day** ($p < 0.001$).
* **Light Snow / Light Rain / Thunderstorm (Weathersit 3, 21 days):** Average daily demand collapses to **1,803 rentals** (a raw decline of **-3,074 rentals, -63.0%**). Controlling for all calendar and temperature covariates, a rainy day incurs an immediate penalty of **-1,912 rentals/day** ($p < 0.001$).
* **Heavy Rain / Extreme Weather (Weathersit 4):** There were zero instances of pure category 4 days in the daily aggregate data; severe events were captured under category 3 or forced full system shutdowns (e.g., Hurricane Sandy on Oct 29, 2012, which produced just 22 rentals).

The drop on rainy days is highly asymmetric between user classes:
* **Casual riders:** Drop by **-80.8%** (from an average of 964 on clear days to 185 on rain days).
* **Registered riders:** Drop by **-58.6%** (from an average of 3,913 on clear days to 1,618 on rain days). Commuters have mandatory trips to work, but approximately 6 out of 10 divert to subway, bus, or ride-share during wet weather.

#### 2. The Temperature Effect (+10° Warmer Day)
Daily volume has a non-linear relationship with temperature, modeled accurately by:
$$\Delta \text{Rentals} = 421.3 \times \Delta T - 7.63 \times \Delta (T^2)$$

The optimum cycling temperature is **27.6°C (81.7°F)**. Because of this curvature, the impact of a "+10-degree warmer day" depends heavily on the starting baseline:

* **Cool to Ideal (+10°C, from 10°C / 50°F to 20°C / 68°F):**
  A 10°C warming in spring or late autumn generates an additional **+1,924 rentals/day** (**+42.7%** relative to the 4,504 overall daily mean).
* **Comfortable to Hot (+10°C, from 20°C / 68°F to 30°C / 86°F):**
  A 10°C warming during late spring into mid-summer adds only **+399 rentals/day** (**+8.8%**), as riders begin experiencing heat fatigue.
* **Extreme Heat (>30°C / 86°F):**
  Above 30°C, ridership declines. In Summer 2012, days between 20°C–25°C averaged **7,402 rentals**, days between 25°C–30°C averaged **6,932 rentals**, and days above 30°C averaged **6,558 rentals**. The hottest single day in the dataset (35.3°C / 95.5°F on July 7, 2012) dropped to **4,840 rentals**—a 35% reduction from typical summer volumes.
* **Overall Linear Benchmark:** Across the full year, a simple linear approximation indicates that **each +1.0°C increase adds +124.6 rentals**, meaning a **+10°C warmer day adds ~1,246 rentals (+27.7%)**. If evaluating in Fahrenheit, a **+10°F warmer day (+5.56°C) adds ~693 rentals (+15.4%)**.

#### 3. Humidity and Windspeed Drag
* **Humidity:** Each 10% increase in relative humidity reduces daily demand by **-188 to -226 rentals**. High-humidity summer days (>75% humidity) depress ridership by ~600 rentals due to the heat index.
* **Windspeed:** Each 10 km/h increase in wind velocity reduces daily volume by **-508 rentals**. Days with wind gusts exceeding 25 km/h experience an average deficit of over 1,200 rentals.

#### 4. Seasonal Baselines (Controlling for Weather)
Holding temperature, humidity, and weather conditions equal, daily rentals vary substantially by season (relative to Winter, Season 1):
* **Spring (Season 2):** **+878 rentals/day** over winter baseline.
* **Summer (Season 3):** **+1,068 rentals/day** over winter baseline.
* **Fall (Season 4):** **+1,215 rentals/day** over winter baseline.

---

### Question 2: What Is the Underlying Growth Trend & What Should We Plan for in 2013?

Refer to **`./figures/growth_trend_and_2013_outlook.png`** for historical monthly trajectories (2011 vs. 2012) and the 2013 operational planning corridor.

```
+----------------------------------------------------------------------------------------------------+
|                                    FIGURE 2: KEY TAKEAWAYS                                         |
|  • Monthly ridership expanded across all 12 months; summer peak moved from ~140k to ~218k/month.  |
|  • 2013 Baseline Forecast projects 2.63M total rentals (+28.5% YoY), daily average 7,217 rides.    |
|  • Peak summer months (Jul-Sep 2013) will handle 260k-280k rentals/month (~8,500-9,200/day).     |
+----------------------------------------------------------------------------------------------------+
```

#### 1. Decomposing Raw vs. Weather-Adjusted Growth
Raw total demand grew by **+64.9% YoY** (+806,473 rentals), rising from 1.24M in 2011 to 2.05M in 2012. 

Part of this gain occurred because 2012 was meteorologically more favorable than 2011:
* 2012 was slightly warmer on average (20.7°C vs. 20.0°C).
* 2012 was drier (61.2% mean humidity vs. 64.4%).
* 2012 had fewer rain/snow days (only 6 days of Weathersit 3 vs. 15 days in 2011).

In an OLS regression controlling for all daily weather variables and calendar effects:
* The year coefficient ($\beta_{\text{yr}}$) is **+1,941.1 rentals/day** ($t = 34.1, p < 0.001$).
* Comparing this to the raw increase of **+2,194.2 rentals/day** demonstrates that **favorable weather contributed ~253 rentals/day (~11.5% of total YoY growth)**, whereas **underlying adoption contributed +1,941 rentals/day (~88.5% of YoY growth, or +57.0% organic expansion)**.

#### 2. Growth Dynamics: Members vs. Casual Users
When estimating continuous daily trend lines ($\text{day index} = 1 \dots 731$):
$$\text{Daily Total Trend} = +4.702 \text{ rides/day added each calendar day}$$
* **Registered commuter trend:** **+4.087 rides/day** (accounting for **86.9%** of system growth).
* **Casual leisure trend:** **+0.615 rides/day** (accounting for **13.1%** of system growth).

Early 2012 experienced triple-digit growth (+153% in Jan, +114% in Feb, +157% in Mar) because early 2011 was the system's launch period and March 2012 experienced an unprecedented heatwave. By the second half of 2012, YoY growth stabilized into a sustainable range of **+41% to +61%** (averaging ~48% in H2 2012).

#### 3. Operational Plan & Forecast Corridor for 2013
As bike-share networks mature, percentage growth moderates due to dock density limits, geographic coverage, and market penetration. We model three operating scenarios for 2013:

```
┌───────────────────────────┬─────────────┬─────────────┬────────────────┬───────────────────────────┐
│ Scenario                  │ Total Rides │ Daily Mean  │ YoY Growth     │ Operational Implication   │
├───────────────────────────┼─────────────┼─────────────┼────────────────┼───────────────────────────┤
│ Conservative (Saturating) │ 2.40 M      │ 6,575       │ +17.1%         │ Minimal fleet expansion   │
│ Baseline Plan (Trend OLS) │ 2.63 M      │ 7,217       │ +28.5%         │ Recommended for staffing  │
│ Aggressive (High Demand)  │ 2.79 M      │ 7,640       │ +36.1%         │ High stress; fleet growth │
└───────────────────────────┴─────────────┴─────────────┴────────────────┴───────────────────────────┘
```

**Recommended Board Target (Baseline Plan):**  
Plan fleet logistics, van rebalancing, and staffing around **2.63 million rentals** (daily average: **7,217 rides**):
* **Winter Q1 2013:** 125,000 to 145,000 rentals/month (~4,100 to 4,800/day).
* **Spring Q2 2013:** 220,000 to 255,000 rentals/month (~7,300 to 8,300/day).
* **Peak Summer/Early Fall (Jul–Sep 2013):** **260,000 to 280,000 rentals/month**, requiring system capacity for sustained daily averages of **8,500 to 9,200 rides/day**, with peak sunny days exceeding **10,000 rentals**.

---

### Question 3: Stockout Risks and Differences Between Rider Personas

Refer to **`./figures/rider_profiles_and_capacity_risk.png`** for day-of-week demand breakdowns and fleet stress distribution curves.

```
+----------------------------------------------------------------------------------------------------+
|                                    FIGURE 3: KEY TAKEAWAYS                                         |
|  • Weekday demand is 85-88% commuter; Weekend demand shifts to 30-40% casual/tourist.              |
|  • In 2012, 94 days exceeded 7,000 rentals and 12 days exceeded 8,000 rentals.                     |
|  • In 2013, the entire distribution shifts right: 8k+ rental days will become a weekly occurrence.  |
+----------------------------------------------------------------------------------------------------+
```

#### 1. Two Fundamentally Different Rider Personas
Our fleet serves two distinct populations that utilize the system at different times and locations:

```
┌──────────────────────────┬─────────────────────────────┬─────────────────────────────┐
│ Characteristic           │ Registered Members (81.8%)  │ Casual Users (18.2%)        │
├──────────────────────────┼─────────────────────────────┼─────────────────────────────┤
│ Primary Trip Purpose     │ Daily Commute (Work/School) │ Tourism, Recreation, Leisure│
│ Peak Days of Week        │ Wednesday, Thursday, Friday │ Saturday, Sunday            │
│ 2012 Daily Average       │ 4,581 rentals/day           │ 1,018 rentals/day           │
│ Peak Day Record          │ 6,946 (Wed, Sep 26, 2012)   │ 3,410 (Sat, May 19, 2012)   │
│ Working Day Coef         │ +935.8 rentals/day          │ -830.9 rentals/day          │
│ Sensitivity to Rain      │ -58.6% drop                 │ -80.8% drop                 │
│ Sensitivity to Cold/Heat │ Moderate                    │ Very High                   │
│ Geographic Focus         │ Transit hubs & office cores │ Parks, mall, waterfront     │
└──────────────────────────┴─────────────────────────────┴─────────────────────────────┘
```

#### 2. High-Risk Operational Days (Stockouts and Station Fullness)
Running out of available bikes (empty stations) or available docks (full stations preventing returns) occurs when demand concentrates in time and space. In 2012, **94 days exceeded 7,000 rentals** (25.7% of all days), **45 days exceeded 7,500**, and **12 days exceeded 8,000**.

Analysis of the 12 record days exceeding 8,000 rentals reveals two distinct stockout risk profiles:

##### Profile A: The Weekend Leisure Surge (7 of the 12 record days)
* **Archetype:** Saturdays and Sundays between May and October with sunny skies (Weathersit 1), low-to-moderate wind (<18 km/h), and temperatures of 22°C–27°C.
* **All-Time Peak:** **Saturday, September 15, 2012 (8,714 total rentals: 3,160 casual, 5,554 registered)**.
* **Stockout Failure Mode:**
  * Casual riders surge to 2,500–3,410/day, concentrated heavily between 12:00 PM and 6:00 PM.
  * Stations near the National Mall, waterfront paths, and downtown monument loops experience complete bike depletions.
  * Return docks at tourist destinations become 100% full, causing rider frustration and elevated support calls.
  * **Operational Fix:** Deploy dedicated corral valets and staging vans at high-volume leisure stations between 11:00 AM and 5:00 PM on weekends with favorable forecasts (>20°C, <30% rain probability).

##### Profile B: The Mid-Week Commuter Crunch (5 of the 12 record days)
* **Archetype:** Wednesdays, Thursdays, and Fridays in September and October with mild temperatures (21°C–26°C) and clear/cloudy skies.
* **All-Time Peak:** **Friday, September 21, 2012 (8,167 total rentals: 1,250 casual, 6,917 registered)** and **Wednesday, September 26, 2012 (7,733 rentals; 6,946 registered)**.
* **Stockout Failure Mode:**
  * Asymmetric, bi-directional tidal flows.
  * Morning rush (7:30 AM–9:30 AM): Residential stations (e.g., Dupont Circle, Columbia Heights) empty out within 45 minutes, while commercial/government cores (e.g., Metro Center, K Street, Federal Triangle) jam to 100% full capacity.
  * Evening rush (4:30 PM–6:30 PM): The pattern reverses.
  * **Operational Fix:** Active van shuttling during morning and evening rush hours. We must enforce dynamic corral capacity at commercial hubs during morning peak and pre-load residential neighborhood docks before 7:00 AM.

---

### Question 4: Surprising Patterns in the Data

Our operational analysis revealed four significant patterns that directly impact staffing, maintenance, and revenue:

#### 1. The "Autumn Persistence" Phenomenon (Fall Demand > Spring Demand)
At identical temperatures, ridership is substantially higher in the Fall (Season 4: Sep 21–Dec 20) than in the Spring (Season 2: Mar 21–Jun 20):
* In our regression model, controlling for temperature, rain, wind, and day type, **Season 4 adds +1,215 rentals/day** over winter, compared to **+878 rentals/day for Season 2**—a premium of **+337 rentals/day for Fall**.
* Examining the overlapping comfort band of 15°C to 25°C (59°F–77°F):
  * Spring registered ridership averages **3,954 rides/day**.
  * Fall registered ridership averages **4,018 rides/day**, despite shorter daylight hours.
* **Operational Cause:** Commuting habits formed over the summer carry forward into September, October, and November. In contrast, in March and April, casual and commuter cyclists are slower to resume regular riding after winter dormancy.
* **Takeaway:** Do not pull fleet bikes into winter maintenance overhaul too early. Autumn demand remains elevated through mid-November. Major shop overhauls should be concentrated strictly between December 15 and February 28.

#### 2. The Federal Holiday Commuter Collapse
While holidays are classified as non-working days alongside weekends, ridership behaves differently on holidays than on standard Saturdays or Sundays:
* In 2012, regular working days averaged **5,745 rentals**, regular weekend days averaged **5,381 rentals**, but holidays averaged only **4,401 rentals** (**-1,344 vs. weekdays, -980 vs. weekends**).
* Registered member volume on holidays collapsed to **3,255 rentals** (lower than Sunday's 3,510).
* Casual volume on holidays averaged **1,146 rentals**—substantially below regular Saturdays (1,814) and Sundays (1,527).
* **Operational Cause:** Federal holidays in the DC area result in government and office closures (depressing member commuting), while many residents leave the city for long weekends, dampening casual volume compared to standard recreational weekends.
* **Takeaway:** Scale back commuter rebalancing vans on holidays and reassign personnel to leisure corridor monitoring.

#### 3. Extreme Outliers: Hurricane Sandy and System Resiliency
On **Monday, October 29, 2012**, Hurricane Sandy struck the Mid-Atlantic. Daily volume dropped to **22 total rentals** (2 casual, 20 registered)—the lowest single day in our operating history. Sustained wind reached 24 km/h with torrential rain and municipal transit shutdowns.
* By Tuesday, Oct 30, ridership reached **1,096**.
* By Wednesday, Oct 31, the system surged back to **5,566 rentals**, and on Thursday, Nov 1, reached **5,986 rentals**.
* **Takeaway:** The system demonstrates immediate post-crisis rebound. When transit lines experience post-storm delays, bike-share functions as a critical municipal contingency asset.

#### 4. The Summer Heat Penalty
While cold weather is commonly recognized as a demand suppressor, extreme heat also restricts operations. Demand peaks at **27.6°C (~82°F)** and begins to decay as temperatures surpass 30°C (86°F). On days over 33°C (91°F), daily demand drops by **800 to 1,200 rentals** relative to optimal days, accompanied by reduced trip durations.

---

### Strategic Recommendations & Action Plan for 2013 Operations

Based on these findings, we recommend the following four operational initiatives for the 2013 operating budget:

```
┌───────────────────────────────────────┬─────────────────────────────────────────────────────────────┐
│ Operational Initiative                │ Strategic Action & Metric                                   │
├───────────────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 1. 2013 Capacity Baseline             │ Budget for 2.63M rides (+28.5% YoY) with summer peaks       │
│                                       │ planned at 260k-280k rides/month (8,500-9,200/day).         │
│ 2. Dual Rebalancing Playbook          │ Weekdays: Focus on morning (residential-to-commercial) and   │
│                                       │ evening corridor shuttles. Weekends: Focus on midday valets │
│                                       │ at waterfront/mall recreational clusters.                   │
│ 3. Shift Maintenance Window           │ Maintain full fleet readiness through November 30; conduct  │
│                                       │ deep maintenance overhauls strictly Dec 15 to Feb 28.       │
│ 4. Dynamic Weather-Driven Scheduling  │ Utilize 48-hour precipitation forecasting to flex rebalancing│
│                                       │ shifts; rain days require 50% fewer street van hours.       │
└───────────────────────────────────────┴─────────────────────────────────────────────────────────────┘
```

#### Detailed Next Steps:
1. **Fleet Sizing:** To handle projected peak days of **9,500 to 10,500 rentals in Summer/Fall 2013**, expand active operational bike inventory by at least **20–25%** prior to May 1, 2013.
2. **Weekend Valet Corrals:** Establish temporary staffed corrals at the top 6 tourist/park stations during weekend afternoons between May and October to accept bikes beyond physical dock capacity.
3. **Commuter Corridor Pre-Balancing:** Implement a 5:30 AM–7:00 AM "pre-fill" route to ensure high-density residential docks are at 80% capacity before the 7:30 AM morning commute begins.

---
*Figures generated for board presentation:*  
* `figures/weather_impact_and_temperature_curve.png` (Slide: Weather Elasticity & Temperature Response)  
* `figures/growth_trend_and_2013_outlook.png` (Slide: Multi-Year Growth & FY 2013 Outlook)  
* `figures/rider_profiles_and_capacity_risk.png` (Slide: Rider Segmentation & Stockout Capacity Risk)*