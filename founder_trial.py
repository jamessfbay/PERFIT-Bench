"""Replay a repeat-purchase screen, not startup success or net renewals."""
import argparse
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path

from email_trial import ROOT, component, digest
import founder_data

# At week t + 6, even a Sunday purchase in week t has 30 days of follow-up.
LAG = 6


def replay(cohorts, gate):
    if len(cohorts) <= LAG:
        raise ValueError("no mature pair")
    start = date.fromisoformat(cohorts[0][0])
    bounds = []
    for i, (week, size, repeat) in enumerate(cohorts):
        if date.fromisoformat(week) != start + timedelta(weeks=i):
            raise ValueError("incomplete weekly sequence")
        bounds.append(gate.repeat_interval(repeat, size))
    rows = []
    for i, (week, size, repeat) in enumerate(cohorts[:-LAG]):
        target, n, hits = cohorts[i + LAG]
        if not size or not n:
            continue
        lower, upper = bounds[i]
        rows.append(dict(week=week, target=target, size=size, repeat=repeat,
                         lower=lower, upper=upper, point=repeat * 4 >= size,
                         conservative=lower >= .25, target_size=n, target_repeat=hits,
                         observed=hits * 4 >= n))
    if not rows:
        raise ValueError("no populated pairs")

    def count(key):
        return dict(flagged=sum(r[key] for r in rows),
                    confirmed=sum(r[key] and r["observed"] for r in rows),
                    false_flags=sum(r[key] and not r["observed"] for r in rows),
                    missed=sum(not r[key] and r["observed"] for r in rows))

    return dict(customers=sum(x[1] for x in cohorts), repeats=sum(x[2] for x in cohorts),
                pairs=len(rows), positives=sum(r["observed"] for r in rows),
                skipped=len(cohorts)-LAG-len(rows), point=count("point"),
                conservative=count("conservative"), observations=rows,
                metric="positive_invoice_repeat_30d", commercial_validation=False,
                production_authorized=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nox", type=Path, default=ROOT.parent / "NOX")
    gate = component(parser.parse_args().nox / "tools/operations/founder_gate.py")
    body = replay(founder_data.load(), gate)
    body["dataset"] = founder_data.SHA256
    body["versions"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in map(Path, (__file__, founder_data.__file__, gate.__file__))}
    receipt = digest(body)
    path = ROOT / "results/founder" / (receipt + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(dict(receipt=receipt, body=body), sort_keys=True, indent=2, allow_nan=False)
    if not path.exists():
        with path.open("x") as stream:
            stream.write(raw)
    elif path.read_text() != raw:
        raise ValueError("report drift")
    print(path)
    print({k: v for k, v in body.items() if k not in ("observations", "versions")})


if __name__ == "__main__":
    main()
