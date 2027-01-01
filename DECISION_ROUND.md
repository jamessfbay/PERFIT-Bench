# Choose a ranking per business problem

This is an offline regression, not a deployment or a new prospective trial.
For each problem, BI sees validation summaries only. Keep the incumbent unless
there are at least 300 rows and 10 positives, precision gain is at least one
percentage point, the paired 95% lower bound is at least -1 point, AP rises
and Brier loss does not increase. Freeze the decision digest before scoring
the test labels. CTOLoopRust's independent Python checker recomputes both
arms' metrics on both splits. PERFITRSI calculates missed opportunities and
LLM-KEE proposes follow-up checks. Neither can promote the selected ranker.

| Historical test | Slots | Incumbent hits | Challenger hits | Validation choice |
| --- | ---: | ---: | ---: | --- |
| Shopping | 472 | 142 | 133 | Incumbent: uncertain precision gain |
| Bank | 823 | 567.72 | 567.56 | Incumbent: small gain and worse calibration |
| Telecom | 63 | 46 | 55 | Challenger |
| Orange controls | 294 | 22 | 43 | Challenger |
| Total | 1652 | 777.72 | 798.56 | Selected: 807.72 |

Expected hits use uniform tie breaking. Precision across available slots is
47.08% for the incumbent, 48.34% for the challenger and 48.89% for routing.
This weights cases by capacity, not economic value. The same labels were
examined in a previous round. Three validation panels reuse baseline selection
data; Orange uses a 70/30 inner split of its training rows. Zero hindsight
regret on four known cohorts is not evidence of future optimality. Test the
frozen rule on new cohorts before promotion.

## Reproduce

Follow [the accuracy trial](ACCURACY_TRIAL.md) for pinned local datasets,
package versions and restrictions. Run from PERFIT-Bench with sibling
repositories. Override paths with --bi, --cto or --nox for alternate worktrees.

```sh
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -B decision_round.py
.venv/bin/python -B -m unittest test_route_panels test_decision_round
```

For the exact historical replay only, keep the four local aggregate receipts
pinned in decision_replay.py under results/{accuracy,retention,email,ads}.
The replay intentionally fails if these are missing or differ. Pass the
trusted routing digest printed by the first command. Reference run:

```sh
.venv/bin/python -B decision_replay.py ae7bdb172469d1492df85b2311fcf8d316d90cc2a441da6dabcfca97b38a3777
```

NOX invokes sibling LLM-MemShare, LLM-CLAW, LLM-KG and LLM-Runner offline
checks. Replay time and grants are fixtures, not evidence of current access.
Ten historical gate results matched: seven holds and three replication
requests. A risk ranking does not estimate the benefit of contacting someone.
Telecom still fails the stricter replication gate (lower bound zero). Founder
pilot tests use synthetic inputs and are excluded from these totals. The
NOX tools/operations README describes separate local batch reviews.

## Paired performance and overlap report

Run `.venv/bin/python -IB ../BI/scripts/decision_performance.py` from
PERFIT-Bench with the five existing aggregate receipts. It alternates the
reference and optimized paths in five warmup pairs and 50 measured pairs.
Every run must match the original complete decision digest. The report also
checks six fault scenarios on the original NOX batch. Use
`.venv/bin/python -IB ../BI/scripts/test_decision_performance.py` to verify
decision parity, per-run verification counts and research summaries.

Only the historical path indexes its own immutable test grants. Each
fixture is validated by the original policy. Invalid or revoked fixtures
abort index construction. Production and mutable callback checks retain the
original before-read and before-release policy. The receipt reader uses
the exact bytes and expected pin, keeps at most five bodies inside a single
replay and is discarded on return. This reduces strict parses from 16 to 5.
The local second run reduced median time from 4.93 to 3.01 ms and nearest-rank
p95 from 5.21 to 3.27 ms. This is offline Python timing on one host.

On the [Criteo research benchmark](ADS_TRIAL.md) each policy selected 279,552
records. Their intersection was 276,464, leaving only 3,088 exclusive to each
policy and 282,640 distinct records in total. The direct comparison interval
includes zero. Treat the two requests as related replication work. Do not add
their projected audiences or infer a superior policy, sales or profit.
The BI report keeps spend, retention, conversions and ranking hits separate.
All ten historical decisions were preserved.
