"""Inventory only. No outcomes, substitutions or unblinding on the command line."""
import csv
from datetime import date, timedelta
import gzip
from hashlib import sha256
import io
import json

import formd_history as base

YEARS = (2020, 2021, 2022)
STARTS = (0, 26)
WIDTH = 13


def digest(value):
    return sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def partition(day, cik):
    year = day.year
    week = (day-date(year, 1, 1)).days//7
    key = sha256(f"formd-v1/{int(cik)}".encode()).hexdigest()
    if year in YEARS and int(key[0], 16)<8 and any(start<=week<start+WIDTH for start in STARTS):
        return year, week, key
    return None


def inventory(records):
    seen, groups, prev = set(), {}, ""
    for row in records:
        if row["form_type"] != "D":
            continue
        day, raw = row["filing_date"], row["cik"]
        base.require(day>=prev, "filing order")
        prev = day
        if not raw.isdecimal() or int(raw)<=0 or int(raw) in seen:
            continue
        seen.add(int(raw))
        chosen = partition(date.fromisoformat(day), raw)
        if chosen:
            year, week, key = chosen
            groups.setdefault((year,week),[]).append(key)
    return groups


def summarize(groups):
    panels, used, previous = [], set(), date.min
    for year in YEARS:
        for start in STARTS:
            begin = date(year,1,1)+timedelta(weeks=start)
            close = begin+timedelta(days=7*WIDTH-1)
            settle = close+timedelta(days=base.HORIZON)
            base.require(previous<begin and settle<=base.COMPLETE, "settlement overlap")
            weeks = [sorted(groups.get((year,i),[])) for i in range(start,start+WIDTH)]
            ids = [key for week in weeks for key in week]
            base.require(min(map(len,weeks))>=5 and len(ids)>=100,"support")
            base.require(len(set(ids))==len(ids) and used.isdisjoint(ids),"issuer reuse")
            used.update(ids)
            panels.append(dict(year=year, stage="primary" if start==0 else "replication",
                               start=begin.isoformat(),close=close.isoformat(),settled=settle.isoformat(),
                               weeks=WIDTH,smallest_week=min(map(len,weeks)),issuers=len(ids),issuer_order=digest(ids)))
            previous = settle
    return dict(archive=base.SHA, source=base.URL, historical=True, panels=panels, issuers=len(used),
                outcome_scoring=False, production_authorized=False, l5_verified=False)


def load():
    with gzip.open(io.BytesIO(base.verified(base.FILE)),"rt",encoding="utf-8-sig",newline="") as f:
        return summarize(inventory(csv.DictReader(f,strict=True)))


if __name__=="__main__":
    print(json.dumps(load(),sort_keys=True,indent=2))
