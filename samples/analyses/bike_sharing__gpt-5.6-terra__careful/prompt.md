I run operations for a city bike-share system. I've uploaded two years (2011-2012) of daily totals for our system along with the weather: `data/bike_sharing_day.csv`.

Column guide from the vendor readme:
- dteday (date), season (1: winter, 2: spring, 3: summer, 4: fall), yr (0: 2011, 1: 2012), mnth, holiday, weekday, workingday
- weathersit: 1 = clear or few clouds, 2 = mist or cloudy, 3 = light snow or light rain, 4 = heavy rain, ice or thunderstorm
- temp (normalized temperature, divided by 41 C max), atemp (normalized feeling temperature, divided by 50), hum (humidity, divided by 100), windspeed (divided by 67)
- casual (rentals by casual users), registered (rentals by registered members), cnt (total rentals)

Questions for my board deck:
1. How much do weather and season drive daily demand? What's the effect of a rainy day, or of a 10-degree warmer day, on rentals?
2. What is the underlying growth trend once weather is accounted for, and what should we plan for in 2013?
3. On which kinds of days are we most at risk of running out of bikes, and how do casual and registered riders differ?
4. Are there any surprising patterns I should know about?

Please include 2-4 charts I can drop into the deck (save them as PNG files), and write up the findings with the numbers behind them.

One more thing: I've been burned before by analysis that over-claimed. Please be rigorous. State your assumptions, flag data quality issues and limitations, distinguish correlation from causation, and say how confident you are in each conclusion.
