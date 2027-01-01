# Five rounds of heuristic evolution with V2 as control

**Stopped at 5/5.** All five shadow candidates remain on HOLD. No further runs are scheduled. V2 remains intact and production is unauthorized. Only supplemental retrieval routing evolved. Models, approval criteria, gap thresholds and commercial rankings stayed fixed.

## Scope

Reuse the [V2 evaluation](HEURISTICS.zh-CN.md) and Numeric evidence IDs on 883 development questions and 6,223 previously used stress questions. This is a replay. A hit covers every annotated evidence ID and says nothing about answer accuracy. Allow one extra passage per question. Counts measure neither model fees nor time.

Search one conditional override per round, newest first, using question and document structure without issuer IDs or gold labels. NOX proposes keeping the result or adding a table preamble, total, term match or adjacent row. Compare 2,810 condition/action combinations per round for 14,050 comparisons, including repeats. Require at least 16 training matches. Maximize 35 × net hits gained − change in additions, subject to round losses, group regressions and budget. Skip nonpositive gains. Allow savings of at least 25 passages without losses. PERFITRSI checks development pairs. KEE records versions without promotion.

Refit V2 and all five generations separately in each of five issuer-disjoint folds. Report out-of-fold results without using them for selection. Access stress questions only after freezing all generations. A separate Python process reuses the verifier for V2, candidate references and budget, requiring no group regression or increase in total additions versus V2. It shares matching code and permissions.

## Round comparison

| Version | Development fit /883 | Five issuer folds /883 | Stress hits /6,223 | Coverage | Extra passages | Fixed / lost vs V2 |
|---|---:|---:|---:|---:|---:|---:|
| V2 | 717 | 711 | 4885 | 78.50% | 4003 | Baseline |
| 1 | 717 | 712 | 4878 | 78.39% | 3762 | 0 / 7 |
| 2 | 717 | 710 | 4867 | 78.21% | 3551 | 0 / 18 |
| 3 | 720 | 707 | 4872 | 78.29% | 4147 | 7 / 20 |
| 4 | 720 | 703 | 4846 | 77.87% | 3633 | 1 / 40 |
| 5 | 720 | 702 | 4844 | 77.84% | 3488 | 1 / 42 |

## New rules

1. Skip extra retrieval for change questions with a table header hit. Saved 241 passages and lost 7 questions versus V2.
2. For averages on tables of at most 8 rows, add the total row if present. Lost another 11 questions versus round 1.
3. For change questions with two row hits, add a term match. Fixed 7, lost 2 and added 596 passages versus round 2.
4. Skip retrieval when an unselected preamble and two data hits coexist. Partially overrode round 3, saving 514 passages but losing 26 questions, the largest single-round regression.
5. Add the total row for total questions mentioning units. Fixed 1 and lost 3 versus round 4.

Compared with V2, table-only hits fell from 3,251 to 3,226, mixed from 447 to 431 and text stayed at 1,187. The overlapping other-issuer subset rose from 164 to 165. Saving 515 additions (12.87%) cost 41 net hits (0.66 percentage points). The 1 missing-source case remains. V2 itself lacks production acceptance.

Training savings may not transfer. Require out-of-fold performance for inheritance and reserve fresh issuers for a blind test. This run did not use stress results for selection or retuning.

## Local records

`evolve_five.py` runs exactly five rounds and refuses an existing `results/five-rounds/`. See V2 for dependencies. Files `generation-1.json` through `generation-5.json` contain candidates and parents, `freeze.json` the manifest, `predictions.json` candidate IDs and `comparison.json` the comparison. Digest `6b13b531e519d4ca80f172d66b02b7ed649369774ad025bb190a352843fdbda0`. Raw data and local results stay outside Git.
