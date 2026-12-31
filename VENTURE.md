# Public company and product snapshots

Use Python 3.11+ and curl. The standalone reader does not require a database,
Kaggle account, credentials, or the other projects.

```sh
python3 -I -B venture_data.py
python3 -I -B venture_data.py --offline
python3 -I -B venture_data.py --refresh
python3 -I -B -m unittest discover -s . -p test_venture_data.py
```

The first command fetches missing ZIPs into the ignored `data/venture/`
directory. Offline mode verifies existing bytes without network access.
Refresh checks the public metadata even for cache hits. It never replaces
files, silently updates a version or launches a background task. A changed
publisher reference, version, update time, license string, archive digest,
CSV member, size, digest or row count stops the affected source. Review a
new snapshot separately, including field semantics and usage rights. Keep
the previous cache for reproducibility and freeze a new study before scoring.

[Registry](venture-sources.json) records Kaggle's metadata and the exact input
bytes used locally. License strings describe the publisher's listing. They do
not establish upstream rights, suitability for commercial redistribution,
or historical availability. Do not distribute the cached rows with a report.

| Kaggle listing | Version and listed license | Raw rows | Cohort and two features | Outcome comparison |
|---|---|---:|---|---|
| [yanmaksi / Crunchbase extract](https://www.kaggle.com/datasets/yanmaksi/big-startup-secsees-fail-dataset-from-crunchbase) | 1, CDLA Sharing 1.0 | 66,368 | founding year, first category and country | acquired or IPO vs closed |
| [manishkc06 / Startup Success Prediction](https://www.kaggle.com/datasets/manishkc06/startup-success-prediction) | 1, CC0 | 923 | founding year, category and state | acquired vs closed |
| [joebeachcapital / Startups](https://www.kaggle.com/datasets/joebeachcapital/startups) | 1, CC BY-SA 4.0 | 688 | YC year, first category and session | Exited vs Dead, from the field spelled `Satus` |
| [rightaichoice / Product Hunt Graveyard 2026](https://www.kaggle.com/datasets/rightaichoice/product-hunt-graveyard-2026) | 3, CC BY 4.0 | 2,291 | launch cohort month, AI flag and calendar month | alive vs dead |

The reader folds identical projected rows per source using permalink, object
ID, company name or product slug, respectively. Conflicting projected values
exclude the entity. A company name is a weak identifier. Distinct keys do
not prove unique real-world companies. Cohorts with missing dates are excluded.
Operating, unknown, redirected and parked cases have no binary outcome. They
remain in the coverage denominator for eligible queries. No cross-site joins,
founder details, funding history, votes or event timestamps enter the worker.

To replay aggregate results in the sibling workspace run
`bash scripts/check-venture.sh --offline` from CTOLoopRust. The sampling,
metrics and limitations are in its `docs/VENTURE_STUDY.md`.

## Dated filings

`python3 -I -B formd_history.py` downloads and checks the public Weio
[Form D offerings snapshot](https://huggingface.co/datasets/weio-ops/sec-form-d/tree/4c185803226e8adb1891935e8fa452e1a6d06357)
(CC BY 4.0 per publisher). Use `--offline` to check cached bytes only.
The downstream study derives a 90-day D/A workload label from SEC filing
dates, with separate issuer partitions. No personal data or raw filing rows
are included in the report. See CTOLoopRust `docs/DISCLOSURE_TRIAL.md` for
selection, exclusions and reproduction. The earlier exit and product
snapshot studies remain separate.
