# FinQA: matched retrieval and evaluation throughput

**Verdict: HOLD. The 100x quality-adjusted throughput target was not met.**
This is an offline benchmark of report-local retrieval and evaluation, not
a measure of answer accuracy, real decision quality or end-to-end live service speed.

## Protocol

- The existing FinQA loader pins file digests and excludes normalized questions,
  files and pages overlapping dev or test from training. There are 6,223 train
  rows before dropping invalid supervision, 190,635 training pairs and 883
  dev questions used to check Python/Rust top-five ranking parity.
- The frozen candidate is a 48-tree gradient boosted classifier. Only the
  training script accesses labels during learning. The Rust CLI accepts a
  question and ID/text/header passages, not a correct answer. It produces up
  to five evidence IDs. Features include numeric vs date tokens, within-page
  term frequencies, phrase matches, header overlap and neighboring matches.
- The test set contains 1,147 questions. It has been used for earlier experiments;
  this is not a new blind holdout. Only **three** questions have issuers absent
  from training. Do not extrapolate issuer transfer.
- External reference: rank-bm25 0.2.2 BM25Okapi, case-folded alphanumeric
  tokens and headers, default parameters, one in-memory corpus per question.
  Internal reference: the existing Rust numeric_report Release example.
  Both see the same questions and pages. Neither the implementations nor
  the language runtimes are identical. No commercial system was measured.
- No cross-query index reuse. The learned output is truncated per question
  to the reference's actual returned length: 5,694 IDs against numeric,
  5,735 against BM25. A complete hit requires every annotated ID.
- One warm-up then six rotated full-batch runs, reporting median elapsed time.
  Retrieval starts from in-memory requests, includes Rust subprocess startup,
  model loading and JSON transport where applicable, and ends at parsed rankings.
  The broader replay adds prediction assembly, SQLite submit and audit,
  and PERFITRSI error-target cross-checks. It measures idempotent resubmissions
  after warm-up, not first-write latency. Dataset loading, training, freeze,
  CLAW, KEE, online model calls, approvals and external actions are excluded.
- Effective throughput = complete hits / batch seconds. The speed target
  requires the effective ratio to reach 100 AND all original quality gates to pass.
  Scores never grant authority. The protected hybrid is a **post-hoc diagnostic**:
  preserve every original numeric text ID, fill other slots from the learned
  ranks then the original list. Both retrievals are timed.

## Results on one local ARM64 machine

| Reference | Candidate | Complete, reference to candidate | Fixed / lost | Retrieval only, ms | Offline path, ms | Effective offline ratio |
|---|---|---:|---:|---:|---:|---:|
| Numeric | Learned | 821 to 939 | 165 / 47 | 612 to 97 | 662 to 145 | 5.23x |
| BM25 | Learned | 674 to 941 | 301 / 34 | 475 to 97 | 524 to 157 | 4.66x |
| Numeric | Protected | 821 to 860 | 54 / 15 | not timed separately | 662 to 753 | 0.92x |
| BM25 | Protected | 674 to 860 | 213 / 27 | not timed separately | 524 to 756 | 0.88x |

| Slice vs numeric | Questions | Numeric | Learned | Protected |
|---|---:|---:|---:|---:|
| Table | 706 | 526 | 666 | 556 |
| Table and text | 158 | 52 | 51 | 61 |
| Text | 283 | 243 | 222 | 243 |

The learned ranker has 7.20x and 6.81x effective **retrieval-only** throughput
against numeric and BM25. In the broader replay, judging and RSI alone took
about 45 ms per batch. At 939 complete cases and the observed numeric
reference rate, 100x would require the entire batch to finish in about 7.6 ms.
Speeding up retrieval alone therefore cannot reach the requested target.
Prioritize a single-pass context-aware reranker and profile the verification
path without weakening checks. Revalidate on disjoint issuers before release.

## Reproduce

These are optional local experiments, not requirements for the public CLI.
Use the existing SHA-pinned FinQA splits under data/, sibling LLM-KG and
PERFITRSI checkouts, Python 3.13 and Rust 1.98. Run from PERFIT-Bench:

```sh
python3.13 -m venv .perfit/rank-env
.perfit/rank-env/bin/python -m pip install -r requirements-rank.txt
cargo +1.98.0 build --release --locked --manifest-path ../LLM-KG/Cargo.toml --bin kg-rank --example numeric_report
cargo +1.98.0 build --release --locked --manifest-path ../PERFITRSI/Cargo.toml --bin rsi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
.perfit/rank-env/bin/python rank_trial.py train results/my-run
# Set PIN to the digest printed by the training command.
.perfit/rank-env/bin/python rank_trial.py replay results/my-run "$PIN"
.perfit/rank-env/bin/python system_trial.py results/my-run "$PIN"
```

Use a new output directory for each run. The digest pins local binaries and
may vary between builds. The model, freeze, SQLite ledgers and report.json
stay under the output directory. system.json includes raw timing samples,
receipts, RSI binary fingerprint and medians. The post-hoc replay uses temporary
ledgers. Local frozen digest: 5033b6be422234ec271eb087d23bd513f14f94a25680d24b4939d1b603a89cf9.
