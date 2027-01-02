# Hillstrom Arm A

`hillstrom_ab.py` runs **Arm A only (LLM + RSI + HL)**. The LLM-designed
proposal rule is fixed in code. Three RSI feedback rounds select the HL
policy for a single frozen holdout evaluation. Both run and replay compute
the shortlist from early practice outcomes. Neither needs model weights,
a runner, captured model scores, the A/B archive or a network connection.
There is no on-demand model option.

## Run and replay locally

From PERFIT-Bench, use Python 3.14.3 with the pinned local
`data/hillstrom.csv` and sibling `../BI/services/api/app/email_uplift.py`.
The script uses the standard library and the existing local trial code.
The focused tests and full panel run are separate commands.

```sh
/opt/homebrew/bin/python3 -B -m unittest hillstrom_ab_tests test_email_trial test_hillstrom_data
/opt/homebrew/bin/python3 -B hillstrom_ab.py --run
```

Each run creates a fresh ignored `target/hillstrom-a.*` directory. Keep
the receipts local. Save the first line (directory) and the SHA-256 after
`sealed` on the last line separately. Use those two values with
`--replay` and `--seal`. This command verified the local Arm A run below.

```sh
/opt/homebrew/bin/python3 -B hillstrom_ab.py --replay target/hillstrom-a.lotgzk4z --seal f7c642b7021074ce663066ca4364d25e70e051ac1e135d2b299442d38b1e44a6
```

Replay requires the same Python version, sources and pinned data. It checks
the manifest seal, recomputes splits, plans, decisions, predictions and
grades, and compares receipt bytes. It validates the original timing record
and reports the new elapsed time separately. The seal detects changes given
a trusted digest. It cannot independently attest timing or execution order.

## Arm A protocol

The pinned 64,000-row [Hillstrom trial](EMAIL_TRIAL.md) uses
`hillstrom_data.load` and unchanged `email_trial.partition`. The training
set stays fixed at 37,358. Split validation by the parity of
`email_trial.digest(["hillstrom-practice-v1", features])` as a hex integer.
Even gives early practice (6,650), odd gives late practice (6,576).
The original holdout has 13,416 people in 11,118 observable profiles.
Use `../BI/services/api/app/email_uplift.py` via `email_trial.select` with
feature-only prediction rows and original source indices for ties. Each
group fills floor(n/10) slots (665, 657 and 1,341 respectively).

Start at response smoothing 200 with factor 3. In each of three rounds,
generate response IDs 0–2 then uplift IDs 3–5 at smoothing
`s // factor`, `s + 1` and `s * factor`. The center offset excludes the
incumbent. Rank the six challengers separately by early absolute incremental
spend and conversion per slot from `email_trial.measure`. Each rank is one
plus the number strictly better. Take the two lowest rank sums, breaking
ties by lower ID.

Freeze the plan on disk before measuring late spend for the incumbent and
the two picks. Maximize late spend, keeping the incumbent on ties, then
preferring lower ID. Carry the winner into the next round. Increase the
factor by one after strict improvement and decrease it by one otherwise,
bounded to 2–5. Reusing practice rows makes these comparisons dependent.

Freeze the final original-index action map before grading the holdout.
For selected rows use `(n/k) * email_trial.contrast(row, action, "spend")`,
assuming randomized assignment with probability 1/3 per arm. Other rows
contribute zero. Average over all n people for incremental spend per slot.
Center each person's contribution on the overall mean, then sum within
each identical five-feature profile. With
G profiles and cluster sums S, use `SE = sqrt(G/(G−1) * sum(S²)) / n`
and mean ± 1.96 SE. Profiles approximate dependence without customer IDs.
Intervals condition on frozen policies and omit search uncertainty, prior
test reuse, multiple comparisons and drift. Rare purchases limit precision.

## Local verification

The full run and sealed replay reproduced historical A exactly. After
checking both manifests, we compared split indices by digest, all three A
plans (including early metrics and ranks), late spend, decisions, the
holdout grade and **all 1,341 original-index email choices**. The historical
receipts record practice metrics and shortlists, with individual actions
available for the holdout. The A-only `predictions.json` SHA-256 is
`c7452e91b4947ead0b138d0f274bba814cc71a2d788f6fd6baa55b64dc94205d`.
The old file also contained B, so the comparison used A's complete map.

