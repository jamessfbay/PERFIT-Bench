"""Run catalog experiments offline. No account access, model training or policy writes."""
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import math
import subprocess
import sys
import zipfile

import duckdb

from business import ROOT, retail, save

DATA = ROOT / "data"
sys.path.insert(0, str(ROOT.parent / "BI/services/api"))
from app.discovery_validation import build_validation_handoffs


def check_sources():
    for name, spec in json.loads((ROOT / "catalog-sources.json").read_text()).items():
        digest = hashlib.sha256((DATA / name).read_bytes()).hexdigest()
        if digest != spec["sha256"]:
            raise ValueError(f"Input changed: {name}")


def product_hunt():
    with zipfile.ZipFile(DATA / "ph.zip") as archive:
        with archive.open("ph-graveyard-2026.csv") as stream:
            rows = list(csv.DictReader(io.TextIOWrapper(stream)))
    groups = defaultdict(list)
    for row in rows:
        groups[row["cohort"]].append(row)
    # Do not reclassify redirects, bot blocks or domain parking as company failures.
    def counts(items):
        return dict(Counter(row["verdict"] for row in items))
    by_ai = {label: counts(r for r in rows if r["isAI"] == label) for label in ("True","False")}
    save("product-hunt", {"summary": {"n":len(rows), "status":counts(rows), "by_ai":by_ai},
                          "by_launch_month":{k:counts(v) for k,v in sorted(groups.items())}})


def radar():
    db = duckdb.connect(config={"threads": 3})
    db.from_parquet(str(DATA / "metrics.parquet")).create_view("metrics")
    db.from_parquet(str(DATA / "models.parquet")).create_view("models")
    info = json.loads((DATA / "radar-manifest.json").read_text())
    for table in ("metrics","models"):
        assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == info["tables"][table]["rows"]
    # Select before observing future data. Rolling 30-day totals are not daily sales.
    windows = {}
    for cutoff in ("2026-10-31","2026-11-28"):
        rows = db.execute("""
          WITH daily AS (
            SELECT model_id, ts::DATE AS dt, arg_max(downloads_30d,ts) AS downloads
            FROM metrics WHERE ts::DATE IN (?::DATE-7, ?::DATE, ?::DATE+30)
            GROUP BY model_id,dt
          ), eligible AS (
            SELECT a.model_id, a.downloads AS level, a.downloads-b.downloads AS momentum
            FROM daily a JOIN daily b ON b.model_id=a.model_id AND b.dt=a.dt-7
            WHERE a.dt=?::DATE AND a.downloads>=1000 AND b.downloads IS NOT NULL
          )
          SELECT e.*, f.downloads FROM eligible e LEFT JOIN daily f
            ON f.model_id=e.model_id AND f.dt=?::DATE+30
        """, [cutoff]*5).fetchall()
        out = {"eligible":len(rows)}
        for name, col in [("volume",1),("momentum",2)]:
            top = sorted(rows, key=lambda r:(-r[col],r[0]))[:100]
            assert len(top) == 100
            out[name] = {"observed":sum(r[3] is not None for r in top),
                         "grew_25pct":sum(r[3] is not None and r[3]*4 >= r[1]*5 for r in top)}
        # Exploratory comparison against the rest of each log2 volume band.
        # Band weights depend only on selection at the cutoff, not outcomes.
        bands = defaultdict(list)
        for r in rows:
            bands[math.floor(math.log2(r[1]))].append(r)
        selected = {r[0] for r in sorted(rows, key=lambda r:(-r[2],r[0]))[:100]}
        matched = []
        for band, members in sorted(bands.items()):
            treated = [r for r in members if r[0] in selected]
            other = [r for r in members if r[0] not in selected]
            if not treated or not other:
                continue
            hits = lambda group: sum(r[3] is not None and r[3]*4 >= r[1]*5 for r in group)
            matched.append(dict(lower=2**band,selected=len(treated),hits=hits(treated),
                others=len(other),other_hits=hits(other),unobserved=sum(r[3] is None for r in other)))
        out["stratified"] = dict(n=sum(b["selected"] for b in matched),
            hits=sum(b["hits"] for b in matched),
            control_lower=sum(b["other_hits"]*b["selected"]/b["others"] for b in matched),
            control_upper=sum((b["other_hits"]+b["unobserved"])*b["selected"]/b["others"] for b in matched))
        windows[cutoff] = out
    # Use current category metadata only for present-day exploration.
    categories = db.execute("""
      WITH snapshots AS (
       SELECT model_id,ts::DATE AS day, arg_max(downloads_30d,ts) AS n FROM metrics
       WHERE ts::DATE IN (DATE '2026-12-21', DATE '2026-12-28') GROUP BY 1,2
      )
      SELECT m.pipeline_tag, count(*), sum(a.n-b.n), count(*) FILTER(WHERE a.n>b.n)
      FROM snapshots a JOIN snapshots b ON a.model_id=b.model_id AND a.day=b.day+7
      JOIN models m ON a.model_id=m.id WHERE m.pipeline_tag IS NOT NULL
      GROUP BY 1 HAVING count(*)>=100 ORDER BY 3 DESC,1
    """).fetchall()
    db.close()
    summary = {k:info["tables"][k]["rows"] for k in ("metrics","models")}
    save("radar", {"summary":dict(summary, windows=windows), "category_fields":
         ["pipeline_tag","matched_models","delta_30d_downloads","growing_models"], "categories":categories})
    return categories


