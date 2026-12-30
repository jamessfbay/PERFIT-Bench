"""Time a fixed retrieval batch; never trade away safety gates for speed."""
from math import isfinite
from statistics import median


def compare(report, reference_seconds, candidate_seconds, *, target=100):
    """Effective throughput = evidence-complete cases per elapsed batch second."""
    if (not isfinite(target) or target <= 0 or len(reference_seconds) < 3
            or len(reference_seconds) != len(candidate_seconds)
            or any(not isfinite(s) or s <= 0 for s in (*reference_seconds, *candidate_seconds))):
        raise ValueError("Expected at least three paired positive elapsed times")
    if report.get("schema") != "perfit-bench/v1":
        raise ValueError("Expected a paired evidence report")
    ref, new = median(reference_seconds), median(candidate_seconds)
    stats = report["overall"]
    old_rate, new_rate = stats["baseline"] / ref, stats["candidate"] / new
    factor = new_rate / old_rate if old_rate else None
    blockers = list(report["blockers"])
    if factor is None or factor < target:
        blockers.append("throughput_target")
    return dict(reference_median_s=ref, candidate_median_s=new, speedup=ref / new,
                reference_complete_per_second=old_rate, candidate_complete_per_second=new_rate,
                effective_speedup=factor, target=target, target_met=not blockers,
                blockers=blockers, production_authorized=False)
