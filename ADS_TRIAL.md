# Criteo v2.1: offline conversion ranking

**Research only.** The two scoring rules both beat a random audience on the
released benchmark. Neither established an advantage over the other. The
appropriate next step is an independent replication, not a campaign.

## Source and boundary

Diemert, Betlei, Renaudin and Amini, [A Large Scale Benchmark for Uplift
Modeling](https://openreview.net/pdf?id=Q83-QeTB9lS), AdKDD 2018.
[Criteo's release](https://huggingface.co/datasets/criteo/criteo-uplift/tree/2424920019e49d52d72c13ac1143ec5d53af276b)
is labeled [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
The release uses nonuniform subsampling to obscure the original treatment
effect. Its projected features are anonymous. These results describe only
the released data, not causal effects in the original population, actual
sales, incremental dollars, profit or expected performance on customers.
No raw data, fitted parameters or target audience lists are distributed.
No campaign execution, shared-memory update or automatic promotion occurs.

## Protocol

- Validate the 311,422,618-byte compressed archive against the pinned LFS
  SHA-256 and verify the exact CSV schema and all 13,979,592 rows.
- Use DuckDB 2.0.1 hash buckets over the 12 features, keeping identical
  profiles together. Train: 8,387,900; validation: 2,796,166; test:
  2,795,526. This is not a chronological or independent campaign split.
- Use training quartiles of f0 through f3 for a small hierarchical model.
  Fit conversion rates for each treatment arm, shrinking sparse cells
  towards their parent. Rank by treated rate (response) or treated minus
  control rate (uplift). Never rank on assignment, visits, conversions or
  actual exposure. The arms describe assignment, not ad delivery.
- Select smoothing from 20, 200, 2000 on validation only (both chose 20).
  Fill floor(N/10) slots, breaking ties by the same hashed row order.
- In each arm average the conversion indicator times the selection indicator
  divided by the selection fraction. Subtract the control mean from the
  treated mean. The random policy uses the unweighted difference. For
  advantage, subtract that unweighted indicator at the individual level;
  compare the two rankings by differencing their indicators on each row.
  Report approximate normal 95% intervals from within-arm sample variances.
  Intervals ignore campaign clustering, sampling bias, model fitting and
  multiple comparisons. The evaluator uses pooled assignment shares, so
  variation across the underlying experiments is an additional limitation.

## Observations

Test capacity: 279,552. Contrasts below are in **percentage points**, not
percent improvements. The gate screens for adequate support and positive
lower bounds both against no treatment and against random assignment of
the same number of targeting slots.

| Policy | Conversion contrast | Difference from random (approx. 95% interval) | Research gate |
| --- | ---: | ---: | --- |
| Random audience | 0.1121 | reference | baseline |
| Response | 0.9729 | +0.8607 [0.7459, 0.9756] | replicate |
| Uplift | 0.9724 | +0.8603 [0.7457, 0.9749] | replicate |

276,464 selections overlapped. Uplift minus response was -0.00043 pp
[-0.01181, +0.01096]. This does not establish that the two methods are
equivalent. It provides no reason to prefer the more complex one here.
This conversion study does not reverse either hold in the separate
[Hillstrom spend trial](EMAIL_TRIAL.md).

## Reproduce locally

For authorized noncommercial use only, install the pinned requirements and
place the above release's criteo-research-uplift-v2.1.csv.gz at
data/criteo-v2.1.csv.gz. Check out BI and NOX alongside PERFIT-Bench.

```sh
.venv/bin/python -B -m unittest test_criteo_data test_ads_trial
.venv/bin/python -B ads_trial.py --bi ../BI --nox ../NOX
```

Override those directories for worktrees. The adapter uses a temporary
snapshot, a 2.5 GB DuckDB memory limit and four threads. Allow additional
space for spill. Results under results/ads/ are local aggregate receipts
with code versions. A rerun on the same data is a reproducibility check,
not a second experiment.
