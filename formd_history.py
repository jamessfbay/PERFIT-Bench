"""Dated, issuer-separated SEC Form D study. No raw records are exported."""
import argparse
from collections import Counter
import csv
from datetime import date, timedelta
import gzip
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile

REVISION = "4c185803226e8adb1891935e8fa452e1a6d06357"
URL = f"https://huggingface.co/datasets/weio-ops/sec-form-d/resolve/{REVISION}/data/offerings.csv.gz"
SHA = "b41e49d0dd3ef0bfa34286c9c31023bae132e1bf2e1c8d5766a14850d1b3cff6"
FILE = Path(__file__).parent / "data/disclosure/offerings.csv.gz"
YEARS = (2023, 2024, 2025)
HORIZON = 90
WEEKS = 39  # All outcomes must settle before a successor can use feedback.
COMPLETE = date(2026, 12, 23)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified(path):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size == 52229700, "archive size")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SHA, "snapshot drift")
    return raw


def acquire():
    if FILE.exists():
        verified(FILE)
        return
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=FILE.parent) as tmp:
        dest = Path(tmp) / "download"
        subprocess.run(["curl", "-q", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
                        "--retry", "2", "--max-filesize", "53000000", "--max-time", "300",
                        "-o", str(dest), URL], check=True, timeout=950, env={"PATH": os.defpath})
        verified(dest)
        try:
            FILE.hardlink_to(dest)
        except FileExistsError:
            verified(FILE)


def cohort(day, test):
    if test:
        start = date(day.year, 1, 1)
        index = (day - start).days // 7
        if day.year not in YEARS or index >= WEEKS:
            return None
        return index, start + timedelta(days=index * 7 + 6)
    start = date(day.year, 1 if day.month <= 6 else 7, 1)
    if (day - start).days >= 84:
        return None
    return 2 * day.year + (day.month > 6), start + timedelta(days=83)


def build(reader):
    # Keep the first original notice per primary CIK in the pinned history.
    # The event is another D/A by the issuer, not necessarily for this offering.
    seen, ids, samples, counts = set(), set(), {}, Counter()
    last = ""
    for row in reader:
        counts["rows"] += 1
        day, serial, issuer, form = (row[k] for k in ("filing_date", "accession_number", "cik", "form_type"))
        require(day >= last and serial and serial not in ids, "unsorted date or duplicate accession")
        last = day
        ids.add(serial)
        if not issuer.isdecimal() or int(issuer) <= 0:
            counts["invalid_issuer"] += 1
            continue
        issuer = int(issuer)
        if form == "D/A":
            if issuer in samples:
                sample = samples[issuer]
                if sample[2] < day <= sample[3]:
                    sample[-1] = 1
            continue
        require(form == "D", "unexpected form")
        if issuer in seen:
            continue
        seen.add(issuer)
        if not "2019" <= day[:4] <= "2025":
            continue
        key = hashlib.sha256(f"formd-v1/{issuer}".encode()).hexdigest()
        test = int(key[0], 16) < 8
        group = cohort(date.fromisoformat(day), test)
        if group is None:
            continue
        bucket, close = group
        mature = close + timedelta(days=HORIZON)
        require(mature <= COMPLETE, "unsettled outcome")
        features = [row["industry_group"] or "missing",
                    (row["more_than_one_year"] or "?") + "/" + (row["total_offering_indefinite"] or "?")]
        samples[issuer] = [test, bucket, close.isoformat(), mature.isoformat(), key, features, 0]
    require(last >= COMPLETE.isoformat(), "incomplete history")
    counts["unique_original_issuers"] = len(seen)
    counts["sampled"] = len(samples)
    return sorted(samples.values(), key=lambda r: (r[2], r[4])), dict(counts)


def load():
    with gzip.open(io.BytesIO(verified(FILE)), "rt", encoding="utf-8-sig", newline="") as f:
        return build(csv.DictReader(f, strict=True))


def split(rows, year):
    require(year in YEARS, "invalid round")
    history, queries, seen = [], [], set()
    for test, group, close, end, key, x, y in rows:
        require(key not in seen and date.fromisoformat(end) - date.fromisoformat(close)
                == timedelta(days=HORIZON) and y in (0, 1), "invalid or repeated case")
        seen.add(key)
        if test and close[:4] == str(year):
            require(end < f"{year + 1}-01-01", "late test feedback")
            queries.append((group, key, x, y))
        elif not test and 2 * (year - 4) <= group < 2 * year:
            require(end < f"{year}-01-01", "late training label")
            history.append(dict(cohort=group, x=x, y=y))
    require({q[0] for q in queries} == set(range(WEEKS)), "incomplete test weeks")
    require([q[0] for q in queries] == sorted(q[0] for q in queries), "unordered weeks")
    require({h["cohort"] for h in history} == set(range(2*(year-4), 2*year)), "incomplete semesters")
    return history, queries


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--offline", action="store_true")
    if not p.parse_args().offline:
        acquire()
    verified(FILE)
    print("Verified Weio SEC Form D offerings", SHA)
