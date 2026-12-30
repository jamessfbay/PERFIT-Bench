"""Freeze 1,000 additional issuer-disjoint, source-pinned 8-Ks for NOX replay."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STORE = ROOT.parent / "NOX/.nox_data"
CACHE = STORE / "sec-curated"
OLD = STORE / "sec-evidence-replays/sec-8k-frozen-200-v1"


def lines(path):
    with path.open("rb") as f:
        for line in f:
            yield json.loads(line)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Frozen data changed: {path}")
    else:
        path.write_bytes(data)


def freeze():
    used, docs = set(), set()
    for row in lines(OLD / "packets.jsonl"):
        used.add(row["subject_hash"])
        docs.add(row["untrusted_official_evidence"]["primary"]["raw_sha256"])
    lookup = {}
    for path in sorted(CACHE.glob("gold-round-*/official_evidence.jsonl")):
        for row in lines(path):
            ev = row["official_evidence"]
            if ev["source_mode"] == "complete_submission" and ev["official_source_verified"]:
                lookup[row["record_id"]] = row["filing"], ev["source_sha256"], ev["source_bytes"], ev["evidence_hash"]
    packets = sorted(lines(CACHE / "machine-gold-combined/machine_gold_packets.jsonl"),
                     key=lambda r: sha(("perfit-v1:" + r["record_id"]).encode()))
    selected = []
    for row in packets:
        key = row["record_id"]
        primary = row["untrusted_official_evidence"]["primary"]["raw_sha256"]
        if (row["form"] != "8-K" or row["subject_hash"] in used or primary in docs
                or key not in lookup or not row["item_codes"]):
            continue
        filing, digest, length, ev_hash = lookup[key]
        acc = filing["accession_number"]
        archive = CACHE / "official-cache" / (acc + ".txt")
        if not archive.is_file() or row["official_evidence_hash"] != ev_hash:
            continue
        if archive.stat().st_size != length or sha(archive.read_bytes()) != digest:
            raise ValueError(f"Source mismatch: {acc}")
        case = {**filing, **{k: row[k] for k in ("record_id", "packet_hash", "subject_hash", "official_evidence_hash")},
                "source_url": filing["source_url"].rstrip("/") + "/" + archive.name,
                "complete_submission": {"path": archive.name, "sha256": digest, "bytes": length},
                "primary_raw_sha256": primary}
        used.add(row["subject_hash"])
        docs.add(primary)
        selected.append((case, row))
        if len(selected) == 1000:
            break
    assert len(selected) == 1000, len(selected)
    selected.sort(key=lambda pair: pair[0]["accepted_at"])
    for i in range(5):
        batch = selected[i*200:(i+1)*200]
        folder = ROOT / "data/sec" / str(i)
        raw = "".join(json.dumps(row) + "\n" for _, row in batch).encode()
        pin(folder / "packets.jsonl", raw)
        manifest = {"schema_version": "nox.sec-8k-frozen-replay-manifest.v1", "sample_size": len(batch),
                    "suite_id": f"perfit-offline-8k-v1-{i}", "created_at": "2026-12-29T00:00:00Z",
                    "selection": {"candidate_labels_authoritative": False, "unique_issuer": True},
                    "frozen_packets": {"sha256": sha(raw), "bytes": len(raw)}, "cases": [c for c, _ in batch]}
        pin(folder / "manifest.json", json.dumps(manifest, indent=2).encode())
        print(i, len(batch), len(raw), batch[0][0]["filed_at"], batch[-1][0]["filed_at"])


if __name__ == "__main__":
    freeze()
