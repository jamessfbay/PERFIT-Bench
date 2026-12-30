# Full Git paths (development only)

Run `.venv/bin/python -I engineering_paths.py` with Python 3.11+ and DuckDB.
Send one JSON object on stdin; stdout is one JSON object. Errors return
`{"error":"..."}` and a nonzero exit. Both operations verify the three raw
SHA-256 pins via [transfer_swe.py](transfer_swe.py). No network, checkout,
repair execution, or dataset code execution occurs here.

## Prepare

`{"op":"prepare"}` returns `{tasks,frequency}`. Each task has
`{id,repo,language,base,question,split}`; base is the source `base_commit`.
The 200 pilot tasks in manifest order precede 64 holdout tasks in v2 order.
`frequency` maps `rust` and `ts` to basename counts. Each pilot issue votes
once per distinct language-matching basename, even across directories.

## Score

```json
{"op":"score","predictions":[{"id":"<holdout-id>","paths":{"explicit":[],"frequency":[],"lexical":[],"structure":[],"hybrid":[]}}]}
```

Submit any nonempty subset of unique holdout IDs. Each arm takes zero to
five distinct repository-relative Git paths, including root files. Use
forward slashes without empty, `.` or `..` components. Matching is exact and
case-sensitive against `+++ b/` paths ending in `.rs` (rust) or `.ts`/`.tsx`
(ts). The scorer does not check Git tree membership.

Output is `{submission,rows}`. Submission is lowercase SHA-256 of
`json.dumps(predictions,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()`.
Rows follow submission order: `{id,group,hits,scorable}`. Group equals repo;
hits maps each arm above in order to 1 for any match, otherwise 0. An issue
without matching-language labels has `scorable:false` and all zeros.

Test: `.venv/bin/python -I -B -m unittest discover -s . -p test_engineering_paths.py -v`.
