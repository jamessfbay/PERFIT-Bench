# Offline business triage

Which historical positives would a team find if it could only review the
top 10% of cases? This is a ranking study. It does not estimate incremental
sales, prevented cancellations, contact costs or causal intervention effects.

## Sources and reproduction

Both archives are from UCI, CC BY 4.0. No raw rows are committed. The
projection removes columns and converts categories into binary indicators.
File digests and schema checks live in operations_data.py.

- S. Moro, P. Rita and P. Cortez (2014), [Bank Marketing](https://doi.org/10.24432/C5K306).
  Only bank-additional-full.csv: 41,188 ordered records, 4,640 subscriptions.
  Use previous campaign outcomes, number of prior contacts and days since
  prior contact. No call duration, current campaign count or demographics.
- [Iranian Churn](https://doi.org/10.24432/C5JW3Z) (2020), 3,150 customers,
  495 churn events. First nine months of service features versus month 12
  outcomes. Use complaints, call failures, tenure, usage, calls, SMS and
  distinct numbers. Exclude status, calculated customer value and age.

From PERFIT-Bench with the sibling BI/services/api/app/operations_rank.py:

```sh
mkdir -p data
curl -q -fsSL https://archive.ics.uci.edu/static/public/222/bank+marketing.zip -o data/uci-bank.zip
curl -q -fsSL https://archive.ics.uci.edu/static/public/563/iranian+churn+dataset.zip -o data/uci-churn.zip
python3 -B -m unittest discover -p 'test_operations*.py'
python3 -B operations_trial.py
```

Use `python3 -B operations_trial.py --register` with the sibling
LLM-KEE/target/debug/kee-heuristics binary for local proposal and evaluation
records only. No customer information is sent to KEE. The output under
results/operations/ binds the datasets, evaluated code and aggregate metrics.
Production is never authorized. Repeated runs of the same version reuse the
same registration and report.

## Frozen evaluation protocol

Split bank records chronologically 24,712 / 8,238 / 8,238. There is no
customer-level key for checking repeated customers or a precise settlement
date, so this is not a live time-series simulation. For telecom, group
identical projected feature vectors by a deterministic hash, producing
1,905 / 615 / 630. This is a grouped holdout, not another time period.

Compare a prior-success flag or a complaints flag against four hierarchical
rate tables trained only on training labels. Bucket counts by bit length;
shrink each prefix estimate toward its parent. Select field order and
smoothing (5 or 50) on validation; ties with the incumbent keep it. Do not
refit on validation. Each arm gets floor(N/10) slots. At the cutoff take
the expected positives under uniform random tie-breaking. Fractional hits
are expectations, not fractional customers.

| Holdout | Slots | Random hits | Simple rule | Learned | Precision change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bank | 823 | 253.75 | 567.56 | 567.72 | +0.019 pp |
| Telecom | 63 | 9.70 | 44.30 | 46.00 | +2.70 pp |

Post-hoc sensitivity check: remove one of ten consecutive bank blocks or
hashed telecom groups at a time, without reselection. Precision gains
remained positive 4/10 times for bank and 10/10 for telecom. These overlapping
subsamples are not independent trials or confidence bounds. Hold the bank
candidate. Replicate the telecom ranking on a new cohort before testing any
retention intervention. Contact effects require a separate controlled trial.
