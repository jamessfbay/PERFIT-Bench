"""Build a content-pinned, fully observed calendar routing benchmark."""
import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

import bike_data


def epoch(day):
    # Logical replay time, not a statement about when UCI published the records.
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def build():
    data = bike_data.load()
    rows = data["train"] + data["validation"] + data["test"]
    records, excluded = [], []
    for day, items in groupby(rows, key=lambda r: r[2]):
        items = list(items)
        if [int(r[0]["hour"]) for r in items] != list(range(24)):
            excluded.append(day)
            continue
        cal = date.fromisoformat(day)
        context = {k: items[0][0][k] for k in ("workingday", "weekday", "month")}
        if not all(all(x[k] == v for k, v in context.items()) for x, _, _ in items):
            raise ValueError("inconsistent calendar")
        context["quarter"] = str((cal.month - 1) // 3 + 1)
        records.append(dict(case="bike:" + day, observed_at=epoch(day),
                            settled_at=epoch(day) + 86399, context=context,
                            source=sha256(f"{bike_data.SHA256}:{day}".encode()).hexdigest(),
                            rewards=[y for _, y, _ in items], production_authorized=False))
    return dict(schema="full-feedback/v1", domain="uci-bike-hour", source=bike_data.SHA256,
                excluded=excluded, time_basis="historical_proxy", production_authorized=False,
                windows=[epoch(d) for d in ("2012-01-01", "2012-05-01", "2012-09-01", "2013-01-01")],
                records=records)


def encode(panel):
    return json.dumps(panel, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    panel = build()
    raw = encode(panel)
    if args.output.exists():
        if args.output.read_bytes() != raw:
            parser.error("refusing to overwrite a different panel")
    else:
        with args.output.open("xb") as stream:
            stream.write(raw)
    print(json.dumps(dict(pin=sha256(raw).hexdigest(), cases=len(panel["records"]),
                          excluded=len(panel["excluded"]))))
