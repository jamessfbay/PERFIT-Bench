"""Chronological replay of paired monthly outcomes, with crash-safe checkpoints."""
import argparse
from pathlib import Path

from learn_trial import RETAIL, MONTHS, digest, read, retail_samples, nox
from perfit_rsi.stream import advance


def run(db):
    config = dict(domain="retail",revision=digest(read(MONTHS)),actions=RETAIL,
                  baseline="recency",window=3,support=3)
    start, later = retail_samples(2010), retail_samples(2011)
    parent = None
    for cohort in (start[:5], start[5:], later[:3], later[3:]):
        result = advance(db,config=config,batch_id=cohort[0]["id"],parent=parent,rows=cohort)
        parent = result["digest"]
        routes = nox(result["champion"],[row["features"] for row in cohort])
        print(cohort[0]["id"],cohort[-1]["id"],result["status"],
              "post-batch shadow:",sorted(set(routes)),parent)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("db",type=Path)
    args = parser.parse_args()
    run(args.db)
