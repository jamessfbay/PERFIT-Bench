# Can a shared tree ensemble replace the current rankings?

**No general replacement.** Replicate the Orange risk result, keep the other
three challengers on hold, and do not infer that calling customers improves
retention. These are local, noncommercial, offline experiments.

## Measurements

Precision means the fraction of the fixed review list with an observed positive
outcome, not classification accuracy over the whole dataset. The interval is
for the **difference** in precision, in percentage points. Higher AP (average
precision) and lower Brier loss (mean squared probability error) are better.

| Source | Held out / slots | Hits, old to new | Precision, old to new | Change [95% interval], pp | AP | Brier | NOX |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| UCI shoppers | 4725 / 472 | 142 to 133 | 30.08% to 28.18% | -1.91 [-5.93, +3.18] | .2772 to .2784 | .1662 to .1638 | hold |
| UCI bank | 8238 / 823 | 567.72 to 567.56 | 68.98% to 68.96% | -0.02 [-2.05, +2.96] | .4467 to .4594 | .2642 to .2702 | hold |
| UCI telecom | 630 / 63 | 46 to 55 | 73.02% to 87.30% | +14.29 [0.00, +23.81] | .7157 to .8836 | .0757 to .0434 | hold |
| Orange controls | 1471 / 294 | 22 to 43 | 7.48% to 14.63% | +7.14 [+4.07, +9.86] | .0688 to .1602 | .0360 to .0338 | replicate |

The only new benchmark is shoppers. Its two later months were scored after
fixing the inputs and model. The three earlier cohorts are retrospective
regression checks, **not** new independent confirmations. No hyperparameter,
threshold or feature search was run against their test labels this round.
The two classifiers use the same operational features available to the
baseline; the ensemble can learn interactions instead of following one prefix
order. Rankings, not predicted causal effects, are being compared.

## Protocol

- [UCI shoppers](https://doi.org/10.24432/C5F88Q), C. Sakar and Y. Kastro
  (2018), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Project the three page counts, their durations in whole seconds and weekend.
  Do not use PageValues, demographic proxies, month as a feature or Revenue
  as input. Use through September for fitting (7,056), October for baseline
  choice (549), November and December for testing. These are full-session
  summaries, not proof of early purchase prediction. Compare two field orders
  and two smoothing weights on validation only.
- [Bank and telecom](OPERATIONS.md): same chronological and profile-grouped
  splits, fields, 10% budget and validation-selected hierarchical challenger
  as the previous trial. Counts at tied cutoffs are uniform expectations.
- [Orange](RETENTION_TRIAL.md): reuse its profile split. Compare the earlier
  control risk score against a pooled model with a training assignment feature,
  set to zero at inference. Categorical vocabularies come solely from training.
  Evaluate risk on untreated holdout customers only, at 20% capacity.
- BI combines histogram boosting and extremely randomized trees 50:50 with
  fixed settings and seed 417. The choice to freeze a simple ensemble rather
  than search validation repeatedly draws on [TabArena](https://proceedings.neurips.cc/paper_files/paper/2025/hash/1697e3fb412da11dc9488249f9e7bbc9-Abstract-Datasets_and_Benchmarks_Track.html).
  It is not a reproduction of their benchmark.
- PERFITRSI re-ranks the same paired draws 2,000 times with a fixed model.
  Resample by session for shoppers, 20 consecutive blocks for bank, identical
  profiles for telecom, and individual controls for Orange. Percentile intervals
  are descriptive, conditional on the fitted models, not adjusted for multiple
  comparisons or future distribution shifts. A zero lower bound fails.
- NOX checks counts, rates, paired improvement and non-regression of AP and
  Brier. A pass only requests replication. KEE records review suggestions with
  aggregate evidence digests. Any hold vetoes a cross-dataset candidate.

## Do calls help?

Following [treatment prioritization evaluation](https://doi.org/10.1080/01621459.2024.2393466),
separate predictive hits from the randomized policy comparison. At the
same 1,189 slots on the **full** Orange holdout (5,948), 461 selections overlap.
Using the [previous weighted contrast](RETENTION_TRIAL.md), changing the
ranking gives an estimated **+1.33 pp** in retention per assigned slot
(approximate 95% interval **-2.20 to +4.86**). As a sensitivity check, subtract
the training-fitted no-call risk prediction from churn in both arms before
differencing, following the principle of [outcome adjustment](https://arxiv.org/abs/2210.02152).
The adjusted result is **+1.00 pp [-2.33, +4.33]**. Neither resolves the sign.
This is not an estimate of profit or the effect of answering a call. Even a
positive paired screen requires separate checks versus no call and random.
No rollout, contact list or production action is authorized.

## Reproduction

Use the data instructions in OPERATIONS.md and RETENTION_TRIAL.md. Sibling
projects must contain the matching BI rankers, PERFITRSI paired evaluator,
NOX gates and KEE lesson generator. Override paths with --bi, --nox,
--perfitrsi and --llm-kee. The default public scorer still uses no packages.

```sh
mkdir -p data
curl -q -fsSL https://archive.ics.uci.edu/static/public/468/online+shoppers+purchasing+intention+dataset.zip -o data/uci-shoppers.zip
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-rank.txt
.venv/bin/python -B -m unittest test_accuracy_metrics test_accuracy_trial
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -B accuracy_trial.py
```

For optional local registration, build the sibling LLM-KEE debug
`kee-heuristics` binary and append `--register`. It writes only to the local
experiment registry via the existing CLI. The aggregate receipt in
`results/accuracy/` includes dataset and implementation hashes. Two local
registered runs produced receipt
`0064bc1973994a0753a9c3555ede26415ca290cd25931c2b7a3e4421134301ae`
and the same evaluated revision 2. Binary or dependency changes may alter
the receipt. Do not redistribute the Orange data or trained models.

Next: evaluate on a new authorized telecom cohort with a preregistered
contact budget. Investigate bank probability drift separately, and use
timestamped pre-checkout events for any prospective shopping experiment.
