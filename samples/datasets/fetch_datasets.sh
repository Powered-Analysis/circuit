#!/usr/bin/env bash
# Re-download the three UCI datasets used for the Circuit sample set and rebuild
# datasets/prepared/. All three are licensed CC BY 4.0 (see datasets/README.md).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p raw prepared
cd raw
curl -sSL -o bank_marketing.zip      "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"
curl -sSL -o bike_sharing_dataset.zip "https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip"
curl -sSL -o online_retail_ii.zip    "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
shasum -a 256 -c ../SHA256SUMS
for z in *.zip; do d="${z%.zip}"; mkdir -p "$d"; unzip -o -q "$z" -d "$d"; done
# bank_marketing.zip nests two further zips
( cd bank_marketing && for z in *.zip; do d="${z%.zip}"; mkdir -p "$d"; unzip -o -q "$z" -d "$d"; done )
cd ..
cp raw/bank_marketing/bank-additional/bank-additional/bank-additional-full.csv  prepared/bank_marketing.csv
cp raw/bank_marketing/bank-additional/bank-additional/bank-additional-names.txt prepared/bank_marketing_names.txt
cp raw/bike_sharing_dataset/day.csv    prepared/bike_sharing_day.csv
cp raw/bike_sharing_dataset/Readme.txt prepared/bike_sharing_readme.txt
# Online Retail II ships as a two-sheet xlsx; concatenate both sheets to one CSV
# (column names unchanged, row order = sheet order) so the models don't spend
# minutes in openpyxl.
../.venv/bin/python - <<'EOF'
import pandas as pd
x = pd.read_excel("raw/online_retail_ii/online_retail_II.xlsx", sheet_name=None)
pd.concat(x.values(), ignore_index=True).to_csv("prepared/online_retail_II.csv", index=False)
EOF
ls -la prepared
