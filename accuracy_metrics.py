"""Pure, offline diagnostics for binary probability rankings."""

import math
from numbers import Real


def metrics(scores, labels, divisor):
    """Return capacity metrics, threshold-group AP, and mean Brier loss.

    Inputs must be aligned iterables of finite real probabilities and exact
    integer 0/1 labels, with both classes present. Booleans are not accepted.
    The integer divisor must be at least two and leave at least one slot.
    Invalid inputs raise ValueError; inputs are never modified.

    Capacity hits are the expectation under uniform tie breaking. AP sums
    each threshold group's recall increment times cumulative precision,
    without interpolation or ordering observations within a tied group.
    """
    if type(divisor) is not int or divisor < 2:
        raise ValueError("divisor must be an integer at least two")
    try:
        scores, labels = list(scores), list(labels)
    except TypeError as exc:
        raise ValueError("scores and labels must be iterables") from exc
    n = len(labels)
    slots = n // divisor
    if len(scores) != n or slots == 0:
        raise ValueError("inputs must be aligned and provide at least one slot")
    if any(type(label) is not int or label not in (0, 1) for label in labels):
        raise ValueError("labels must be integer zero or one")
    positives = sum(labels)
    if not 0 < positives < n:
        raise ValueError("both label classes must be present")
    if any(isinstance(score, bool) or not isinstance(score, Real)
           or not 0 <= score <= 1 or not math.isfinite(score) for score in scores):
        raise ValueError("scores must be finite real probabilities in [0, 1]")

    groups = {}
    for score, label in zip(scores, labels):
        group = groups.setdefault(score, [0, 0])
        group[0] += 1
        group[1] += label

    remaining = slots
    seen = found = 0
    hit_terms, ap_terms = [], []
    for score in sorted(groups, reverse=True):
        size, count = groups[score]
        take = min(remaining, size)
        hit_terms.append(take * count / size)
        remaining -= take
        seen += size
        found += count
        ap_terms.append((count / positives) * (found / seen))
    hits = math.fsum(hit_terms)
    brier = math.fsum((float(score) - label) ** 2
                      for score, label in zip(scores, labels)) / n
    return dict(n=n, positives=positives, slots=slots, hits=hits,
                precision=hits / slots, recall=hits / positives,
                ap=math.fsum(ap_terms), brier=brier)
