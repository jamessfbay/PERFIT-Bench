# Would a different call list improve retention?

**Hold both rankings.** In a historical experiment, the estimated difference
between ranking by incremental retention and ranking by churn risk was +0.07
percentage points per allocated call slot. Its approximate 95% interval
(-2.40 to +2.53 points) includes meaningful losses as well as gains.

## Data and boundaries

The [authors' release](https://github.com/TheoVerhelst/Churn-Uplift-Dataset-Paper)
by Theo Verhelst, Denis Mercier, Jeevan Shrestha and Gianluca Bontempi
covers a randomized retention campaign among high-risk Orange Belgium customers.
See the [variable definitions and terms](https://www.uplift-modeling.com/en/v0.7.0/api/datasets/fetch_orange.html).
The data are listed as CC BY-NC-ND. This is an offline, noncommercial study.
Do not publish records, contact lists or trained models. No live calls or
customer system writes take place.

Obtain the authors' original uncompressed CSV separately under applicable terms
and place it at `data/orange-retention.csv` (ignored). The locally observed SHA-256
is `1a4cc47345ffae2fdeb46de6dbeeba918d4a7ded02e98b8b7c2f3e3ae5c9740e`.
The loader verifies bytes, schema, counts and binary labels before analysis.
9,010 of 11,896 customers were **assigned** to calls, not necessarily reached.
The outcome is churn within two months, not revenue or lifetime value.

## Reproduce

Python 3.10+ standard library, from this directory. Use sibling checkouts
containing the BI scorer and NOX gate; substitute the relevant worktree paths.

```sh
python3 -B -m unittest test_retention_data test_retention_trial
python3 -B retention_trial.py --bi ../BI --nox ../NOX
```

The local output `results/retention/<receipt>.json` contains aggregate counts,
estimates, gate reasons, input and module hashes. A repeat on identical inputs
checks the existing receipt. No per-customer predictions are written.

## Evaluation contract

- Sort unique profiles by the digest of the split tag `orange-v1` and 178 baseline
  features only. Reject duplicates. Train on the first 5,948 and evaluate on the
  remaining 5,948. No tuning on the evaluation set.
- BI uses training quartiles for the 160 numeric features and unchanged values
  for the 18 factors. Within each arm, average the marginal churn rates shrunk
  toward the arm mean with prior weight 50. Rank by control score (risk) or
  control minus assigned score (uplift). These are rankings, not calibrated
  individual probabilities. Break ties with a common feature-only hash.
- Allocate floor(20% of holdout) = 1,189 slots per policy. There are 600 shared
  selections. Holdout totals: 55 churns among 1,471 controls and 151 among
  4,477 assigned. Risk selected 22/294 and 51/895 churns respectively; uplift
  selected 13/286 and 23/903.
- For selected indicator S and budget share q, compare the control and assigned
  means of churn times S/q, in that order. This estimates retention gain per
  slot relative to no call. Use weight 1 for random allocation in expectation,
  S/q - 1 for a policy versus random, and (S_uplift - S_risk)/q for the paired
  contrast. Do not subtract independent intervals or condition on answering.
- Approximate intervals use 1.96 times the square root of the sum of arm sample
  variances divided by their respective arm sizes. These are exploratory,
  pointwise intervals conditional on training, not simultaneous guarantees.

| Ranking | vs no call, pp (95% interval) | vs random, pp (95% interval) | NOX |
| --- | ---: | ---: | --- |
| Random | +0.37 (-0.74, +1.47) | baseline | reference |
| Risk | +1.78 (-1.69, +5.25) | +1.42 (-1.51, +4.34) | hold |
| Uplift | +1.85 (-0.76, +4.46) | +1.48 (-0.84, +3.81) | hold |

NOX reconstructs both intervals from aggregate counts, checks disjoint and
verified inputs, requires at least 1,000 holdout rows, 100 selected customers
and 10 selected churn events per arm, and requires both lower bounds above zero.
Even a pass only requests replication. Count checks establish consistency, not
independent authentication of the source.

Next: freeze the policies and evaluate a new, authorized randomized cohort
with recorded call costs and retained margins. Do not tune on this holdout
or interpret reproducible output as an independent replication.
