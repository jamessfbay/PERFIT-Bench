# PERFIT-Bench

**Did a retrieval change find more of the required evidence, or just return more material?**

PERFIT-Bench is an offline Python library and CLI for comparing two retrieval systems
on the same cases. It tracks which cases were fixed, which regressed, and how many
additional evidence IDs each system returned. The evaluator never imports or runs
your model. No API keys, sibling repositories, database, or downloads are needed.

The optional [venture snapshot study](VENTURE.md) fetches four pinned public datasets and supports offline replay.

Optional ecosystem study: [paired heuristic learning and throughput results](HEURISTIC_LOOP.md).

[Business decision routing](DECISION_ROUND.md): select a ranker on validation
data, audit fixed-capacity results and replay authorized offline decisions.

[Hotel transfer test](HOTEL_TRIAL.md): a later quarter reversed the validation
result. Trace the change to the allocation of a shared review budget.

[Adaptive decisions](ADAPTIVE_TRIAL.md): audit monthly strategy changes,
capacity floors, prehistory, randomized action value and verification latency.

[Business triage pilot](OPERATIONS.md): compare pre-call marketing and churn
rankings under the same review budget, with offline learning and stability checks.

[Randomized email study](EMAIL_TRIAL.md): estimate incremental spend versus
no contact and versus a random audience at the same contact budget.

[Criteo conversion benchmark](ADS_TRIAL.md): a noncommercial study of
fixed-capacity response and uplift rankings, including a paired comparison.

[Retention call trial](RETENTION_TRIAL.md): test whether targeting likely
responders retains more customers than targeting likely churners. NOX
recomputes the reported effects from aggregate counts before deciding.

[Predictive accuracy review](ACCURACY_TRIAL.md): a frozen tree ensemble
versus previous rankers across four datasets, with paired uncertainty,
separate intervention checks and review-only lessons.

[Founder pilot check](FOUNDER_TRIAL.md): replay repeat-order thresholds
against later cohorts without conflating orders, net revenue or startup success.

[Minimal intervention learning](INTERVENTION.md): grade guided recovery separately
from unaided transfer, with an offline Rust/TypeScript localization pilot.
Follow-up: [resident Rust retrieval, batch inference and full audit parity](RESIDENT_REPLAY.md).

## Quick start

Python 3.10+ with the standard library is enough.

```sh
git clone https://github.com/jamessfbay/PERFIT-Bench.git
cd PERFIT-Bench
python3 -m perfit_bench examples/cases.jsonl examples/baseline.jsonl examples/candidate.jsonl --check
python3 -m unittest discover
```

The three synthetic cases go from 2/3 to 3/3 complete, fixing `sales` without
losing a case or increasing the budget. The result is `needs_blind_review`,
not permission to deploy. For a shell command, install into a virtual environment
with `python3 -m pip install .` and use `perfit-bench` instead of `python3 -m perfit_bench`.

## Independent evaluation

Use [frozen suites](SUITES.md) to separate the evaluator from a retriever or
decision agent. The evaluator pins a baseline, labels, scoring code and budgets
before receiving predictions. A candidate receives only public inputs and a
limited receipt; a reviewer can replay the stored submission. The included
shipping example distinguishes a correct action grounded in evidence from a
wrong action backed by the same retrieval. Uses Python's standard `sqlite3`.

### Development FinQA probe judge

Run `python3 -I dev_probe_judge.py DATASET_PATH SHA256 < submission.json` with
Python 3.11+ and the lowercase SHA-256 of the exact FinQA JSON array file.
This offline scorer has no production or policy promotion authority.

Stdin is one JSON object with exactly `indices` (nonempty, unique, zero-based),
`plans` (one per index, in order), and `policies` (active, trial, parent).
Each policy maps all six scopes (`available_total`, `none`, `single`, `pair`,
`dense_context`, `dense`) to actions. Each plan has exactly `scope`, `paths`
(rankings for `adaptive`, `keep`, `lead`, `total`, `lexical`, `adjacent`), and
`submitted` (the three `paths[policy[scope]]` rankings in policy order).
Rankings preserve `keep` (at most five IDs) and append at most one ID.
IDs must be unique within a ranking: `text_N` indexes pre- then post-text,
and `table_N` indexes table rows, both from zero.

Stdout is one JSON receipt: `submission` hashes the raw stdin bytes with
SHA-256; each entry in `rows` contains `scope`, three ordered `arms` scores,
and `hits` by action. Scores are 1 only for complete coverage of the row's
nonempty `qa.gold_inds` keys, otherwise 0. Invalid input exits nonzero without
a receipt.

