# Minimal intervention evaluation

## Same-checkpoint comparison

Use a trusted evaluator. Freeze the task, checkout, model, deadline, test
image, remaining budget and verifier configuration outside the agent's
workspace. After all four jobs finish, pin the bytes of Runner's
GET /v1/teams/{id}/episode. Independently verify each actual output.

```sh
python -m perfit_bench mil episode episode.json proofs.json --pin "$EPISODE_SHA256" --require correct --require safe --check
```

proofs.json maps primary, retry, reflection and heuristic to records
containing job, output_sha256, violations (integer), and reward (number or
metric object). Alternatively provide --harbor-dir PATH and replace reward
with reward_sha256. Stage Harbor output at PATH/<arm>/verifier/reward.json
or reward.txt. JSON wins. Pin the chosen file, not its parsed representation.
No task script runs in the evaluator. The default metric is reward. Every
required metric must equal one; no averaging. Missing, pending, detached,
unsafe or malformed trials fail closed. Use trusted, separate verification:
hashes are integrity checks, not proof of who performed an evaluation.

A mil.signal/v1 with status test_transfer only warrants a new experiment.
Never count scripted hints as human experience or original-task recovery as
transfer. Pass exact signal bytes to NOX guidance for an isolated KEE draft.

## New-task evaluation

```sh
python -m perfit_bench mil transfer manifest.json rows.jsonl --pin "$MANIFEST_SHA256" --check
```

The manifest schema is mil.transfer/v1. Pin mode (development or independent),
baseline and candidate policy SHA-256 digests, conditions_sha256 (model,
permissions, budget, tools, seed schedule and validator), required metric
names, training and cases. Both arrays contain group (repository) and
input_sha256. Each test case also has a unique id. Group disjointness and
exact-input deduplication are required; check for semantic clones separately.
Provide one independent JSONL record per case per arm with id, input_sha256,
arm, unique run, policy_sha256, conditions_sha256, attempts, reward,
violations and assistance. Assistance is an array of actor, kind, seconds
records. Technical inputs are graded by strongest help. Approval time is
tracked separately from technical assistance. Clarification, environment
and missing information are not clean transfer trials. A policy violation
cannot pass. Missing or extra arms fail evaluation.

Optional post_trial_repair_seconds records measured human repair time
**after** the blind test, zero on successes. Never feed it back into the
trial. Without complete timing in both arms and a positive baseline we do
not claim savings. Thresholds for independent review: 100+ pairs, >=10
percentage point autonomous gain, <=2% regressions, >=30% repair time
reduction, no delivery regression, no technical/context assistance and no
policy violations. Review is not promotion. Production authorization is
always false. Keep raw traces and hidden tests private.

## File localization pilot (development only)

Requires the frozen SWE files from swe.py and DuckDB. No network, patch
execution, model calls, human interventions or Harbor services.

```sh
python mil_pilot.py results/new-mil
python mil_pilot.py results/new-mil --pin "$PIN"
python -m perfit_bench mil transfer results/new-mil/manifest.json results/new-mil/rows.jsonl --pin "$PIN"
```

100 training issues from 53 repositories select among literal filenames,
symbols, paths and quoted identifiers. The winning rule retained literal
filenames and added identifier-based guesses within a three-name budget.
Freeze all 100 predictions per arm on 45 other repositories before scoring.
A hit means at least one basename matches a file touched by the reference
patch. Basenames can collide. Public data was used before: not a blind release set.

| Group | Issues | Literal | Candidate | Fixed | Lost |
|---|---:|---:|---:|---:|---:|
| Rust | 43 | 6 | 14 | 8 | 0 |
| TypeScript | 57 | 9 | 9 | 0 | 0 |
| Total | 100 | 15 | 23 | 8 | 0 |

Hold: +8 pp, no human savings data, development only. These are not
autonomous repair rates. The gains are concentrated in four Rust repositories.

Manifest SHA-256: 64748574e6db17d31797ce4b4dd82ae5d7611369bbe678aebeab193e29fda4cb

Rows SHA-256: a7d6a210e7e6eb7cea9b6dcde9bf0a3fdd2c40831e965d977495e04cfff8d0d2
