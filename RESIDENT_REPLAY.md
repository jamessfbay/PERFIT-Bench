# Reusing computation without reusing a verdict

This is a local offline path for fully labelled evaluation, not an online agent service.
The original FinQA test set has already been used for prior experiments. Timing
ratios do not establish generalization, model superiority or business impact.

## Two separate experiments

One warmup and six rotated samples per configuration, in milliseconds per 1,147
questions. Medians include IPC. Neither four-worker path caches rankings.

| Retrieval path | Setup outside timed runs | Retrieval + independent audit |
| --- | ---: | ---: |
| Original serial, rebuild every time | Included | 650.56 |
| Resident index, one worker | 669.47 | 122.22 |
| Resident index, four workers | 270.39 | 54.15 |

The first setup also launches the RSI process. The evaluation suite is frozen
before timing. Serial submissions go through the original submit/audit/RSI path.
The new path reuses the verified submission identity on exact matches, **not**
the audit report. This 12.01x ratio compares total elapsed wall time on repeated
batches, not first-use latency or a CPU efficiency ratio. All rankings, 821
complete hits and receipts matched. In a separate sparse update, the tree
challenger supplied every 100th ranking: 12 changed, 1,147 independently
audited and one fixed. The same predictions submitted in full got the same
receipt. This is a parity test, not a new routing rule.

| Fixed-feature tree experiment | Scoring | Including audit and RSI |
| --- | ---: | ---: |
| One worker | 12.67 | 32.37 |
| Four workers | 4.27 | 23.84 |

This comparison **also** pays 224.13 ms for features and 165.02 ms to load the
model, feature snapshot and services once. The same 48-tree classifier and
features reproduced all original top-five rankings. It fixed 165 cases but
regressed 47. Keep it on hold. An earlier end-to-end inference experiment that
included extraction split the original CLI into four subprocesses and got slower
(98.11 to 172.64 ms before audit). Do not compare that directly to scoring
precomputed features. Neither experiment reached a 100x overall improvement.

## Shared contract

- The host binds one worker to one authorized, read-only input snapshot. Do
  not share these processes across principals. No grants are inferred from a
  digest. If a grant changes, retire the process; benchmark inputs are public.
- KG loads documents once. The worker replies with the SHA-256 of its first
  JSONL line excluding the newline. Requests send that snapshot and ordered
  [page index, question] pairs. Runner's forest worker binds model, width,
  top-k and feature groups to a separate snapshot. It accepts ordered group
  IDs and 1–16 workers. Both use bounded parallelism per batch, not a persistent
  thread pool. Inputs are trusted local files; these are not public HTTP APIs.
- The Python VerifiedStream adapter works for evidence-only and action suites.
  The evaluator owns labels and opens the frozen suite by pin. The first call
  supplies the full roster. Further calls require the prior review_sha256.
  With delta=True supply only replacements, including both ranking and action
  where applicable. An empty patch still replays the full audit. One stream
  has one in-memory parent; the shared SQLite suite enforces trial limits.
- Output equality skips unchanged row validation in the incremental pass.
  New predictions still use normal submission and grading. Every audit rereads
  and verifies the evaluator fingerprint, frozen spec, stored predictions and
  review digest, regrading all cases including group, cost and action gates.
  The RSI process independently recalculates paired counts on every measured
  batch. Any drift or timeout fails the trial; no release follows a benchmark.
- Storage is local, not WORM or signed. Keep the expected pin outside the
  candidate process. On restart begin with a full authenticated submission.
  Changing documents, features, labels, policy, model or scorer requires
  rebuilding the relevant snapshot and comparing against a fresh control.

## Reproduce

Requires the sibling repositories, local inputs and frozen binaries from
[the previous trial](HEURISTIC_LOOP.md). Preserve the release numeric_report,
kg-rank and rsi binaries: building over them invalidates old pins. Build only
the new targets from PERFIT-Bench with Rust 1.98:

```sh
cargo build --release --locked --manifest-path ../LLM-KG/Cargo.toml --example report_session
cargo build --release --locked --manifest-path ../LLM-Runner/Cargo.toml --example forest_session
cargo build --release --locked --manifest-path ../PERFITRSI/Cargo.toml --bin rsi --target-dir ../PERFITRSI/target/resident
.perfit/rank-env/bin/python resident_trial.py results/new-resident
.perfit/rank-env/bin/python forest_trial.py results/new-forest
```

Use fresh output directories. The default pin is the original learning-v3
experiment. A new machine needs a separately regenerated rank-v4 and learning-v3
freeze and the matching --freeze argument. Do not override a failed hash check
with unreviewed inputs. Each run records timings, versions and receipts in
result.json and stores private grading data in suite.sqlite. Only publish
aggregates and opaque references.
