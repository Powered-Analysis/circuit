export interface ExampleFigure {
  filename: string
  url: string
}

export interface ExampleAnalysis {
  id: string
  dataset: string
  description: string
  model: string
  textUrl: string
  figures: ExampleFigure[]
}

/**
 * Curated picks from `samples/analyses/` (issue #280) so first-time users can see
 * Circuit critique a real report instead of bringing their own. Each `analysis.md`
 * is copied verbatim; figures are the exact subset attached in the staging smoke
 * test (`samples/cases.json`), not every chart the model produced.
 */
export const EXAMPLE_ANALYSES: ExampleAnalysis[] = [
  {
    id: 'bike_sharing',
    dataset: 'Bike sharing',
    description: 'Two years of rental demand, weather effects, and growth trend.',
    model: 'GPT-5.6 Terra',
    textUrl: '/example-analyses/bike_sharing/analysis.md',
    figures: [
      {
        filename: '01_daily_demand_weather.png',
        url: '/example-analyses/bike_sharing/figures/01_daily_demand_weather.png',
      },
      {
        filename: '02_adjusted_weather_temperature.png',
        url: '/example-analyses/bike_sharing/figures/02_adjusted_weather_temperature.png',
      },
      {
        filename: '03_peak_risk_rider_mix.png',
        url: '/example-analyses/bike_sharing/figures/03_peak_risk_rider_mix.png',
      },
      {
        filename: '04_growth_forecast.png',
        url: '/example-analyses/bike_sharing/figures/04_growth_forecast.png',
      },
    ],
  },
  {
    id: 'bank_marketing',
    dataset: 'Bank marketing',
    description: 'Telemarketing call outcomes and what predicts a term-deposit signup.',
    model: 'Claude Haiku 4.5',
    textUrl: '/example-analyses/bank_marketing/analysis.md',
    figures: [
      {
        filename: '01_duration_impact.png',
        url: '/example-analyses/bank_marketing/figures/01_duration_impact.png',
      },
      {
        filename: '02_key_factors.png',
        url: '/example-analyses/bank_marketing/figures/02_key_factors.png',
      },
    ],
  },
  {
    id: 'online_retail',
    dataset: 'Online retail',
    description: 'Revenue concentration, cancellations, and customer growth for a retailer.',
    model: 'Gemini 3.8 Flash',
    textUrl: '/example-analyses/online_retail/analysis.md',
    figures: [
      {
        filename: 'chart1_revenue_concentration.png',
        url: '/example-analyses/online_retail/figures/chart1_revenue_concentration.png',
      },
      {
        filename: 'chart2_cancellations_returns.png',
        url: '/example-analyses/online_retail/figures/chart2_cancellations_returns.png',
      },
      {
        filename: 'chart3_customer_dynamics.png',
        url: '/example-analyses/online_retail/figures/chart3_customer_dynamics.png',
      },
    ],
  },
]
