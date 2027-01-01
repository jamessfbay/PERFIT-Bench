# Seven-stage offline evaluation of heuristic learning

Read-only replay without production queues, customers or paid models. NOX authorization, approval, fact checks and completion criteria stayed fixed. The original policy remains active and the candidate is on **HOLD**. Local results/heuristics/ holds round one and results/heuristics-v2/ this version. Neither directory is in Git.

## Round two — prioritizing gaps and budgeting extra retrieval

Reuse round-one data for regression testing. Reduce unnecessary retrieval while preserving annotated evidence. Count extra returned passages only, excluding fees, runtime and tokens. Both rounds add at most one passage to at most five existing results.

| Stage | Result |
|---|---|
| 1 Detection | Split 883 questions into five issuer folds. Require training recall at least as high as the old rule, then maximize precision, recall and threshold in order. All folds selected 2. Out-of-fold precision 22.99% → 32.63%, recall 55.30% → 64.52% |
| 2 Retrieval | Keep original controls. Adaptive rules covered 684/883 with 522 additions, fixed preamble 682/883 with 589 |
| 3 Registration | Replaying two candidates created zero duplicate versions. KEE stores the new policy and threshold separately |
| 4 Pairing | Single-action hits remained 666, 682, 688, 677 and 697. Regroup by observable signals |
| 5 Combination | Full development 717/883 with 547 additions. Five issuer folds 711/883 with 520 additions (previously 693/883 with 698) |
| 6 Stress | Recompute signals and additions from original pages. Fixed 185 and lost 72 versus the prior version, gaining 113 with 1,194 fewer additions. HOLD |
| 7 Business feedback | Replayed 16 settled months with identical results. Rolling selection tied fixed frequency in 2011. No revenue gain established |

**Gap detection.** Add 1 each for 0, 1 or 5 data row hits, a ratio question, at least two missing keywords, and an available total row for a ratio question. The score flags gaps without estimating confidence or authorizing action. Across 6,223 questions, precision rose 27.57% → 35.95%, recall 57.45% → 63.51%, false positives fell 2,664 → 1,997 and misses 751 → 644. False positives remain high.

**Development budget.** Form six groups by total candidates, existing row count and preamble availability. Require at least two net fixes per group action, zero regressions and at most 50 additions per net fix. If PERFITRSI's first choice exceeds 90% of fixed adjacent-row additions on the training fold, enumerate remaining feasible combinations, maximizing fixes then minimizing cost. Always allow no addition. The 90% training budget cannot guarantee the same ratio on unseen batches.

| Gold group | Questions | Fixed adjacent | Round one | Round two |
|---|---:|---:|---:|---:|
| All | 6223 | 4702 | 4772 | 4885 |
| Table | 3901 | 3144 | 3136 | 3251 |
| Mixed | 868 | 371 | 449 | 447 |
| Text | 1454 | 1187 | 1187 | 1187 |
| Other issuers (overlap) | 210 | 165 | 165 | 164 |
| Additions | | 4814 | 5197 | 4003 |

**Acceptance.** Keep prior requirements and prohibit regressions in each slice, detection precision and recall. Mixed lost two hits and other issuers one. One invalid annotation remains. Never repair missing source IDs in gold data. Test questions requiring units and definitions on fresh data without hard-coding evaluation outcomes.

## Round one historical control

## Data and methods

