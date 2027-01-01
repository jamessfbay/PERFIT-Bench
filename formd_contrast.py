"""Enrich the frozen linkage panel without changing the original selector."""
import csv
import gzip
import io

FIELDS = ("total_amount_sold", "total_number_already_invested", "total_remaining",
          "sales_commissions_usd", "gross_proceeds_used_usd", "num_related_persons",
          "securities_other_desc", "issuer_city", "revenue_range", "aggregate_nav_range")


def positive(value):
    return value.isascii() and value.isdecimal() and int(value)>0


def extra(query, option):
    bits = 0
    for i,(x,y) in enumerate(zip(query,option,strict=True)):
        if x == y and (positive(x) if i<6 else x not in ("", "unknown", "n/a", "none", "indefinite")):
            bits |= 1<<i
    for i in (0,1):
        if positive(query[i]) and positive(option[i]) and int(query[i]) >= int(option[i]):
            bits |= 1<<(10+i)
    return bits<<15


def enrich(history, source, records):
    needed = {key for r in records for key in (r.case,*r.choices)}
    attributes = {}
    with gzip.open(io.BytesIO(history.verified(history.FILE)), "rt", encoding="utf-8-sig",newline="") as stream:
        for row in csv.DictReader(stream,strict=True):
            if row["filing_date"] >= "2019-01-01":
                break
            key = source.fingerprint(row["accession_number"])
            if key in needed:
                if key in attributes:
                    raise ValueError("duplicate reference")
                attributes[key] = tuple(row[k].strip().casefold() for k in FIELDS)
    if attributes.keys()!=needed:
        raise ValueError("missing filing")
    for r in records:
        yield r._replace(masks=tuple(m | extra(attributes[r.case],attributes[k])
                                     for k,m in zip(r.choices,r.masks,strict=True)))
