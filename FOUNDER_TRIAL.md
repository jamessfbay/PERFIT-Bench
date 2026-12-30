# Should a founder expand a paid pilot?

Use one completed observation window, count distinct paying customers and
non-refunded repeat buyers, and subtract refunds and variable delivery and
acquisition costs from receipts. The BI calculator and NOX offline gate use
the same illustrative decision policy. They cannot approve spending.

| Evidence | Suggested next step |
| --- | --- |
| No paying cohort, missing refunds or missing costs | Hold for records |
| Contribution is zero or negative | Rework delivery costs or pricing |
| Positive contribution, upper repeat bound below 25% | Revisit the offer |
| Positive contribution, interval crosses the threshold | Collect another cohort |
| Positive contribution, lower repeat bound at least 25% | Request human review |

These are two-sided 95% Wilson bounds with z=1.96. The 25% hurdle is an
example, not a market benchmark. Choose a target and window before a pilot,
not after inspecting results. Even positive contribution excludes fixed costs
and does not establish profitability. Example only: 10 repeat buyers among 30,
$3,000 collected, $200 refunded and $1,800 in variable costs leaves $1,000.
The interval is 19.2% to 51.2%, so wait.

## Historical check of the repeat signal only

Source: Daqing Chen, [Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail),
UCI, CC BY 4.0. This is one retailer's historical proxy, not a dataset of
startups. Use the first observed positive invoice day per known customer,
excluding cancellations, nonpositive price or quantity, collapsing duplicate
lines and same-day activity. A repeat is a positive purchase on days 1 to 30.
A later return does not reverse that label. The file cannot establish a paid
renewal, full variable costs or the effect of expansion.

35 weekly entry cohorts from March 7 through November 6, 2011 cover 2,276
customers and 364 repeats. At a six-week lag, every previous cohort has
finished its window before the comparison cohort starts. Of 29 comparisons,
two later cohorts reached 25%. No missing cohorts were skipped.

| Earlier signal | Flags | Correct flags | False flags | Missed later positives |
| --- | ---: | ---: | ---: | ---: |
| Observed rate at least 25% | 1 | 0 | 1 | 2 |
| Lower Wilson bound at least 25% | 0 | 0 | 0 | 2 |

The stricter rule never flagged a cohort. It is not a demonstrated forecasting
improvement. A within-cohort interval is not a prediction interval for the
next cohort. Weeks recur in different pairs. Do not infer independent startup
outcomes or optimize this hurdle on the same history.

## Reproduction

With the matching sibling NOX and BI revisions, Node and python-calamine:

```sh
mkdir -p data
curl -q -fsSL https://archive.ics.uci.edu/static/public/352/online+retail.zip -o data/retail.zip
.venv/bin/python -B founder_trial.py --nox ../NOX
NOX_DIR=../NOX BI_DIR=../BI .venv/bin/python -B -m unittest test_founder_data test_founder_trial
```

The trial checks the archive digest and emits only weekly aggregates and
module hashes under ignored results/founder. The cross-language test checks
1,941 input combinations. No customer data is sent to the website.