def handoffs(categories):
    # These are hypotheses for discovery, not descriptions of verified buyers.
    hypotheses = {
        "image-text-to-text": ("Document intake QA", "Procurement operations lead",
            "Which scanned bid packages need manual reconciliation before acceptance?",
            "Verify extraction errors and actual review minutes against recent bid documents."),
        "automatic-speech-recognition": ("Support call follow-up", "Customer support manager",
            "Which commitments from support calls need a follow-up ticket?",
            "Measure missed commitments on consented calls and check existing CRM coverage."),
        "text-generation": ("Filing evidence review", "Corporate research lead",
            "Which filing summaries need a second look at source tables and narrative notes?",
            "Check mixed table and narrative misses against analyst labels and willingness to pay."),
    }
    directions, grounding = [], {}
    revision = "66a23747571639a375f1430ff49d852911f3b134"
    for tag, matched, delta, growing in categories:
        if tag not in hypotheses or delta <= 0:
            continue
        title, buyer, workflow, gap = hypotheses[tag]
        url = f"https://huggingface.co/datasets/686f6c61/radar-huggingface-dataset/tree/{revision}#{tag}"
        grounding[url] = [f"Derived Radar metric, {tag}, 2026-12-21 to 2026-12-28: "
                          f"{growing}/{matched} matched models grew; change in summed rolling "
                          f"30-day downloads: {delta:+d}. Not customer demand."]
        directions.append(dict(label=title, buyer=buyer, workflow=workflow,
                               evidence_gap=gap, source_urls=[url]))
    drafts = build_validation_handoffs({"focus_directions":directions}, grounding)
    assert all(not d["workflow_documented"] for d in drafts)
    save("discovery", {"summary":{"drafts":len(drafts), "authorized":False},
                       "basis":"Derived metrics in radar.json, not source quotations.",
                       "handoffs":drafts})


def finance():
    questions = json.loads((DATA / "finqa-dev.json").read_text())
    # Keys track the dataset's normalized table and combined pre/post-text IDs.
    # Neither annotated evidence nor any pre-ranked passages enter the retriever.
    batch, labels = [], []
    for row in questions:
        texts = row["pre_text"] + row["post_text"]
        table = row["table"]
        ids = [f"text_{i}" for i in range(len(texts))] + [f"table_{i}" for i in range(len(table))]
        gold = set(row["qa"]["gold_inds"])
        assert gold and gold.issubset(ids)
        labels.append((row["id"],ids,gold))
        header = " ".join(table[0])
        for enriched in (False,True):
            docs = texts + [(header+" " if enriched and i else "")+" ".join(cells)
                            for i,cells in enumerate(table)]
            batch.append(json.dumps([row["qa"]["question"],docs]))
    output = subprocess.run([ROOT/"target/debug/perfit-passage-eval"],
        input="\n".join(batch)+"\n", capture_output=True, text=True, check=True)
    ranked = [json.loads(line) for line in output.stdout.splitlines()]
    assert len(ranked) == 2*len(questions)
    pairs = []
    for i,(qid,ids,gold) in enumerate(labels):
        found = [{ids[j] for j in rank} for rank in ranked[2*i:2*i+2]]
        pairs.append(dict(id=qid, reference_correct=gold<=found[0], candidate_correct=gold<=found[1]))
    request = {"schema":"perfit-rsi-error-target/v1","design":"fixed_benchmark","target_factor":2,
               "reference":"raw_rows","candidate":"rows_with_headers","cases":pairs}
    process = subprocess.run([ROOT.parent/"PERFITRSI/target/release/rsi","error-target","-"],
                             input=json.dumps(request), text=True, stdout=subprocess.PIPE, check=True)
    score = json.loads(process.stdout)
    breakdown, queue = {}, []
    for pair, (_,ids,gold), ranks in zip(pairs, labels, zip(ranked[::2],ranked[1::2]), strict=True):
        group = "+".join(sorted({k.split("_")[0] for k in gold}))
        counts = breakdown.setdefault(group,dict(total=0, baseline=0, with_headers=0))
        counts["total"] += 1
        counts["baseline"] += int(pair["reference_correct"])
        counts["with_headers"] += int(pair["candidate_correct"])
        if pair["reference_correct"] and not pair["candidate_correct"]:
            queue.append(dict(id=pair["id"], group=group, gold=sorted(gold),
                raw_top5=[ids[j] for j in ranks[0]], enriched_top5=[ids[j] for j in ranks[1]]))
    assert score["broken"] == len(queue)
    (ROOT/"results/finqa-review.json").write_text(json.dumps(queue,indent=2))
    save("finqa", {"summary":{"n":len(pairs),"baseline":sum(p["reference_correct"] for p in pairs),
          "with_headers":sum(p["candidate_correct"] for p in pairs),
          "fixes":sum(p["candidate_correct"] and not p["reference_correct"] for p in pairs),
          "regressions":sum(p["reference_correct"] and not p["candidate_correct"] for p in pairs)},
          "rsi":score,"groups":breakdown,"cases":pairs})


if __name__ == "__main__":
    check_sources()
    product_hunt()
    handoffs(radar())
    retail(2010)
    finance()
