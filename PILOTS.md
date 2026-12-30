# Historical offline pilots

See the [seven-stage heuristic learning replay](HEURISTICS.zh-CN.md) for
per-phase metrics, the standalone acceptance check and historical business feedback.

For the separate 37-source catalog and follow-up BI, LLM-KG and PERFITRSI experiments, see [catalog evaluation](CATALOG.zh-CN.md).

These are local measurements, not production outcomes or a leaderboard.
Only the SEC arm invokes an existing NOX evaluator. No external actions,
model billing, KEE writes, strategy promotion or customer contact.

## SEC

The original 200-case NOX replay found evidence for 8 of the 15 historical
diagnostics under the incumbent parser. No new improvements in those 200.
The local NOX report ID is
`780bb635ba63cb4bf95504797c628a85bf316358fbd07159625e562ba2e8f73a`.

The second cohort uses 1,000 different issuers, one declared target Item
per packet. The target is not necessarily the only Item in the filing.
Selection uses a deterministic hash order with unique primary content,
full archives and no issuer or primary overlap with the 200. Five 200-case
batches ordered by acceptance time respect the NOX loader limit.
The fixed timestamp is a replay clock, not a historical freshness claim.
These are previously curated inputs, not an independent temporal holdout.

| Mechanism vs incumbent | Complete target receipts | New | Regressions by NOX checks |
|---|---:|---:|---:|
| Incumbent | 885 | n/a | n/a |
| Alternate primary | 885 | 0 | 0 |
| Item structure | 889 | 4 | 0 |
| Targeted exhibits | 885 | 0 | 0 |

All four gains were same-filing references (2.06 to 2.05, 5.06 to 2.01,
1.02 to 2.03, 2.06 to 8.01). Inspect anchors and supporting text in
`results/sec.json` (local only). The result is evidence coverage, not accuracy.
NOX deliberately evaluates stale evidence without a KG trace: all 1,000
baseline dispositions require review. No false-release rate can be inferred.
Prioritize independent labels on the remaining gaps, especially 5.08 and 5.01.

## Engineering

[MultiLang](https://huggingface.co/datasets/SWE-bench-Live/MultiLang):
171 Rust and 111 TS rows, 155 and 109 with required metadata. Selected
100 per language by deterministic hash, 98 repositories. Only 27 of 200
issue descriptions named a matching patch basename using a simple regex.
This is a localization diagnostic, not a repair score.

The inspected Remotion #5529 function was loaded at its base commit with
logging and truthy helpers stubbed. No dataset commands or reference fix
were used to produce the first candidate. The evaluator reads 13 literal
input/output pairs from the dataset test patch, not the full Bun test suite.

| Version | Local checks | Upstream cases |
|---|---:|---:|
| Original | 5/7 | 6/13 |
| First candidate | 7/7 | 8/13 |
| After seeing tests | 5/7 | 13/13 |

Two local checks incorrectly required exceptions at scale 1. Keep the pilot
out of future blind scoring. The remaining 199 tasks (`results/swe-split.json`, local only)
have not run through a full agent, container or independent CI evaluation.
Add a fresh case before claiming a 200-task blind comparison.

## Business

[UCI Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail):
541,909 lines, 397,884 positive non-cancelled lines with a customer ID.
Rank customers active in the prior 90 days, predict any new positive order
in each complete month April through November 2011. The 800 slots can
include repeat customers. No intervention or incremental revenue measured.

| Ranking | Hits / 800 | Expected hits averaging tied ranks |
|---|---:|---:|
| Most recent | 354 | 351.046 |
| Most orders | 701 | 698.413 |
| Most orders, then most recent | 694 | 694.743 |

[NYC City Record](https://data.cityofnewyork.us/d/dg92-zbpx) substituted
for SAM.gov because no API key was configured. Filter 1,392 historical notices
by title and deadline, take the first 20 of 26 eligible agency/PIN pairs.
Against 8,700 award notices, zero exact matches in the next 365 days.
Exploratory three-digit PIN suffix check found one possible match at day
306 and another outside the window at day 769. These are not verified
outcomes. No match does not mean no award. No live commercial trial.

## Reproduce from the workspace root

Requires the existing NOX archive, installed NOX dependencies, Node 24 and
Python 3.13. Use the retained local inputs; [sources.json](sources.json)
records public download URLs and SHA-256 hashes. Upstream URLs can change.
Reports and data are local and excluded from version control.

1. In PERFIT-Bench use `python3.13 -m venv .venv` and
   `.venv/bin/pip install -r requirements.txt` if needed.
2. In PERFIT-Bench run `.venv/bin/python freeze_sec.py`.
3. In NOX run `node --import tsx tools/sec-improvement/run.ts --manifest .nox_data/sec-evidence-replays/sec-8k-frozen-200-v1/manifest.json`
   then `node --import tsx ../PERFIT-Bench/sec.ts`.
4. In PERFIT-Bench run `.venv/bin/python business.py`, `.venv/bin/python swe.py`,
   `node repair.mjs`, then `.venv/bin/python verify.py`.
