# Paired heuristic learning: third local replay

**HOLD. No production changes.** This covers offline selection, retrieval,
submission, audit and independent Rust scoring, not a live system benchmark.
The 100x target was not met. This experiment reuses public outcomes and is not
independent evidence for deployment.

## What was measured

On FinQA, a hit requires every annotated evidence ID in the budget (at most
five); it is not answer accuracy. The previously trained ranker, numeric
incumbent and prose-preserving variant are the available actions. Split 883
development queries by issuer into 513 training and 370 validation examples.
All five proposed changes regressed at least one validation case: fixed/lost
3/1, 4/2, 3/1, 4/1 and 1/1. The retained policy is numeric. It does not
improve retrieval quality over that incumbent. The more aggressive learned
model in [the earlier trial](RANK_TRIAL.md) got 939 complete cases but broke
47 previously complete cases. Do not confuse higher recall with safe adoption.

For the same 1,147 previously used test questions, rotate three methods after
one warmup and take six timing samples. Use top-k capped by the respective
reference and re-grade every submission, including cache hits. No network
requests or LLM calls. Effective speedup is the ratio of complete cases per
median elapsed second. Four parallel shards vs serial references: wall time,
not CPU savings. "Uncached" refers to the result cache, not OS page caches.
The repeat workload is 100% identical and neither reference uses such a cache.

| Reference | Complete before / after | Fixed / lost | Reference ms | Uncached ms / effective | Exact repeat ms / effective |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rust numeric | 821 / 821 | 0 / 0 | 667.76 | 248.25 / 2.69x | 74.32 / 8.98x |
| rank-bm25 0.2.2 | 674 / 821 | 173 / 26 | 547.61 | 257.54 / 2.59x | 74.91 / 8.90x |

Against numeric, the same 821 complete cases at 100x require 6.68 ms total.
Uncached retrieval took 203.69 ms, judge 34.26 ms and Rust cross-check 10.05 ms
(component medians). Even removing retrieval would not suffice. Next profile
a shared immutable evaluator snapshot and a persistent independent verifier;
neither cached grades nor weaker gates count as verification. Measure the
uncached path again on previously unseen issuer blocks.

An independent list-based exhaustive search returned the same first proposal,
training cohort mask and gain as the bitmap search on 200 generated cohorts
and the training split. Median time including index construction on the latter:
3.48 vs 1.04 ms, 30 samples each. Not included in the retrieval timings.

Retail uses previously settled UCI monthly outcomes at a 100-slot budget.
April-August 2010 trained the rule, September-November 2010 validated it.
In April-November 2011, frequency achieved 698.413 vs recency 351.046
tie-adjusted expected hits out of 800; it **ties** the fixed frequency strategy.
These are neither measured conversions nor incremental revenue. A separate
chronological stream confirmed the change after April-June 2011; July-November
retained it. The eight-month comparison is retrospective, not eight months of
running the confirmed policy.

## Reproduction

Optional ecosystem experiment only. Follow [the rank trial](RANK_TRIAL.md)
to create the pinned model and freeze under results/rank-v4. Requires sibling
PERFITRSI sources and release rsi, LLM-KG binaries, LLM-Runner bench adapters,
NOX with tsx installed, LLM-KEE debug kee-heuristics and the local settled
results/heuristics-v2/phase7.json. Use Node 24 and the pinned rank environment.

```sh
export NODE="$(command -v node)"
.perfit/rank-env/bin/python learn_trial.py results/new-learning
# Use the digest printed above as PIN. Use a fresh directory for each experiment.
.perfit/rank-env/bin/python learn_trial.py results/new-learning --replay "$PIN"
.perfit/rank-env/bin/python search_profile.py
.perfit/rank-env/bin/python stream_trial.py results/new-learning/stream.sqlite
```

Local replay pin: e776819896f5bb7503dcc768c4046e23726965c16997da81887d26d783277139.
learning.json holds input fingerprints, rule lineage and isolated KEE
evaluation references. evaluation.json holds raw timing samples, audit receipts
and results. SQLite grading ledgers contain private evaluation labels. Keep
these outputs local. NOX route parity and KEE registry checks run outside the
timed loop. The timed cache uses a fixed public-data grant, **not** MemShare.
Runner's optional memory_rank adapter uses the authorized batch-read API before
and after ranking. Use a trusted service origin and a separate instance per
worker identity. Its tests use contract doubles, not a live service. CLAW's
per-fetcher parser cache is tested separately and is not in these timings.
