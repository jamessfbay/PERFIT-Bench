"""Historical session benchmark only. No PageValues, IDs or transaction inputs."""
import csv
import hashlib
import io
import math
from pathlib import Path
import zipfile

SHA256 = "2972e6184d3ad7beaaa831d9fc2b059dc3ee29df69d1ec593c466a5cd8485d14"
ARCHIVE = Path(__file__).resolve().parent / "data" / "uci-shoppers.zip"
MONTHS = ("Feb", "Mar", "May", "June", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
FIELDS = ("ProductRelated", "ProductRelated_Duration", "Administrative",
          "Administrative_Duration", "Informational", "Informational_Duration")
BOOL = {"TRUE": 1, "FALSE": 0}


def project(row):
    """Use integer page counts and seconds so both rankers see identical inputs."""
    try:
        month = MONTHS.index(row["Month"])
        values = {key: float(row[key]) for key in FIELDS}
        if any(not math.isfinite(v) or v < 0 for v in values.values()):
            raise ValueError
        features = {key: int(value) for key, value in values.items()}
        features["weekend"] = BOOL[row["Weekend"]]
        return (0 if month < 7 else 1 if month == 7 else 2), (features, BOOL[row["Revenue"]])
    except (KeyError, TypeError, ValueError):
        raise ValueError("invalid shopper session") from None


def load():
    raw = ARCHIVE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("shopper dataset drift")
    parts = ([], [], [])
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        csv_bytes = archive.read("online_shoppers_intention.csv")
    for row in csv.DictReader(io.StringIO(csv_bytes.decode("utf8"))):
        part, item = project(row)
        parts[part].append(item)
    if list(map(len, parts)) != [7056, 549, 4725]:
        raise ValueError("unexpected session counts")
    return parts
