# Sample datasets

Three public datasets from the UCI Machine Learning Repository, chosen because a
business stakeholder would plausibly hand each one to an AI tool with a question,
and because each carries analytical traps that a mid-tier model tends to walk into.
All three are licensed **CC BY 4.0** (stated on each UCI dataset page), which
permits this use with attribution.

| Key | Source | License | Rows x cols | Stakeholder framing | Built-in traps |
|---|---|---|---|---|---|
| `bank_marketing` | [UCI 222 - Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing) (Moro, Rita & Cortez, 2014). File used: `bank-additional-full.csv` | CC BY 4.0 | 41,188 x 21 | Bank marketing director: what drives term-deposit subscriptions, whom to call next quarter | `duration` is only known after the call ends (target leakage); `pdays = 999` sentinel; `unknown` categories; 11% positive rate; macro indicators track calendar time (2008 crisis) |
| `bike_sharing` | [UCI 275 - Bike Sharing](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset) (Fanaee-T & Gama, 2013). File used: `day.csv` | CC BY 4.0 | 731 x 16 | Bike-share operations lead: weather/season effects, growth trend, stock-out risk, charts for a board deck | `temp`/`atemp`/`hum`/`windspeed` are normalized (a "10-degree warmer day" needs unit conversion); year-over-year growth confounds weather effects; `weathersit = 4` has 3 days; strong autocorrelation |
| `online_retail` | [UCI 502 - Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) (Chen, 2019) | CC BY 4.0 | 1,067,371 x 8 | Head of e-commerce: revenue concentration, cancellations/returns, customer value, growth levers | 23% of rows have no `Customer ID`; cancellations are `C`-prefixed invoices with negative quantities; non-product stock codes (POST, M, D, bad-debt adjustments) and extreme bulk orders; first and last months are partial |

## Reproducing `prepared/`

```bash
# from samples/ (needs the harness venv, see samples/README.md)
./datasets/fetch_datasets.sh
```

`fetch_datasets.sh` downloads the three zips from UCI, verifies them against
`SHA256SUMS`, unzips (the bank archive nests two further zips), and copies the
files the models see into `prepared/`:

- `bank_marketing.csv` - `bank-additional-full.csv` as shipped (semicolon-separated, quoted strings). `bank_marketing_names.txt` is UCI's column description.
- `bike_sharing_day.csv` - `day.csv` as shipped. `bike_sharing_readme.txt` is UCI's readme.
- `online_retail_II.csv` - the two sheets of `online_retail_II.xlsx` (2009-2010, 2010-2011) concatenated with pandas, columns unchanged. This is the one transformation applied; it exists so the models spend their tool budget analysing rather than waiting on openpyxl. It is gitignored (95 MB) and rebuilt by the script.

`raw/` is gitignored; the zip checksums in `SHA256SUMS` pin what was downloaded on 2026-09-14.
