# SWE retrieval (development only)

Run `.venv/bin/python -I transfer_swe.py` from PERFIT-Bench with Python 3.11+
and DuckDB. Send one JSON object on stdin. The single stdout object is the
result, or `{"error":"..."}` with nonzero exit. Both operations verify raw
SHA-256 pins for the two local parquet files and `data/swe-200.json`.
No downloads or execution of dataset code.

## Prepare

`{"op":"prepare"}` returns `{train,holdout,files,files_by_id,pins}`.
Each task is `{id,group,question,language,repo}`: group equals repo, question
is the unmodified issue, and language is `rust` or `ts`. Treat IDs and groups
as opaque. Train follows the 200 pilot IDs in manifest order. Holdout contains
64 remaining eligible issues, excluding repeated IDs and exact statements.
Pins map local filenames to raw digests.

`files_by_id` maps every training ID to sorted unique paths (possibly empty)
from patch `+++ b/` headers matching Rust (`.rs`) or TypeScript (`.ts`, `.tsx`).
`files` maps each language to its sorted training union. For five-fold training,
use only the union from the other four folds' IDs in the same language.
Reserve the full union for holdout predictions. Neither map uses holdout labels.

## Grade

Send `{"op":"grade","split":"train","predictions":[...]}` or use `"holdout"`.
Supply exactly one prediction per split ID, in any order. Prediction shape:

```json
{"id":"example","paths":{"baseline":[],"lexical":[],"structure":[],"hybrid":[],"coverage":[]}}
```

Each arm accepts zero to five distinct nonempty basenames without slashes,
including names outside the vocabulary. Output is `{rows,submission,scorable}`.
Rows follow prediction order: `{id,group,hits}`, with the five arms above in
order. A hit is 1 for any exact matching basename, otherwise 0. Unscorable
issues have all zeros; scorable counts issues with language-matching labels.
Submission is lowercase SHA-256 of the predictions array encoded with Python
`json.dumps(..., sort_keys=True, separators=(',', ':'), ensure_ascii=True)`.

Test: `.venv/bin/python -I -B -m unittest discover -s . -p test_transfer_swe.py -v`.
