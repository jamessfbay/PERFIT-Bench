# Hotel development cohort audit

**Reject both triples for an unseen three-generation claim.** All 14,102 target
lines and 12,520 distinct sources were already in BOOKING_TRIAL. There are
1,582 excess copies within target cohorts and zero shared lines or sources
between distinct targets. A source is the pinned loader's exact row digest.
Neither identity establishes guest independence.

Run offline from PERFIT-Bench with the existing development archive.

```sh
/opt/homebrew/bin/python3 -B -m unittest -v hotel_cohort_audit
/opt/homebrew/bin/python3 -B hotel_cohort_audit.py
/opt/homebrew/bin/python3 -B hotel_cohort_audit.py --require-unseen
```

The last command requires three distinct, ordered, eligible months per
panel. It checks both identities against other targets, every non-target
role and prior development use. Missing evidence, invalid schedules or
immature feedback also block the claim. Treat any nonzero exit as a stop
before grading. Both panels fail here (exit 1). The pinned loader parses
the archive and computes digests. The audit immediately projects metadata,
uses the pinned splitter and never scores cases or creates holdouts.

## Schedules and counts

Both properties use the same windows. Diagnosis and practice are in 2016.
Counts are lines / distinct sources / excess copies.

| Panel | Diagnosis | Practice | Target | City Hotel | Resort Hotel |
|---|---|---|---|---:|---:|
| old | Mar–Apr | May–Jun | 2016-10 | 1490 / 1295 / 195 | 881 / 815 / 66 |
| old | Jun–Jul | Aug–Sep | 2017-01 | 2043 / 1721 / 322 | 1274 / 1142 / 132 |
| old | Aug–Sep | Nov–Dec | 2017-04 | 1280 / 1143 / 137 | 586 / 574 / 12 |
| extra | Apr–May | Jun–Jul | 2017-02 | 1737 / 1416 / 321 | 1146 / 1010 / 136 |
| extra | Jun–Jul | Aug–Sep | 2017-05 | 1536 / 1373 / 163 | 683 / 653 / 30 |
| extra | Aug–Sep | Nov–Dec | 2017-06 | 892 / 844 / 48 | 554 / 534 / 20 |

Old totals 7,554 / 6,690 / 864. Extra totals 6,548 / 5,830 / 718.
Old excludes its three targets and takes the last four eligible months.
Extra excludes all six, fixes practice and takes the last two eligible
months before practice for diagnosis. Each fit applies its own four-month
lag and panel exclusions. The 60 training sets settled at least 23 days
before their queries. All 48 feedback batches settled at least 28 days
before target month start.

JSON intersections count [shared lines, shared distinct sources] over
unions, counting each identity once per role. In `pairs`, read the first
role against the left case and the second against the right. Every target
has zero overlap with training, diagnosis and practice in either panel,
including later rounds. The panels share 36,136 / 30,457 training identities,
10,079 / 9,000 diagnostic and 10,624 / 9,110 practice. Round two practice
becomes round three diagnosis in both panels (4,669 / 4,087).

## Eligibility and exposure

The ten `booking_months.PERIODS` from September 2016 through June 2017
match the published BOOKING_TRIAL training and query counts (23,096 queries).
September, November and December 2016 and March 2017 were unselected
(8,994 lines). Only March appears in neither panel in any role.
**Zero months are fresh.** CTOLoopRust's BOOKING_TRIAL, BOOKING_PROPERTY,
PORTFOLIO_TRIAL, UPDATE_TRIAL and EDITOR_TRIAL cover all ten. SYNTHESIS_TRIAL
uses September, January and May. The JSON lists known study coverage by
month from published protocols, without replaying studies or inferring
external custody.

The tests check literal schedules mirrored from CTOLoopRust/tools.
These SHA-256 hashes identify the read-only sources at review time.

- `hotel_transfer.py` — `dd3e2c689b857ca4afcfa73b19d46d101739dc2bd2bc9393c456dd4fa209495e`
- `route_panel.py` — `bf565607ca3348983108e5dd5755fb8bb6d9aa3b76fa8b6e62fdcb74530e2b1e`
