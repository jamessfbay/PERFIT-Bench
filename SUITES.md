# Frozen evaluation suites

Use the original three-file CLI for local diagnostics. Use a suite for an offline
submission process where **a separate evaluator** controls labels, the baseline,
the number of trials, the evidence cap and what information is returned.
This is a local protocol, not a hosted benchmark, statistical certification,
or a sandbox. All outcomes are advisory.

## Run the shipping example

From the repository root in a POSIX shell, with Python 3.10+ and SQLite support:

```sh
dir=$(mktemp -d)
demo=examples/decisions
pin=$(python3 -m perfit_bench suite freeze "$dir/private.sqlite" \
  "$demo/cases.jsonl" "$demo/baseline.jsonl" --tasks "$demo/tasks.jsonl" \
  --max-extra 1 --trials 2)
python3 -m perfit_bench suite export "$dir/private.sqlite" --pin "$pin" > "$dir/public.jsonl"
```

Only the following command represents the submitting side. Run your own system
in a different environment with just the exported inputs for actual evaluations.
This deterministic toy agent illustrates the wire format, not a shipping policy.

```sh
python3 examples/decisions/agent.py < "$dir/public.jsonl" > "$dir/run.jsonl"
```

Back on the evaluator's machine:

```sh
python3 -m perfit_bench suite submit "$dir/private.sqlite" "$dir/run.jsonl" --pin "$pin" --check
python3 -m perfit_bench suite submit "$dir/private.sqlite" "$demo/wrong-action.jsonl" --pin "$pin"
python3 -m perfit_bench suite audit "$dir/private.sqlite" 1 --pin "$pin"
python3 -m perfit_bench suite audit "$dir/private.sqlite" 2 --pin "$pin"
```

Both submissions retrieve every required item. Trial 1 raises grounded decisions
from 1/2 to 2/2 (`needs_blind_review`). Trial 2 chooses the wrong action on
shipment-1 and stays at 1/2 (`hold`). The outer review status is authoritative;
the nested evidence report grades retrieval only. Neither trial authorizes deployment.

## Contract

Use [the existing JSONL contract](README.md#evaluate-your-own-runs) for
retrieval alone. Omit `--tasks` and submit `id` and `ranked` only. The
unlabelled export contains `id`, `available`, `initial` and `max_extra`.
Provide your own public queries and corpus keyed by these IDs.

For decision evaluation, include [one trusted task per case](examples/decisions/tasks.jsonl):

- `id` joins to exactly one case. `query` is the public question.
- `documents` maps every available evidence ID to a text string.
- `actions` lists the allowed output codes. `expected` is a single private
  reference action. Both baseline and candidate add an `action` to each ranking.
- Only query, documents and actions are added to the public export. Required
  evidence, groups, expected action and baseline are withheld. Curators must
  still check that public materials, ordering and IDs do not disclose labels.

A grounded decision requires **both** the correct action and all required IDs.
A candidate must improve grounded decisions without losing any, make no wrong
action selections, and retain every prior complete retrieval. Equal evidence
coverage is sufficient when grounded decisions improve. Invalid source labels,
group regression, higher total additional evidence or any per-case overrun
also block advancement. The cap defaults to one additional ID, applies to
both runs, and cannot be changed after freezing. Unknown actions, unknown
IDs and malformed rosters are input errors, not evaluation results.

## Operational boundaries

- Freeze creates a new private database exclusively and prints a digest. Keep
  that pin separately. Keep the database, journal files, audit output, original
  cases, tasks and baseline under reviewer-only filesystem permissions. Never
  accept a database or executable from a submitter. The query side exchanges
  JSONL only. The CLI itself does not enforce two user accounts.
- The evaluator checks the frozen specification and scoring source fingerprint.
  Preserve that code version for later audits. A change requires a new suite.
  A pin is not a signature. A database owner can restore an old database and
  reset trial history; external immutable storage is needed for stronger trust.
- SQLite serializes admission. By default one distinct valid prediction set
  is allowed. Input order and JSON formatting do not consume additional trials.
  A valid held submission counts. Invalid submissions do not. The budget is
  per database, not per agent. A new database is not a new blind dataset.
- Return only the submission receipt to the candidate, not evaluator logs or
  audit output. It contains status, trial number, canonical prediction and
  review digests and no case-level results. `audit` replays stored predictions,
  checks the receipt digest and exposes detailed results to the evaluator.
  Keep a separate receipt copy to compare with subsequent audits.
- With `submit --check`, a held candidate exits 1. Invalid input, pin mismatch
  or exhausted quota exits 2. No model is called or retrained by the evaluator.

## Local parity check

With the V2 and V3 local artifacts retained, run
`python3 verify_recovery_public.py`. It freezes an evidence-only suite in
a temporary directory, submits four existing rankings and independently replays
each. It checks per-group totals, budget, repaired cases and losses against
the historical reports. This is a regression check on reused data, not a blind
test of agent decisions.