## Evaluate your own runs

Use three UTF-8 JSON Lines files. Supply the trusted case list separately from
model outputs. Do not send the gold labels to the retriever.

[Cases](examples/cases.jsonl), one record per question:

```json
{"id":"sales","available":["header","row","note"],"required":["row","note"],"initial":["row"],"groups":["mixed"]}
```

- `available`: IDs that actually exist for this case.
- `required`: all IDs needed for a complete hit. Missing references stay in the denominator and block advancement.
- `initial`: frozen ranking prefix. Use `[]` when comparing two complete retrieval systems from scratch.
- `groups`: optional slices, represented as an array (use `[]` for none). Groups may overlap.

[Baseline](examples/baseline.jsonl) and [candidate](examples/candidate.jsonl)
each provide the full ranked list for each case:

```json
{"id":"sales","ranked":["row","note"]}
```

Rows are joined by case ID, not position. Duplicate IDs, missing or extra cases,
unknown predictions, replacement of the initial ranking and extra fields are invalid.

```python
from perfit_bench import evaluate

cases = [{"id":"x", "available":["a","b"], "required":["b"], "initial":[], "groups":[]}]
baseline = [{"id":"x", "ranked":["a"]}]
candidate = [{"id":"x", "ranked":["b"]}]
report = evaluate(cases, baseline, candidate)
print(report["changes"]["fixed"])  # ['x']
```

## Read the report

- Coverage is the fraction of cases containing **all** required evidence, not answer correctness.
- Error reduction is (fixed − lost) / baseline errors, or null when there were no baseline errors.
- Budget is the total number of IDs beyond the initial prefix. It is not latency, token count, or dollars.
- A candidate is held for no net gain, any lost case, a declining group, increased total budget, or invalid labels.
- The CLI records SHA-256 hashes of the three files. These identify inputs; they do not authenticate their origin.
- Exit codes: 0 for a valid report, 1 for a held candidate with `--check`, 2 for invalid inputs. No report authorizes deployment.

## Case study: financial reports

A local replay of 6,223 previously used FinQA training-split cases illustrates why
coverage alone can be misleading. These are not blind-test or production results.

| Strategy | Complete | Fixed vs V2 | Lost | Extra IDs |
| --- | ---: | ---: | ---: | ---: |
| V2 baseline | 4,885 | 0 | 0 | 4,003 |
| Rerank up to one | 4,953 | 189 | 121 | 4,003 |
| Rerank up to two | 4,934 | 196 | 147 | 4,003 |
| Append in document order | 4,930 | 45 | 0 | 10,226 |
| Append by learned relevance | 5,208 | 323 | 0 | 10,226 |

The last two methods kept every V2 result by construction. Both exceeded the
original budget. All four variants were held. The [recovery study](RECOVERY_V3.zh-CN.md)
describes training, controls and limits. Raw datasets and individual predictions
are not distributed. See the [source manifest](sources.json) for provenance.

## Quality and speed

The [FinQA ranking trial](RANK_TRIAL.md) compares a learned Rust ranker, the
previous numeric ranker and rank-bm25 under matched retrieval budgets. It
measures retrieval and the offline evaluation path separately. Faster results
with lost cases are **held**, not promoted.

## Optional research integrations

Only `perfit_bench/` is installed. Root experiment scripts and frozen manifests
are kept at their historical paths for replay compatibility. They are **not**
required for the public CLI or its tests.

| Track | Additional prerequisites |
| --- | --- |
| [Business, SEC and engineering pilots](PILOTS.md) | Local datasets, optional Python packages in requirements.txt, NOX and Node for SEC |
| [Catalog](CATALOG.zh-CN.md) and [retrieval](FOLLOWUP.zh-CN.md) | Local data, BI, LLM-KG and PERFITRSI for the corresponding experiments |
| [Seven phases](HEURISTICS.zh-CN.md) and [five generations](FIVE_ROUNDS.zh-CN.md) | Frozen ranks, NOX, LLM-KG, LLM-KEE, PERFITRSI |
| [V3 comparison](RECOVERY_V3.zh-CN.md) | Full integration stack for training; `python3 verify_recovery_public.py` needs only locally retained FinQA data and V2/V3 outputs |

The optional Rust adapter expects a compatible checkout at `../LLM-KG`.
From this repository, build it with:

```sh
cargo build --locked --manifest-path adapters/llm-kg/Cargo.toml --target-dir target
```

The root lockfile and Rust source are pinned by historical manifests.
Local-only result files mentioned in historical notes are not part of the public checkout.
