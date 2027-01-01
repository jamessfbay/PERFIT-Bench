# V3 candidate expansion and supplemental retrieval budgets

**HOLD.** V2 remains in place. The five-generation search stopped and live policies stayed unchanged. Measure coverage of all annotated FinQA IDs on the supplied page only. Answers, decisions and commercial results are outside scope. The 6,223 training-split stress questions were used previously. Initial numeric retrieval returns up to five items.

## Method

- LLM-KG's kg-recovery reads batches of questions, text before and after tables, tables and initial IDs. It rejects extra fields and derives numeric, term, year, total and position features for remaining nonempty rows and paragraphs on that page only.
- Fit sparse logistic regression for missing evidence relevance on 883 development questions. Retrain per issuer fold across five folds and reconstruct V2 out-of-fold controls with the original NOX controller and PERFITRSI. Budget each fold separately. Scores express relative rank without probability calibration.
- Rerank one or two items. Keep initial numeric results and replace V2 additions. Allocate V2's total supplemental budget by batch score, capped at one or two per question. This offline allocation cannot enforce online per-request budgets.
- Incremental retrieval keeps V2 and adds one unselected item. The matched control takes the first remaining item in page order (preamble, following text, rows). Both retain all existing evidence. Zero losses follow from set inclusion. Longer contexts may still degrade answers.
- Replay after freezing development weights, code and binary digests. V2's verifier checks old data. PERFITRSI compares fixes and losses per question. Any losses, group regression, nonpositive gains, added cost or invalid references on out-of-fold development or stress block inheritance. Passing only qualifies for fresh blind testing.

## Measurements

| Method | Complete out of fold /883 | Complete stress /6223 | Coverage | Fixed / lost vs V2 | Added IDs |
|---|---:|---:|---:|---:|---:|
| V2 | 711 | 4885 | 78.50% | 0 / 0 | 4003 |
| Rerank up to one | 715 | 4953 | 79.59% | 189 / 121 | 4003 |
| Rerank up to two | 711 | 4934 | 79.29% | 196 / 147 | 4003 |
| V2 + page order | 719 | 4930 | 79.22% | 45 / 0 | 10226 |
| V2 + learned ranking | 748 | 5208 | 83.69% | 323 / 0 | 10226 |

| Stress group | V2 | Rerank one | Rerank two | Page order | Learned addition |
|---|---:|---:|---:|---:|---:|
| Table /3901 | 3251 | 3356 | 3340 | 3252 | 3508 |
| Mixed /868 | 447 | 410 | 407 | 475 | 512 |
| Text /1454 | 1187 | 1187 | 1187 | 1203 | 1188 |
| Other issuers /210 (overlap) | 164 | 170 | 169 | 164 | 178 |

Of V2's 1,338 failures, initial numeric retrieval missed one valid item in 932 cases and several in 405. Another 1 had an invalid reference. Learned additions fixed 284, 39 and 0 respectively. Of 1,015 remaining failures, reaching one tenth of the original errors (at most 133) requires 882 more net fixes. Passage counts do not measure tokens, latency or money.

Post hoc, rank questions by the frozen score of the first remaining candidate. Supplementing the top 10%, 25%, 50% and 100% added 622, 1555, 3111 and 6223 items and fixed 53, 124, 231 and 323 cases respectively. These fractions lack blind validation and cannot set production thresholds. Independently test text recall, complementary evidence pair ranking and predicted gains over V2.

## Reproduction

Use the [frozen V2 inputs and environment](HEURISTICS.zh-CN.md). Run from PERFIT-Bench with NODE pointing to Node 24 with tsx support. Create `results/recovery-v3` exclusively. For existing reports run only the last diagnostic. Repeat experiments in separate copies. Binary digests vary by build.

```sh
cargo +1.98.0 test --manifest-path ../LLM-KG/Cargo.toml --release --locked --bin kg-recovery
cargo +1.98.0 build --manifest-path ../LLM-KG/Cargo.toml --release --locked --bin kg-recovery
.venv/bin/python -m unittest test_context test_heuristics test_five test_recovery
.venv/bin/python recovery.py train
.venv/bin/python recovery.py replay <train-printed-digest>
.venv/bin/python recovery_budget.py
```

Freeze digest `a45c2f1c9823f66dca45cd4025377d62e86bd4f7a02bf3cecda6a4ef8bc08d90`. Local files are `freeze.json`, `predictions.json` and `comparison.json`. Evaluation and training share local permissions. No production signature or independent blind test was obtained.