| Round | Factor | Shortlist in order | Late winner |
| --- | ---: | --- | --- |
| 1 | 3 | uplift 66, 201 | response 200 |
| 2 | 2 | uplift 100, 201 | response 200 |
| 3 | 2 | uplift 100, 201 | response 200 |

A allocated 1,204 men's emails and 137 women's emails. Estimated incremental
spend per slot versus no email was **$2.512215** with an approximate
95% profile-clustered interval of **[−$0.216734, $5.241163]**. The interval
includes zero. The holdout was previously used. This offline result gives
zero acceptance credit and authorizes no sends or production use.

The run made 18 early, 9 late and 1 final scorer calls, with 45 practice
metric calls. It took 6.667 s locally and replay took 6.046 s.

## Historical A/B comparison (archived)

The original `hillstrom-ab-v1` evidence remains local in
`target/hillstrom-ab.i7zwuvv9/` under manifest seal
`06fdf035983ecaabd2839180db97bc7ba7e8167eb9b89bacc86bfbbccaab7f3c`.
Its manifest covers the protocol, source and input hashes, split digests,
stdin, raw stdout, rotations, plans, late decisions, predictions, results
and timings. The current CLI accepts only `hillstrom-a-v1` runs.

**Both arms kept response smoothing 200 throughout.** Their shortlists had
zero overlap in each round. On the previously used test set they chose the
same 1,341 people and the same email for every slot (1,204 men's and 137
women's). There were zero A-only, B-only or switched actions and 12,075
people received neither recommendation.

| Frozen policy comparison | Incremental spend per allocated slot | Approximate 95% profile-clustered interval |
| --- | ---: | ---: |
| A vs no email | $2.512215 | [−$0.216734, $5.241163] |
| B vs no email | $2.512215 | [−$0.216734, $5.241163] |
| Paired B minus A | $0 | [$0, $0] |

Every paired contribution cancels by construction. This gives no evidence
of general equivalence between shortlist methods. Both absolute intervals
include zero. This is exploratory offline evidence only, with zero acceptance
credit, no sends, no realized revenue and no production authorization.

The original experiment used the same proposal rule and feedback schedule
for both arms. Each inherited its own late winner. B alone used local
Qwen3-1.7B Q8_0 with only the rank pairs and fixed instructions. It rotated
A–F six ways, restored original IDs and took the two largest mean raw
letter logits. No generated text or customer data entered the prompt.
The experiment froze both plans together before each late evaluation and
both original-index action maps together before holdout grading. The paired
estimate subtracted A from B within each row before clustering.

| Round | Factor | A picks in order | B picks in order | Both late winners |
| --- | ---: | --- | --- | --- |
| 1 | 3 | uplift 66, 201 | response 600, 66 | response 200 |
| 2 | 2 | uplift 100, 201 | response 400, 100 | response 200 |
| 3 | 2 | uplift 100, 201 | response 400, 100 | response 200 |

In each round estimated incremental spend per late slot was $1.397443 for
the incumbent, $0.249315 for both A picks and $1.058082 and $1.397443 for
B's picks. Reusing practice rows and menus makes these comparisons dependent.

Each arm ran 18 early, 9 late and 1 final scorer calls including repeats
(1,046,024 training row visits, 192,300 predictions, 19,224 allocations).
Each made 45 practice metric calls over 298,584 row visits and graded 13,416
holdout rows. Early, late and final scoring totaled 10.700 s for A and
14.898 s for B. A shortlisting took 0.000034 s. B shortlisting took
141.095 s **including** 123.017 s in three runner processes and 18.043 s in
pre/post SHA-256 checks. B used 18 prompts, 18 decodes and 108 logits.
A used zero. The run took 168.976 s and replay took 11.077 s. These are
single local wall times. OpenMP warned about temporary-file sizing on each
invocation. All three exited successfully with width 2048, IDs 32–37 and
six finite six-logit rows each.
