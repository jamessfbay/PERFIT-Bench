"""Pinned offline Orange Belgium campaign loader; no outcome analysis."""

import csv
import hashlib
import io
import math
from pathlib import Path
import re


SHA256 = '1a4cc47345ffae2fdeb46de6dbeeba918d4a7ded02e98b8b7c2f3e3ae5c9740e'
_PATH = Path(__file__).resolve().parent / "data" / "orange-retention.csv"
_ROW_COUNT = 11896
_TREATED_COUNT = 9010
_HEADER = (tuple(f"PC{i}" for i in range(1, 161))
           + tuple(f"FACTOR{i}" for i in range(1, 19)) + ("y", "t"))
_FACTOR = re.compile(r"V[0-9]+")


def load() -> list[tuple[tuple[float | str, ...], int, int]]:
    """Return (features, assigned treatment, churn) in source order.

    Features contain 160 finite floats followed by 18 unchanged V-digit
    labels (V followed by one or more ASCII digits). Validate the exact
    header, binary labels, pinned bytes, and campaign counts before returning.
    Missing files raise FileNotFoundError; invalid data raises ValueError.
    """
    raw = _PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("retention: SHA256 mismatch")
    rows = []
    treated = 0
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
        if tuple(next(reader, ())) != _HEADER:
            raise ValueError("retention: unexpected CSV header")
        for row in reader:
            if len(row) != len(_HEADER):
                raise ValueError("retention: incorrect row width")
            try:
                pcs = tuple(float(value) for value in row[:160])
            except ValueError:
                raise ValueError("retention: invalid numeric feature") from None
            if not all(math.isfinite(value) for value in pcs):
                raise ValueError("retention: nonfinite numeric feature")
            factors = tuple(row[160:178])
            if not all(_FACTOR.fullmatch(value) for value in factors):
                raise ValueError("retention: invalid factor label")
            if row[178] not in ("0", "1") or row[179] not in ("0", "1"):
                raise ValueError("retention: invalid binary label")
            y, t = int(row[178]), int(row[179])
            rows.append((pcs + factors, t, y))
            treated += t
    except (UnicodeError, csv.Error):
        raise ValueError("retention: invalid CSV encoding or syntax") from None
    if len(rows) != _ROW_COUNT:
        raise ValueError("retention: incorrect row count")
    if treated != _TREATED_COUNT:
        raise ValueError("retention: incorrect treated count")
    return rows
