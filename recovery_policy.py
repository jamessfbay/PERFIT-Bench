"""Offline FinQA recovery. Only fit() sees the development supervision."""
from collections import defaultdict
from math import exp
from random import Random


def fit(features, missing):
    """Learn relevance of additional evidence, including members of multi-ID gaps."""
    examples = [(tags, int(key in targets))
                for options, targets in zip(features, missing, strict=True)
                for key, tags in options]
    if not examples or not any(y for _, y in examples):
        raise ValueError("No trainable gaps")
    # Sparse online logistic regression, with fixed order seed and learning schedule.
    weights = defaultdict(float, bias=-4.0)
    rng = Random(883)
    for epoch in range(12):
        rng.shuffle(examples)
        rate = 0.06 / (epoch + 1)**0.5
        for tags, label in examples:
            score = weights["bias"] + sum(weights[tag] for tag in tags)
            error = rate * (label - 1 / (1 + exp(-max(-40, min(40, score)))))
            weights["bias"] += error
            for tag in tags:
                weights[tag] += error
    return dict(weights)


def rank(options, weights):
    return sorted(((weights["bias"] + sum(weights.get(tag, 0) for tag in tags), key)
                   for key, tags in options), reverse=True)


def allocate(base, ordered, limit, budget):
    """Allocate a fixed batch budget, never replacing a numeric shortlist item."""
    if limit not in (1, 2) or not 0 <= budget <= len(base) * limit:
        raise ValueError("Invalid recovery budget")
    result = [list(ids) for ids in base]
    pool = []
    for i, (ids, options) in enumerate(zip(base, ordered, strict=True)):
        for j, (score, key) in enumerate(options[:limit]):
            if key in ids:
                raise ValueError("Already retrieved")
            pool.append((-score, i, j, key))
    for _, i, _, key in sorted(pool)[:budget]:
        if key in result[i]:
            raise ValueError("Duplicate recovery ID")
        result[i].append(key)
    return result


def predict(base, v2, features, weights):
    ordered = [rank(options, weights) for options in features]
    budget = sum(len(v) - len(b) for b, v in zip(base, v2, strict=True))
    outputs = {"one": allocate(base, ordered, 1, budget),
               "two": allocate(base, ordered, 2, budget),
               "extend": [], "control": []}
    for prior, opts, raw in zip(v2, ordered, features, strict=True):
        # Keep V2 intact. Compare one extra ranked result with one document-order result.
        outputs["extend"].append(prior + [key for _, key in opts if key not in prior][:1])
        outputs["control"].append(prior + [key for key, _ in raw if key not in prior][:1])
    return outputs
