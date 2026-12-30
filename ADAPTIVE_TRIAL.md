# Does an adaptive decision policy beat an established one?

**No reliable gain over the fixed comparators yet.** This is an offline,
single-machine Python study with no authority to contact a customer or change
a live policy. It measures selection quality, protection of a shared queue and
the value of settled history, not end-to-end production readiness.

## Outcomes

Each arm uses the same monthly budget. Numbers are expected positives per
allocated slot, including uniform fractional weights for ties. They do not
measure classification accuracy, causal impact or profit.

| Evaluation | Slots | Simple baseline | Established static | Cold adaptive | Adaptive with prehistory |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bike demand, Jan-Dec 2012 | 869 | 84.201% | 84.201% | 84.201% | 84.201% |
| Retail reorder, Apr-Nov 2011 | 800 | 43.881% | 86.843% | 76.723% | 86.872% |

- Bike: 8,734 hourly observations in the test year. The challenger kept
  reversing direction. No monthly switch, no incremental benefit. The
  protected challenger alone scored 84.229%, too small to establish an edge.
- Retail: cold start waited for two settled periods, missing 81.19 expected
  hits versus the warm run. Using the three preceding months recovered
  10.15 percentage points. The warm policy gained only **0.029 points**
  (0.23 expected hits) over the established frequency/recency ranking.
  October lost 0.24 expected hits. The paired descriptive 95% range was
  -0.019 to +0.049 points; no promotion. This prehistory remedy was introduced
  after seeing the cold run. It is a retrospective correction, not an
  independent confirmation on unseen orders.
- The two series do not share a label or economic value. Do not average their
  percentages. A fixed policy that never changes cannot prove adaptability.
  Here the bike route stayed on the baseline throughout and the warmed retail
  route stayed guarded throughout the scored window. The cold retail switch
  is real historical replay; the explicit rollback test uses synthetic data.

### Capacity vs outcomes

[Hotel regression](HOTEL_TRIAL.md), same 553 slots and 5,531 cases:

| Arm | City slots | City hits | Resort slots | Resort hits | Total hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 499 | 166.20 | 54 | 26 | 192.20 |
| Challenger | 398 | 132.87 | 155 | 66 | 198.87 |
| Challenger with 90% capacity floors | 449.1 | 145.80 | 103.9 | 48.13 | 193.92 |

Protected selection recovered 12.93 expected city hits, at a cost of 4.94
total hits versus the unrestricted candidate. It guarantees a fraction of
baseline **capacity**, not outcomes. These are fractional offline allocations,
not an integer dispatch schedule. The gateway never approved hotel outreach.

### Action value

Recomputed the [email](EMAIL_TRIAL.md) and [retention](RETENTION_TRIAL.md)
randomized assignment estimates from source records and checked the original
pinned reports and batch reviews. Approximate 95% intervals per slot below.
The sensitivity example assumes 40% contribution per unit of email spend and
0.05 per send; 100 per retained customer and 2 per assigned call. Values and
costs are illustrative, not observed margins. Equal-budget cost cancels.

| Assignment policy | Net vs no contact | Net vs equal-budget random | Decision |
| --- | ---: | ---: | --- |
| Email response | 1.36 [0.10, 2.62] | 1.02 [-0.14, 2.17] | Hold |
| Email uplift | 0.75 [-0.31, 1.81] | 0.41 [-0.57, 1.38] | Hold |
| Retention risk | -0.22 [-3.69, 3.25] | 1.42 [-1.51, 4.34] | Hold |
| Retention uplift | -0.15 [-2.76, 2.46] | 1.48 [-0.84, 3.81] | Hold |

The estimand is assignment, not confirmed exposure. These historical trials
do not identify effects of new interventions or effects outside their study
populations. The default with unknown unit economics is hold, no net numbers.

## Implementation and audit

- PERFIT-Bench freezes source and implementation hashes and the BI validation
  route before scoring. Bike and retail use separate histories. Each month
  is a batch decision; outcomes are assumed settled before the next month.
  Baseline and challenger are both evaluated on the same fully observed
  historical labels. Do not use this approach for selectively observed rewards.
- BI first reserves 90% of each group's baseline expected slots using that
  group's best candidate scores. The rest maximize candidate score globally.
  CTOLoopRust independently checks feasibility, ties and improving exchanges.
