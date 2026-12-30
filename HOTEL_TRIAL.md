# Does the frozen routing rule transfer to hotel cancellations?

**Keep the incumbent and collect another time window.** A replay of a new
industry, not a live pilot. Using the [unchanged rule](DECISION_ROUND.md)
on validation kept the original model. In a later quarter the challenger
actually found 6.67 more cancellations at the same capacity. The difference
was uncertain. The original four studies do not establish perfect selection.

| Booking cohort | Rows | Slots | Original precision | Challenger | Change [95% interval], pp |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oct-Dec 2016 validation | 6,792 | 679 | 57.98% | 46.33% | -11.65 [-26.71, +1.99] |
| Apr-Jun 2017 test | 5,531 | 553 | 34.76% | 35.96% | +1.21 [-4.93, +6.79] |

NOX held replication because the test lower bound was not positive. KEE
flagged a sign reversal and an uncertain gain. No contact, spending or
deployment was authorized. This does not measure prevented cancellations.

## Where the difference came from

Post-hoc diagnostics retain the original top 10% across the whole period.
No group gets a new cutoff. Expected counts split ties uniformly.

| Test segment | Original slots | Challenger slots | Original hits | Challenger hits |
| --- | ---: | ---: | ---: | ---: |
| City hotel | 499 | 398 | 166.20 | 132.87 |
| Resort hotel | 54 | 155 | 26.00 | 66.00 |

The global gain hides a loss at the city hotel. The challenger also lost
11.13 hits in April, gained 16.40 in May and 1.40 in June. These are
allocation differences, not causal effects or a basis for tuning on this
test. For a new trial, define minimum coverage per property in advance and
test it on new observations.

## Method

[TidyTuesday data and dictionary](https://github.com/rfordatascience/tidytuesday/tree/main/data/2020/2020-02-11),
adapted from Antonio, de Almeida and Nunes, [Hotel booking demand datasets](https://doi.org/10.1016/j.dib.2018.11.126).
Infer booking date from arrival minus lead time. Keep leads 0-60 days and
positive stays. Exclude status dates preceding booking, and require outcomes
before the next evaluation window for training and validation. Train once on
25,392 bookings from July 2015 through June 2016. Use the same training
rows for both periods. Status dates filter maturity only, never score rows.

The hierarchical baseline uses hotel, lead band, stay band, arrival weekday
and month in that order with smoothing 50. Categories use distinct bit lengths.
The fixed BI ensemble uses the same fields one-hot encoded. Vocabularies are
training-only. No claim is made that the extract preserves original booking
snapshots after amendments. Scoring is retrospective batch allocation, not
a daily queue. Intervals use 2,000 paired bootstrap samples by booking day,
conditional on fitted models. Group bookings and seasonal shifts can affect
uncertainty. Source data are not distributed here.

## Reproduce

Follow [setup](ACCURACY_TRIAL.md) with sibling BI, NOX, CTOLoopRust,
PERFITRSI, LLM-KEE, LLM-KG, LLM-MemShare, LLM-CLAW and LLM-Runner checkouts.
Use --bi, --nox and --cto to select alternate worktrees.

```sh
mkdir -p data
curl -q -fsSL https://raw.githubusercontent.com/rfordatascience/tidytuesday/main/data/2020/2020-02-11/hotels.csv -o data/hotels.csv
.venv/bin/python -B -m unittest test_hotel_data test_hotel_trial
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -B hotel_trial.py
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -B hotel_trial.py --lock 7b6a61561c405d67ba8e75b8300c6f5f6ece2ae403d0bfc37755c723f11d62ba
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -B hotel_drift.py
```

The first invocation hashes the source, reviewed code and validation result.
The second requires that local freeze before scoring. The historical diagnostic
requires both original receipts, including test digest
`fa995ab09d4eb4635419f854a8d1e5f9cb3fe0f99319a7d8bf22afd6e441ab3f`.
It replays the NOX batch with fixture grants and verifies each ranking before
attribution. Local hashes are integrity checks, not proof of authorship.
