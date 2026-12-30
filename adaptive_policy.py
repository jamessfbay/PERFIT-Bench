"""Evaluate paired shadow queues; only prior settled periods inform selection."""
from math import fsum
from email_trial import digest
from hotel_drift import weights

FLOOR = 0.90


def evaluate_queue(engines, baseline, candidate, groups, slots, outcomes):
    """Bind label-free allocations, verify them independently, then score outcomes."""
    guarded = engines.guard.allocate(baseline, candidate, groups, slots, FLOOR)
    if engines.audit.verify(baseline, candidate, groups, slots, FLOOR, guarded) is not True:
        raise ValueError("allocation not certified")
    allocations = dict(baseline=weights(baseline, slots), candidate=weights(candidate, slots),
                       guarded=guarded)
    allocation_id = digest(allocations)
    if len(outcomes) != len(groups) or any(type(y) is not int or y not in (0, 1) for y in outcomes):
        raise ValueError("invalid outcome")
    by_group, losses = {}, []
    for group in sorted(set(groups)):
        members = [i for i, g in enumerate(groups) if g == group]
        stats = {arm: dict(slots=fsum(w[i] for i in members),
                           hits=fsum(w[i] * outcomes[i] for i in members))
                 for arm, w in allocations.items()}
        by_group[group] = stats
        before = stats["baseline"]
        if before["slots"]:
            loss = (before["hits"] - stats["guarded"]["hits"]) / before["slots"]
            losses.append(max(0., min(1., loss)))
    totals = {k: fsum(w * y for w, y in zip(v, outcomes, strict=True))
              for k, v in allocations.items()}
    return dict(slots=slots, groups=by_group, hits=totals, worst_group_loss=max(losses),
                allocation_id=allocation_id, production_authorized=False)


def walk(engines, dataset, periods, static, *, warmup=0):
    """Prehistory may influence selection but never adds to scored slots."""
    if static not in ("baseline", "candidate"):
        raise ValueError("invalid static strategy")
    history, rows, events = [], [], []
    for period, queue in periods:
        proposal = engines.kee.propose(history)
        selected = proposal["selected"]
        if proposal["production_authorized"] is not False or selected not in ("baseline", "guarded"):
            raise ValueError("invalid shadow proposal")
        pins = [p["receipt"] for p in proposal["evidence"]]
        if pins != [past["receipt"] for past in history[-3:]]:
            raise ValueError("invalid proposal evidence")
        score = evaluate_queue(engines, **queue)
        event = dict(dataset=dataset, period=period, proposal=proposal, score=score,
                     static=static, floor=FLOOR, production_authorized=False)
        receipt = digest(event)
        events.append(event)
        hits = score["hits"]
        observation = dict(period=period, receipt=receipt, slots=score["slots"],
                           baseline_hits=hits["baseline"], guarded_hits=hits["guarded"])
        rows.append(dict(**observation, static_hits=hits[static], adaptive_hits=hits[selected],
                         selected=selected, evidence=pins))
        history.append(dict(**observation, worst_group_loss=score["worst_group_loss"]))
    summary = engines.rsi.summarize(rows, warmup=warmup)
    if summary["production_authorized"] is not False:
        raise ValueError("unexpected production authority")
    return dict(events=events, rows=rows, warmup=warmup, summary=summary, next=engines.kee.propose(history),
                production_authorized=False)
