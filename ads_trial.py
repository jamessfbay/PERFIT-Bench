"""Noncommercial Criteo benchmark. Aggregate conversion contrasts, no live actions."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile

from email_trial import ROOT, component, digest

MODES = ("response", "uplift")


def prepare(db):
    """Train-only cut points. No assignment, exposure, visits or labels in features."""
    thresholds = db.execute("SELECT " + ", ".join(
        f"quantile_disc(f{i}, [0.25, 0.5, 0.75])" for i in range(4)
    ) + " FROM ads WHERE split < 6").fetchone()
    bins = []
    for i, values in enumerate(thresholds):
        bins.append("(" + "+".join(f"(f{i}>{v!r})::INTEGER" for v in values) + f") AS b{i}")
    db.execute(f"""CREATE TEMP TABLE cells AS
        SELECT CASE WHEN split < 6 THEN 0 WHEN split < 8 THEN 1 ELSE 2 END AS part,
               {", ".join(bins)}, treatment::INTEGER AS arm, conversion::INTEGER AS y,
               row_number() OVER () AS rid
        FROM ads""")
    db.execute("DROP TABLE temp.ads")
    train = [(tuple(r[:4]), *r[4:]) for r in db.execute("""
        SELECT b0,b1,b2,b3,arm,count(*),sum(y) FROM cells
        WHERE part=0 GROUP BY ALL ORDER BY ALL""").fetchall()]
    return thresholds, train


def interval(totals, picked, comparison):
    """Arm-stratified normal approximation for paired fixed-policy contrasts.

    For each arm, use Z = conversion * (selected / budget_share - comparison).
    The subtraction inside Z accounts for shared observations with random targeting.
    """
    ratio = sum(x[0] for x in totals.values()) / sum(x[0] for x in picked.values())
    means, variance = [], 0.
    for arm in (0, 1):
        n, y = totals[arm]
        _, hit = picked[arm]
        s = hit * ratio - comparison * y
        ss = hit * (ratio - comparison)**2 + (y - hit) * comparison**2
        means.append(s/n)
        variance += max(0., ss - s*s/n) / (n*(n-1))
    delta = means[1] - means[0]
    radius = 1.96 * math.sqrt(variance)
    return dict(estimate=delta, lower=delta-radius, upper=delta+radius)


def measure(db, part, train, score, mode, smoothing):
    keys = db.execute("SELECT DISTINCT b0,b1,b2,b3 FROM cells WHERE part=? ORDER BY ALL",
                      [part]).fetchall()
    predictions = score(train, keys, mode=mode, smoothing=smoothing)
    if not all(math.isfinite(v) for v in predictions):
        raise ValueError("invalid predictions")
    db.execute("CREATE OR REPLACE TEMP TABLE policy(b0 INT,b1 INT,b2 INT,b3 INT, pred DOUBLE)")
    db.executemany("INSERT INTO policy VALUES (?,?,?,?,?)",
                   [(*key, value) for key, value in zip(keys, predictions, strict=True)])
    totals = {a:(n,y) for a,n,y in db.execute(
        "SELECT arm,count(*),sum(y) FROM cells WHERE part=? GROUP BY arm", [part]).fetchall()}
    n = sum(count for count, _ in totals.values())
    slots = n // 10
    db.execute("""CREATE OR REPLACE TEMP TABLE picked AS
        SELECT rid,arm,y FROM cells JOIN policy USING (b0,b1,b2,b3)
        WHERE part=? ORDER BY pred DESC, hash(rid, 9142), rid LIMIT ?""", [part, slots])
    picked = {a:(count,y) for a,count,y in db.execute(
        "SELECT arm,count(*),sum(y) FROM picked GROUP BY arm").fetchall()}
    if set(picked) != {0,1} or sum(x[0] for x in picked.values()) != slots:
        raise ValueError("invalid assignment support")
    return dict(n=n, slots=slots, treatment_share=totals[1][0]/n, metric="conversion",
                treated_conversions=picked[1][1], control_conversions=picked[0][1],
                absolute=interval(totals, picked, 0), advantage=interval(totals, picked, 1),
                random=totals[1][1]/totals[1][0]-totals[0][1]/totals[0][0])


def paired(db, slots):
    """Only conversions on rows selected by exactly one strategy affect the contrast."""
    totals = dict(db.execute("SELECT arm,count(*) FROM cells WHERE part=2 GROUP BY arm").fetchall())
    ratio = sum(totals.values()) / slots
    terms = db.execute("""
        SELECT coalesce(u.arm,r.arm), count(*) FILTER (u.rid IS NOT NULL AND r.rid IS NOT NULL),
               sum(CASE WHEN r.rid IS NULL THEN u.y ELSE 0 END),
               sum(CASE WHEN u.rid IS NULL THEN r.y ELSE 0 END)
        FROM picked u FULL JOIN response_picks r USING(rid) GROUP BY 1""").fetchall()
    mean, variance, overlap = 0., 0., 0
    for arm, shared, added, removed in terms:
        overlap += shared
        n = totals[arm]
        s = ratio * (added - removed)
        ss = ratio**2 * (added + removed)
        mean += (1 if arm else -1) * s/n
        variance += max(0., ss - s*s/n) / (n*(n-1))
    radius = 1.96 * math.sqrt(variance)
    return dict(shared=overlap, estimate=mean, lower=mean-radius, upper=mean+radius)


def run(db, score, gate):
    import criteo_data
    criteo_data.attach(db)
    print("Validated source", criteo_data.SHA256, flush=True)
    cuts, train = prepare(db)
    sizes = [n for _,n in db.execute("SELECT part,count(*) FROM cells GROUP BY part ORDER BY part").fetchall()]
    if len(sizes) != 3 or sum(sizes) != 13979592:
        raise ValueError("incomplete partition")
    print("Split sizes", sizes, flush=True)
    validation, chosen = {}, {}
    for mode in MODES:
        values = {str(s): measure(db, 1, train, score, mode, s)["absolute"]["estimate"]
                  for s in (20, 200, 2000)}
        chosen[mode] = int(max(values, key=values.get))
        validation[mode] = values
    holdout = {}
    for mode in MODES:
        report = measure(db, 2, train, score, mode, chosen[mode])
        if mode == "response":
            db.execute("CREATE TEMP TABLE response_picks AS SELECT * FROM picked")
        report.update(dataset_verified=True, split_disjoint=True, production_authorized=False)
        holdout[mode] = dict(report=report, gate=gate(report))
    comparison = paired(db, sizes[2] // 10)
    delta = [holdout[m]["report"]["absolute"]["estimate"] for m in MODES]
    if not math.isclose(comparison["estimate"], delta[1] - delta[0], abs_tol=1e-12):
        raise ValueError("paired estimate mismatch")
    return dict(dataset=criteo_data.SHA256, cuts=cuts, sizes=sizes, chosen=chosen,
                uplift_minus_response=comparison,
                validation=validation, holdout=holdout, production_authorized=False,
                scope="nonuniformly_subsampled_benchmark_only")


def main():
    import duckdb
    import criteo_data
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bi", type=Path, default=ROOT.parent / "BI")
    parser.add_argument("--nox", type=Path, default=ROOT.parent / "NOX")
    args = parser.parse_args()
    rank = component(args.bi / "services/api/app/ads_rank.py")
    gate = component(args.nox / "tools/operations/ads_gate.py")
    with tempfile.TemporaryDirectory() as work, duckdb.connect(config={
            "threads": 4, "memory_limit": "2500MB", "temp_directory": work,
            "preserve_insertion_order": True}) as db:
        body = run(db, rank.score, gate.evaluate)
    body["versions"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                        map(Path, (__file__, criteo_data.__file__, rank.__file__, gate.__file__))}
    body["versions"]["duckdb"] = duckdb.__version__
    receipt = digest(body)
    path = ROOT / "results" / "ads" / (receipt + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(dict(body=body, receipt=receipt), sort_keys=True, indent=2)
    if not path.exists():
        with path.open("x") as f:
            f.write(raw)
    elif path.read_text() != raw:
        raise ValueError("report drift")
    print(path)
    print(body["chosen"], body["holdout"])


if __name__ == "__main__":
    main()