- KEE selects the protected challenger after two consecutive wins, a pooled
  gain of at least 1 point over up to three periods and worst group hit loss
  at most 10% of that group's baseline slots. Otherwise fall back. This learns
  a choice among fixed alternatives, not new model parameters or policies.
- PERFITRSI checks consecutive dates, capacities, earlier receipt dependencies
  and selected scores. It excludes prehistory from performance. Its interval
  resamples realized monthly differences with 2,000 contiguous two-month block
  draws, conditional on realized routes. Eight and twelve months give little
  statistical power; intervals are descriptive, not deployment guarantees.
- NOX independently replays proposals, receipts, capacity floors, cold/warm
  equality and promotion rules. CLAW checks pinned bytes. Randomized replays
  use the existing KG consistency, MemShare grant and Runner isolation path
  with fixture grants and clock. The monthly benchmark uses local trusted
  artifacts, not a production identity service. No new Rust service, signing
  infrastructure or live deployment is implied.

## Data and reproducibility

Python 3.13 with requirements-rank.txt and sibling BI, CTOLoopRust, NOX,
PERFITRSI, LLM-KEE, LLM-Runner, LLM-CLAW, LLM-MemShare and LLM-KG checkouts.
Use --bi, --cto and --nox where supported for alternate worktree paths.
Set BI_DIR, CTO_DIR, NOX_DIR to run the optional cross-repository tests.

- [UCI Bike Sharing](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)
  (Hadi Fanaee-T, CC BY 4.0). Predict at least 400 rentals per observed
  hour from calendar features only. Jan-Sep 2011 trains the hierarchy and
  tree ensemble; Oct-Dec 2011 selects a static ranking and supplies the warm
  history. Workdays and other days share a monthly 10% budget. Missing hours
  are not imputed. This is not a simulation of fleet rebalancing.
- [UCI Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail)
  and [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii):
  data/retail.zip and data/retail-ii.zip. Count unique positive non-cancellation
  invoices for identified buyers over 90 days. Use the older source only for
  Oct-Nov 2010 to avoid overlap. First-quarter 2011 is prehistory. Group by
  latest market (UK/other); 100 slots per month. Predict a positive invoice,
  not net revenue. Comparator: frequency, then recency. Baseline: recency.
- Use the original pinned data/hotels.csv and the two randomized studies'
  files under their respective terms. The latter also require the email and
  retention aggregate receipts listed in decision_replay.py. Do not redistribute
  customer data. All outputs below are local digests of aggregate results.

```sh
mkdir -p data
curl -q -fsSL https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip -o data/uci-bike.zip
.venv/bin/python -B -m unittest discover
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -B adaptive_trial.py
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -B adaptive_trial.py --lock 75fad6817068618cf0bb7cbade28be8bf972e1809ff3bd4e98817ed86e46aa0c
python3 -B ../NOX/tools/operations/adaptive_review.py results/adaptive 75fad6817068618cf0bb7cbade28be8bf972e1809ff3bd4e98817ed86e46aa0c 83bbca7e687564eb5871158320008bd76672a150758429e1c463102bccad67f0
.venv/bin/python -B outcome_trial.py
.venv/bin/python -B outcome_trial.py --email-margin 0.4 --email-cost 0.05 --retained-value 100 --call-cost 2
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -B allocation_bench.py
```

The review command exits 1 for the expected holds. Two reruns yielded the
same adaptive receipt. Scenario digest:
`911672f8b76679a014bffbbf986e436a3b74408244ef1e9ee4e17544b522fa1a`.
Hashes check drift and are not signatures.

## Cost and next check

Local hotel queue, 5 warm-ups plus 50 timed repetitions, rotating order,
excluding data loading, model training and receipt I/O:

| Selection path | P50 ms | P95 ms |
| --- | ---: | ---: |
| Unconstrained ties | 0.826 | 0.935 |
| Protected | 5.044 | 6.007 |
| Protected plus independent verification | 9.958 | 11.531 |

The additional checks cost time; this is not an acceleration claim. Next,
freeze a new time window with real outcome availability timestamps and group
loss budgets agreed before scoring. Compare against the strongest incumbent,
validate integer allocations, and require independent replication and actual
unit economics before considering a live pilot.
