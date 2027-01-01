"""Offline repair of a masked D/A predecessor. Never rank or export issuer names."""
from collections import defaultdict, deque, Counter
import csv
from datetime import date
import gzip
import hashlib
import io
from itertools import groupby
from typing import NamedTuple

# Use only attributes present on both filings. Exclude accession references, CIK,
# URLs and filing-specific administrative identifiers from the feature masks.
FIELDS = ("date_of_first_sale", "securities_types", "federal_exemptions",
          "industry_group", "total_offering_amount", "minimum_investment",
          "investment_fund_type", "entity_name", "jurisdiction_of_inc",
          "year_of_inc", "issuer_zip", "entity_type")
LIMIT = 64
FIRST = 2011
LAST = 2018


class Example(NamedTuple):
    issuer: str
    case: str
    day: date
    choices: tuple
    masks: tuple
    target: str | None


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def encode(row):
    return tuple(row[f].strip().casefold() for f in FIELDS)


def mask(a, b):
    return sum(1 << i for i, (x,y) in enumerate(zip(a,b,strict=True))
               if x == y and x not in ("", "0", "unknown", "n/a", "none", "indefinite"))


def features(query, candidate, age, original):
    if type(age) is not int or age < 1 or type(original) is not bool:
        raise ValueError("invalid chronology")
    return (mask(query, candidate) | (int(original)<<12) |
            (int(335<=age<=395)<<13) | (int(275<=age<=455)<<14))


def build(rows):
    """First eligible amendment per primary CIK. Eligibility is independent of the target."""
    latest = defaultdict(lambda: deque(maxlen=LIMIT))
    selected, filings = set(), set()
    last = date.min
    for key, block in groupby(rows, lambda r: r["filing_date"]):
        day = date.fromisoformat(key)
        if day.year > LAST:
            break
        if day <= last:
            raise ValueError("unordered archive")
        last = day
        # All filings on the query date are unavailable, even with smaller IDs.
        pending = []
        for row in sorted(block,key=lambda r:r["accession_number"]):
            identity = row["accession_number"]
            if not identity or identity in filings or row["form_type"] not in ("D", "D/A"):
                raise ValueError("filing identity")
            filings.add(identity)
            if not row["cik"].isdecimal() or int(row["cik"]) == 0:
                continue
            cik = int(row["cik"])
            if cik in selected:
                continue
            prior = latest[cik]
            x = encode(row)
            if day.year >= FIRST and row["form_type"] == "D/A" and len(prior) >= 2:
                selected.add(cik)
                options = tuple(reversed(prior))
                del latest[cik]
                yield Example(fingerprint(str(cik)), fingerprint(identity), day,
                              tuple(fingerprint(doc) for doc,_,_,_ in options),
                              tuple(features(x,old,(day-when).days,original)
                                    for _,old,when,original in options),
                              fingerprint(row["previous_accession_number"]) if day.year<=2015 else None)
            else:
                pending.append((cik, (identity, x, day, row["form_type"]=="D")))
        for cik, filing in pending:
            if cik not in selected:
                latest[cik].append(filing)


def load(base):
    with gzip.open(io.BytesIO(base.verified(base.FILE)), "rt", encoding="utf-8-sig", newline="") as stream:
        yield from build(csv.DictReader(stream,strict=True))


def group(day):
    # Thirteen fixed bins per half year including any residual closing days.
    month = 1 if day.month <= 6 else 7
    index = min(12, (day-date(day.year,month,1)).days//14)
    return f"{day.year}-{month:02}-{index:02}"


def inventory(cases):
    ids, seen, result = set(), set(), defaultdict(Counter)
    for r in cases:
        if (r.issuer in ids or r.case in seen or r.case in r.choices or
                len(set(r.choices)) != len(r.choices) or seen.intersection(r.choices)
                or not 2 <= len(r.masks) == len(r.choices) <= LIMIT or not FIRST <= r.day.year <= LAST):
            raise ValueError("issuer or filing overlap")
        ids.add(r.issuer)
        seen.update((r.case,*r.choices))
        result[group(r.day)[:7]][group(r.day)] += 1
    return {p: dict(cases=sum(g.values()),groups=len(g),smallest=min(g.values())) for p,g in result.items()}