- Start from frozen [FinQA](https://github.com/czyssrs/FinQA) Numeric candidates (up to five). Follow the [previous experiment](FOLLOWUP.zh-CN.md) to prepare raw dev/test/train, numeric-dev.json, numeric-stress.json and three locks. Development has 883 questions. The 6,223 deduplicated training questions were previously used. Score complete annotated ID coverage. Retrieval cannot see answers. No inference about numeric correctness, decisions or profit follows.
- A probe returns one more original page passage. It measures neither requests, tokens nor time. Append without displacement, guaranteeing zero regression against the initial five by inclusion. Old and new budgets differ. Candidates and fixed adjacent retrieval each allow one addition and record actual counts.
- Business validation replays historical [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) and [Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail) slices with pinned ZIP SHA-256 digests. No live intervention or causal inference.

### First-round results

| Stage | Implementation and evaluation | Conclusion |
|---|---|---|
| 1 Gap detection | LLM-KG kg-evidence-probe checks years, totals and preambles. TP 120, FP 402, TN 264, FN 97. Precision 22.99%, recall 55.30% | Advisory only, no veto |
| 2 Adaptive retrieval | NOX read-only controller prioritizes totals, preamble, missing year terms, then keeping results. Fixed preamble 682/883 with 589 additions, adaptive 684/883 with 522 | 67 fewer additions and 2 net hits gained |
| 3 Registration | KEE's kee-heuristics versions candidates and evaluations. Repeating both registrations created 0 extra versions. Unit tests cover stale parents, idempotency conflicts, withdrawal, invalid apply and tampering | Only experimental/evaluated/withdrawn. No production grants |
| 4 Paired replay | PERFITRSI error-target hit counts for keep, preamble, total, keyword and adjacent row were 666, 682, 688, 677 and 697 with 0, 589, 157, 822 and 657 additions | No policy halved errors or established causal business impact |
| 5 Combination | PERFITRSI scoped-route groups six retrieval states with zero development regression budget and lower-cost tie breaks. Full fit 707/883, five issuer hash folds 693/883 | Below fixed adjacent's 697 out of fold. Fit alone is unreliable |
| 6 Independent scoring | After freeze a separate Python process recomputes groups, extra IDs and gold coverage from source pages. Fixed 116 and lost 46 versus fixed adjacent | Tables lost 8 net hits, 383 extra passages and 1 invalid annotation. HOLD |
| 7 Business feedback | BI next_strategy uses equal-budget pairs from the latest six settled months and recency at cold start. Write 16 months to KEE with selection before settlement | Tied the strongest fixed baseline in 2011. No established business gain |

### Stage six groups

| Group | n | Original | Stage two rule | Fixed adjacent | Combined |
|---|---:|---:|---:|---:|---:|
| All | 6223 | 4458 | 4642 | 4702 | 4772 |
| Table | 3901 | 2919 | 2961 | 3144 | 3136 |
| Mixed | 868 | 352 | 494 | 371 | 449 |
| Text | 1454 | 1187 | 1187 | 1187 | 1187 |
| Other issuers (overlap) | 210 | 158 | 161 | 165 | 165 |
| Additions | | 0 | 3663 | 4814 | 5197 |

Reserve gold types for evaluation. Flag text_-1 for RE/2010/page_120.pdf-2 as missing a valid source ID and retain it in the denominator without correcting the annotation. The combination added 1,006 text passages without net gains. Test skipping wasteful retrieval on new development data. Require no slice regressions, better overall results than fixed adjacent, no extra cost over control and no label anomalies.

### Stage seven business feedback

Each April–November, allocate 100 monthly slots by positive orders in the previous 90 days. Count a new valid order that month as a hit. Fractional hits reflect expected values for ties at the cutoff. Enforce availability, reject incomplete pairs and conflicts, and avoid double counting months. Carry previous settled months into 2011. Customers can recur. Feedback covers all three historical rankings and assumes full outcomes, unlike online data limited to contacted users.

| Year | Recency | Frequency | Frequency then recency | Rolling learning |
|---|---:|---:|---:|---:|
| 2010 / 800 | 344.462 | 663.913 | 655.800 | 622.569 |
| 2011 / 800 | 351.046 | 698.413 | 694.743 | 698.413 |

## Reproduction

Use sibling LLM-KG, LLM-KEE, PERFITRSI, NOX and BI with Rust 1.98, NOX's installed tsx, Node 24 and the existing PERFIT-Bench Python environment. Run from PERFIT-Bench.

```sh
cargo +1.98.0 build --locked --manifest-path ../LLM-KG/Cargo.toml --bin kg-evidence-probe
cargo +1.98.0 build --locked --manifest-path ../LLM-KEE/Cargo.toml --bin kee-heuristics
cargo +1.98.0 build --locked --release --manifest-path ../PERFITRSI/Cargo.toml --bin rsi
.venv/bin/python -m unittest test_context test_heuristics
.venv/bin/python heuristics.py
```

Rerun selected stages with `.venv/bin/python heuristics.py 4 5 6`, keeping prerequisites. NODE may specify a Node 24 executable. BI can call next_strategy in services/api/app/strategy_feedback.py monthly with month, available, slots, hits and as_of. Results require review. No background scheduling.

- phase1.json through phase7.json report each stage. training.json stores development pairs. phase7.json records monthly selection, settlement and KEE version references.
- KEE locks individual records and writes versions atomically in results/heuristics-v2/.llm_kee/heuristics. Read with history. For withdraw provide current parent digest, new key, id and a 64-character hexadecimal reference. Prior evaluations cannot replay withdrawn candidates.
- phase6.json records manifest and predictions digests. Run `.venv/bin/python -I accept_heuristics.py results/heuristics/manifest-<M>.json <M> results/heuristics/predictions-<P>.json --require-pass` in a separate scoring process with digests M and P. Exit 2 means candidate rejection. Invalid inputs raise errors. Local binary hashes can differ across builds.
- This process-level check lacks production signing and permission isolation. Keep trusted manifests, fresh data and acceptance code under separate permissions. Passing permits only further independent validation.
