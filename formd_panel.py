"""Historical issuer holdouts. Keep all outcomes and CIKs inside the reviewer."""
from bisect import bisect_left
import csv
from datetime import date, timedelta
import gzip
from hashlib import sha256
import io
import math

YEARS = (2016, 2017, 2018)
DEV = (2023, 2024, 2025)


def bucket(value):
    try:
        x = float(value)
    except ValueError:
        return "?"
    if not math.isfinite(x) or x < 0:
        return "?"
    return str(bisect_left([0, 1, 5, 10, 25, 50, 100, 1000, 10000, 100000, 1000000, 10000000], x))


def features(row):
    duration = (row["more_than_one_year"] or "?") + "/" + (row["total_offering_indefinite"] or "?")
    sold, remaining, investors = [bucket(row[k]) for k in (
        "total_amount_sold", "total_remaining", "total_number_already_invested")]
    industry = row["industry_group"] or "missing"
    return [industry, duration, sold, remaining, investors, row["entity_type"], row["first_sale_yet_to_occur"],
            row["investment_fund_type"], row["has_non_accredited_investors"],
            duration + "/" + remaining, sold + "/" + investors, industry + "/" + duration]


def build(base, reader, years):
    base.require(years in (YEARS, DEV), "undeclared cohort")
    seen, ids, cases = set(), set(), {}
    last = ""
    for row in reader:
        day, serial, issuer, form = (row[k] for k in ("filing_date", "accession_number", "cik", "form_type"))
        base.require(day >= last and serial and serial not in ids and form in ("D","D/A"), "invalid filing")
        last = day
        ids.add(serial)
        if not issuer.isdecimal() or int(issuer) <= 0:
            continue
        issuer = int(issuer)
        if form == "D/A":
            sample = cases.get(issuer)
            if sample and sample[2] < day <= sample[3]:
                sample[-1] = 1
            continue
        if issuer in seen:
            continue
        seen.add(issuer)
        year = int(day[:4])
        if not years[0]-4 <= year <= years[-1]:
            continue
        key = sha256(f"formd-v1/{issuer}".encode()).hexdigest()
        test = int(key[0],16) < 8
        when = date.fromisoformat(day)
        if test:
            start = date(year,1,1)
            group = (when-start).days // 7
            if year not in years or group >= base.WEEKS:
                continue
            close = start + timedelta(days=group*7+6)
        else:
            pair = base.cohort(when, False)
            if not pair or year == years[-1]:
                continue
            group, end = pair
            # Match the query horizon exactly. The last week still settles before
            # the next semester, so the expanding folds need no future labels.
            close = end - timedelta(weeks=(end-when).days//7)
        mature = close + timedelta(days=base.HORIZON)
        base.require(mature <= base.COMPLETE, "immature")
        cases[issuer] = [test, group, close.isoformat(), mature.isoformat(), key, features(row), 0]
    base.require(last >= base.COMPLETE.isoformat(), "short archive")
    return sorted(cases.values(), key=lambda r:(r[2],r[4]))


def load(base, years):
    with gzip.open(io.BytesIO(base.verified(base.FILE)), "rt", encoding="utf-8-sig", newline="") as f:
        return build(base, csv.DictReader(f, strict=True), years)


def split(base, rows, year):
    base.require(year in YEARS + DEV, "unknown year")
    train, queries, seen = [], [], set()
    for test, group, close, mature, key, x, y in rows:
        base.require(key not in seen and date.fromisoformat(mature)-date.fromisoformat(close)
                     == timedelta(days=base.HORIZON) and y in (0,1) and len(x)==12, "invalid case")
        seen.add(key)
        if test and close[:4] == str(year):
            base.require(mature < f"{year+1}-01-01", "late outcome")
            queries.append((group,key,x,y))
        elif not test and 2*(year-4) <= group < 2*year:
            base.require(mature < f"{year}-01-01", "late training")
            train.append(dict(cohort=group,x=x,y=y))
    base.require(sorted(set(r["cohort"] for r in train)) == list(range(2*(year-4),2*year)), "semester gap")
    base.require(sorted(set(q[0] for q in queries)) == list(range(base.WEEKS)), "week gap")
    return train, queries
