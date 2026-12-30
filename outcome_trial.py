"""Recompute randomized outcomes. Unit economics are explicit scenarios only."""
import argparse
from pathlib import Path

import email_trial
import hillstrom_data
import retention_trial
import retention_data
from decision_replay import AS_OF, PINS, READER
from email_trial import ROOT, component
from hotel_trial import save


def sensitivity(gate, kind, report, value, cost):
    result = gate.evaluate(kind, report, unit_value=value, unit_cost=cost)
    if result["production_authorized"] is not False:
        raise ValueError("unexpected execution authority")
    return dict(assumed_unit_value=value, assumed_contact_cost=cost,
                absolute=report["absolute"], advantage=report["advantage"], result=result)


def run(args):
    ops = args.nox / "tools/operations"
    bi = args.bi / "services/api/app"
    gate = component(ops / "outcome_gate.py")
    batch = component(ops / "decision_batch.py").DecisionBatch()
    # Only offline replay credentials, never forwarded to a real service.
    grants, items, blobs, cases = [], [], {}, {}
    for kind in ("email", "retention"):
        pin = PINS[kind]
        raw = (ROOT / "results" / kind / (pin + ".json")).read_bytes()
        body = batch.verify(raw, pin)
        blobs[pin] = raw
        original = component(ops / (kind + "_gate.py"))
        if kind == "email":
            replay = email_trial.evaluate(component(bi / "email_uplift.py").score,
                                          original.evaluate)
            dataset = hillstrom_data.SHA256
            value, cost = args.email_margin, args.email_cost
            key = "policies"
        else:
            replay = retention_trial.run(retention_data.load(),
                                         component(bi / "retention_rank.py").score,
                                         original.evaluate, dataset_verified=True)
            dataset = retention_data.SHA256
            value, cost = args.retained_value, args.call_cost
            key = "holdout"
        if body["dataset"] != dataset or body[key] != replay[key]:
            raise ValueError("randomized outcomes changed: " + kind)
        for mode, entry in replay[key].items():
            case = kind + ":" + mode
            report = (dict(entry["spend"], metric="spend") if kind == "email"
                      else entry["report"])
            cases[case] = (kind, report, value, cost, entry["gate"])
            grants.append(dict(case=case, scope=kind, recipient=READER, receipt=pin,
                               revoked=False, expires_at=AS_OF+1))
            items.append(dict(case=case, references=[dict(source=dataset, receipt=pin,
                              observed_at=AS_OF-1, expires_at=AS_OF+1)]))
    results = {}
    for review in batch.run(items, fetch=blobs.__getitem__, grants=lambda: grants,
                            recipient=READER, clock=lambda: AS_OF):
        case = review["case"]
        kind, report, value, cost, decision = cases[case]
        if (review["references"] != [PINS[kind]] or
                any(review.get(k) != v for k, v in decision.items())):
            raise ValueError("gate replay mismatch")
        results[case] = dict(review=review, **sensitivity(gate, kind, report, value, cost))
    if results.keys() != cases.keys():
        raise ValueError("incomplete batch")
    return dict(cases=results, production_authorized=False, scenario_only=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bi", type=Path, default=ROOT.parent / "BI")
    parser.add_argument("--nox", type=Path, default=ROOT.parent / "NOX")
    parser.add_argument("--email-margin", type=float)
    parser.add_argument("--email-cost", type=float)
    parser.add_argument("--retained-value", type=float)
    parser.add_argument("--call-cost", type=float)
    args = parser.parse_args()
    if args.email_margin is not None and not 0 < args.email_margin <= 1:
        parser.error("email margin must be in (0,1]")
    body = run(args)
    print(save(ROOT / "results/outcomes", body))
    for case, result in body["cases"].items():
        print(case, result["result"])
