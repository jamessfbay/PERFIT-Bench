"""Offline Product Hunt association check, with no sales or funding labels."""
import csv
from hashlib import sha256
import io
import sys
import zipfile

from business import ROOT, save

sys.path.insert(0, str(ROOT.parent / "BI/services/api"))
from app.launch_cohorts import screen_launches


def records(file, digest, names):
    path = ROOT / "data" / file
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Changed archive: {file}")
    with zipfile.ZipFile(path) as archive:
        for name in names:
            with io.TextIOWrapper(archive.open(name), encoding="utf-8-sig") as stream:
                yield from csv.DictReader(stream)


if __name__ == "__main__":
    launches = records("launches.zip","47b21063daa6b4963b857d73a0f74aff3ab7078ef29f4c4f3edb72b070320dfc",
                       ["posts_2023.csv","posts_2024.csv"])
    statuses = list(records("ph.zip","b249f79875a333f77a9e9d6c43cf0bcb72e3b30a746186eaee445d5eeaa30876",
                            ["ph-graveyard-2026.csv"]))
    probes = [p for p in statuses if p["cohort"][:4] in ("2023","2024")]
    result = screen_launches(launches, probes)
    matches = result.pop("matches")
    assert sum(result["joins"].values()) == len(probes)
    assert len({r["id"] for r in matches}) == len(matches) == sum(result["site_status"].values())
    result.update(eligible=len(probes),outside_period=len(statuses)-len(probes))
    save("launch-match", {"summary":result, "matches":matches})
