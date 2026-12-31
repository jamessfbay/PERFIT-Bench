"""Pinned public Kaggle inputs. No credentials, extraction or row-level exports."""
import argparse
import csv
from datetime import date, datetime
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data/venture"
REGISTRY = ROOT / "venture-sources.json"
SOURCES = json.loads(REGISTRY.read_bytes())
STATES = {
    "crunchbase": {"acquired": 1, "ipo": 1, "closed": 0, "operating": None},
    "startup": {"acquired": 1, "closed": 0},
    "yc": {"Exited": 1, "Dead": 0, "Operating": None},
    "ph": {"alive": 1, "dead": 0, "parked": None, "redirected_away": None, "unknown": None},
}


def digest(data):
    return sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def member(path, spec):
    require(not path.is_symlink() and path.stat().st_size <= 32_000_000, "unsafe archive")
    raw = path.read_bytes()
    require(digest(raw) == spec["sha256"], "unreviewed archive")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        matches = [m for m in archive.infolist() if m.filename == spec["member"]]
        require(len(matches) == 1 and matches[0].file_size == spec["bytes"] <= 64_000_000,
                "unexpected member or size")
        content = archive.read(matches[0])
    require(digest(content) == spec["csv_sha256"], "unreviewed CSV")
    return content


def download(url, path, limit):
    subprocess.run(["curl", "-q", "--proto", "=https", "--proto-redir", "=https",
                    "--max-redirs", "4", "--max-filesize", str(limit), "--max-time", "90",
                    "--retry", "2", "-fsSL", "--output", str(path), url],
                   check=True, capture_output=True, timeout=300)


def acquire(name, cache=CACHE, refresh=False, get=download):
    spec = SOURCES[name]
    slug = spec["slug"]
    require(re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", slug), "invalid source")
    cache.mkdir(parents=True, exist_ok=True)
    dest = cache / (name + ".zip")
    cached = dest.exists()
    if cached:
        member(dest, spec)
        if not refresh:
            return "cached"
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        meta, payload = Path(folder)/"meta", Path(folder)/"payload"
        api = "https://api.kaggle.com/v1/datasets/"
        get(api + "view/" + slug, meta, 1_000_000)
        current = json.loads(meta.read_bytes())
        for key, field in (("ref", "slug"), ("licenseName", "license"),
                           ("currentVersionNumber", "version"), ("lastUpdated", "updated")):
            require(current.get(key) == spec[field], f"{name}: review changed {key} before use")
        if cached:
            return "current"
        get(api + "download/" + slug, payload, 32_000_000)
        member(payload, spec)
        # Atomic no-clobber install, including concurrent runs.
        try:
            dest.hardlink_to(payload)
        except FileExistsError:
            member(dest, spec)
    return "downloaded"


def field(row, name):
    return row[name].strip().casefold() or "(missing)"


def project(name, row):
    # Never use final funding, milestones, aggregate votes, status or closure as features.
    if name == "ph":
        period = int(datetime.strptime(row["cohort"], "%Y-%m").strftime("%Y%m"))
        require(row["isAI"] in ("True", "False"), "bad AI flag")
        return row["slug"], period, [row["isAI"], str(period % 100)], row["verdict"]
    if name == "yc":
        return (row["Company"], int(row["Y Combinator Year"]),
                [field(row, "Categories").split(",")[0], field(row, "Y Combinator Session")],
                row["Satus"])
    if name == "startup":
        return (row["object_id"], datetime.strptime(row["founded_at"], "%m/%d/%Y").year,
                [field(row, "category_code"), field(row, "state_code")], row["status"])
    period = date.fromisoformat(row["founded_at"]).year if row["founded_at"] else None
    return (row["permalink"], period,
            [field(row, "category_list").split("|")[0], field(row, "country_code")], row["status"])


def load(name, cache=CACHE):
    spec = SOURCES[name]
    data = member(cache / (name + ".zip"), spec)
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline="") as stream:
        return normalize(name, csv.DictReader(stream, strict=True), spec["rows"])


def normalize(name, rows, expected):
    vocabulary = {}
    seen, conflicts, counts = {}, set(), {}
    for row in rows:
        identity, group, features, status = project(name, row)
        require(identity.strip() and status in STATES[name], "unknown status or blank entity")
        key = digest((name + "/" + identity.strip().casefold()).encode())
        counts[status] = counts.get(status, 0) + 1
        entry = (group, tuple(vocabulary.setdefault(f, f) for f in features), STATES[name][status])
        if key in seen and seen[key] != entry:
            conflicts.add(key)
        seen[key] = entry
    require(sum(counts.values()) == expected, "row count drift")
    kept = sorted((group, key, features, y) for key, (group, features, y) in seen.items()
                  if key not in conflicts and group is not None)
    return kept, dict(status_counts=counts, distinct=len(seen), conflicts=len(conflicts),
                      missing_cohort=len(seen)-len(conflicts)-len(kept), eligible=len(kept),
                      known=sum(r[3] is not None for r in kept))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    access = parser.add_mutually_exclusive_group()
    access.add_argument("--refresh", action="store_true", help="check upstream metadata even on cache hits")
    access.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    failed = False
    for key in SOURCES:
        try:
            state = "offline" if args.offline else acquire(key, refresh=args.refresh)
            print(key, state, json.dumps(load(key)[1], sort_keys=True))
        except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
            failed = True
            print(key, "hold", str(error) if isinstance(error, ValueError) else type(error).__name__)
    raise SystemExit(int(failed))
