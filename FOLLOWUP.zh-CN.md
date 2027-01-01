# Financial report evidence retrieval and product launch matching

## Financial reports, candidates and evaluation limits

Download [public test questions from FinQA's authors](https://github.com/czyssrs/FinQA/blob/0f16e2867befa6840783e58be38c9efb9229d742/dataset/test.json). Models may have seen this public benchmark. Retrieval runs locally without model calls. Each input contains one report page. Withhold answers, preranked candidates and gold labels. A hit requires all annotated evidence in the top five, even when annotations exceed five. This checks neither calculations nor business conclusions.

Development compared three mixtures. Merging both paths scored 603/883, preserving legacy full-text ordering 537/883 and filling only for table rows with text matches 603/883. Freeze the last variant and scorer before public testing. Default search stayed unchanged with no automatic promotion.

| Group | Questions | Raw rows | Previous headers | New |
|---|---:|---:|---:|---:|
| Development | 883 | 397 | 497 | 603 |
| Public test | 1147 | 514 | 681 | 770 |
| Test tables | 706 | 255 | 405 | 484 |
| Test mixed | 158 | 21 | 37 | 52 |
| Test text | 283 | 238 | 239 | 234 |
| Excluding matching development pages or questions | 1145 | 514 | 680 | 769 |
| Issuer codes absent from development | 104 | See case report | 72 | 75 |

PERFITRSI counted 113 fixes and 24 regressions. Errors fell from 466 to 377 (19.10%), short of halving. The new version is optional for read-only retrieval. Preserve NOX thresholds. Text lost five net hits and unseen issuers are scarce. Seek external validation. Once public test failures inform analysis, retire this batch from blind testing.

## Numeric reranking at equal display budget

Use the frozen ReportIndex as baseline. Retain its top five, add matches at depth 12, deduplicate, stably prioritize numeric content and truncate to the original count. Display budgets match but the extra query leaves latency gains unverified. Use only for numeric questions and verify original sources separately.

Development improved from 665/883 to 666/883 after correcting downweighted share counts resembling years. Freeze code and data digests before stress testing [FinQA train.json](https://github.com/czyssrs/FinQA/blob/0f16e2867befa6840783e58be38c9efb9229d742/dataset/train.json). Exclude 28 of 6,251 questions matching development or public test filenames, normalized pages or normalized questions. This same-dataset training split lacks issuer isolation and independent blinding. Measure full top-five evidence coverage only.

| Dataset | Baseline | Numeric | Fixed | Regressed |
|---|---:|---:|---:|---:|
| Development 883 | 603 | 666 | 67 | 4 |
| Stress 6,223 | 4,137 | 4,458 | 394 | 73 |
| Tables 3,901 | 2,623 | 2,919 | 296 | 0 |
| Mixed 868 | 353 | 352 | 54 | 55 |
| Text 1,454 | 1,161 | 1,187 | 44 | 18 |

Stress coverage rose from 66.48% to 71.64%, up 5.16 percentage points. Both versions missed 1,692 cases. Mixed questions showed no net improvement. Numbers can displace units, definitions or qualifiers. Gold-based groups support retrospective analysis only. Keep defaults and test annotation retention on a fresh issuer holdout.

Download pinned train.json to data/finqa-train.json and reproduce development below first. Run with Rust 1.98 and Python. Preserve the existing results/numeric-v1.lock.json. Case details stay local.

```bash
.venv/bin/python numeric_reports.py dev
.venv/bin/python numeric_reports.py stress
.venv/bin/python verify_numeric.py
```

## Table preamble substitution remains disabled

After comparing positions on development, replace only text at rank five when candidates contain a table data row and lack its preamble. The FinQA page adapter uses the last paragraph before the table and skips a blank final paragraph. It may not describe the table. Retrieval receives only page IDs, table relationships and frozen order, excluding answers and gold labels.

| Group | Questions | Numeric | Substitution | Fixed | Regressed |
|---|---:|---:|---:|---:|---:|
| Development | 883 | 666 | 674 | 9 | 1 |
| Stress | 6,223 | 4,458 | 4,508 | 71 | 21 |
| Tables | 3,901 | 2,919 | 2,919 | 0 | 0 |
| Mixed | 868 | 352 | 415 | 71 | 8 |
| Text | 1,454 | 1,187 | 1,174 | 0 | 13 |
| Issuers outside development and public test | 210 | 158 | 157 | 0 | 1 |

This reuses the training stress set. The overlapping final row identifies 18 issuers by question ID prefix. Rank five changed on 1,939 questions. Mixed coverage rose from 40.55% to 47.81%, but text declined and other issuers lost one hit. Never route live queries by gold type.

A retrospective offline screen requires net overall gains and data without net regression in every required group. NOX remains unchanged and production approval is separate. Result `hold`. See before, after, numeric and context in local results/context-stress.json.

Reproduce numeric-dev and numeric-stress first. The context-v1.lock.json file pins code, data and both candidate lists. Freeze only once after development for a new experiment.

```bash
.venv/bin/python -m unittest test_context
.venv/bin/python context_reports.py dev
.venv/bin/python context_reports.py stress
.venv/bin/python check_context.py
# Optional: exit 2 when a group regresses or is missing.
.venv/bin/python check_context.py --require-pass
```

## Commercial opportunities require identity checks before interpreting site status

Match [Haxzie launches v2](https://www.kaggle.com/datasets/haxzie/producthunt-2023-launches) to [RightAIChoice probes](https://www.kaggle.com/datasets/rightaichoice/product-hunt-graveyard-2026) offline only. Download from https://www.kaggle.com/api/v1/datasets/download/haxzie/producthunt-2023-launches?datasetVersionNumber=2 and see launches.py for the digest. BI matches launch ID, slug, normalized name and creation or featured month. Ignore snapshot likes and comments. Never merge ambiguous identities automatically.

Of 76,525 rows, 645 duplicate keys left 75,880 IDs. Excluding 443 probes from 2025 left 1,848 of 2,291, with 1,203 matches, 567 missing launches, 49 identity conflicts and 29 month conflicts. Matches included 745 reachable, 281 failed, 121 unknown, 7 parked and 49 redirected sites. These labels cannot establish profitability, willingness to pay or closure. Popularity and unmatched records introduce selection bias. This batch component made no customer database writes.

## Verification

Use the existing Python environment, built sibling PERFITRSI, Rust 1.98 and pinned data in PERFIT-Bench. For a new independent experiment run dev then `compare_reports.py freeze` once. Preserve existing freezes. Tests reproduce only the same version. Algorithm changes require a new experiment version.

```bash
cargo +1.98.0-aarch64-apple-darwin build --locked --offline
.venv/bin/python compare_reports.py dev
.venv/bin/python compare_reports.py test
.venv/bin/python launches.py
.venv/bin/python verify_followup.py
```

[Development](results/report-dev.json) · [Code digests](results/report-v1.lock.json) · [Test and regression cases](results/report-test.json) · [Launch matching](results/launch-match.json)
