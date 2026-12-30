"""Descriptive repair metrics for offline development data; no production claims."""

import math
import re


_OUTCOMES = ("first", "model_retry", "assisted_retry", "failed", "unverified")
_KEYS = {"case", "repo", "language", "outcome", "evidence", "scope", "failure_tags"}
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_EVIDENCE = re.compile(r"[0-9a-f]{64}")
_TAG = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


def _validate(row):
    if not isinstance(row, dict) or row.keys() != _KEYS:
        raise ValueError("Each row must have exactly the common row keys")
    for key in _KEYS - {"failure_tags"}:
        if not isinstance(row[key], str):
            raise ValueError(f"{key} must be a string")
    if not row["case"].strip():
        raise ValueError("case must be nonempty")
    if not _REPO.fullmatch(row["repo"]):
        raise ValueError("repo must have owner/repo form")
    if row["language"] not in ("go", "rust"):
        raise ValueError("Invalid language")
    if row["outcome"] not in _OUTCOMES:
        raise ValueError("Invalid outcome")
    if not _EVIDENCE.fullmatch(row["evidence"]):
        raise ValueError("evidence must be 64 lowercase hexadecimal characters")
    if row["scope"] not in ("package", "subset", "repository"):
        raise ValueError("Invalid scope")
    tags = row["failure_tags"]
    if not isinstance(tags, list) or any(
        not isinstance(tag, str) or not _TAG.fullmatch(tag) for tag in tags
    ):
        raise ValueError("failure_tags must be a list of lowercase snake_case strings")
    if len(set(tags)) != len(tags):
        raise ValueError("failure_tags must be distinct")


def _metrics(rows):
    total = len(rows)
    result = {"total": total, **{outcome: 0 for outcome in _OUTCOMES}}
    for row in rows:
        result[row["outcome"]] += 1
    autonomous = result["first"] + result["model_retry"]
    rate = autonomous / total
    z = 1.959963984540054
    z2 = z * z
    denominator = 1 + z2 / total
    center = (rate + z2 / (2 * total)) / denominator
    radius = z * math.sqrt(rate * (1 - rate) / total + z2 / (4 * total**2)) / denominator
    result.update(
        autonomous_rate=rate,
        first_rate=result["first"] / total,
        verified_rate=(autonomous + result["assisted_retry"]) / total,
        autonomous_interval=[
            0.0 if autonomous == 0 else max(0.0, center - radius),
            1.0 if autonomous == total else min(1.0, center + radius),
        ],
    )
    return result


def summarize(rows):
    """Validate a nonempty list of rows and return overall and language metrics.

    All rates include unverified rows in their denominator. The autonomous
    interval is a two-sided Wilson 95% descriptive interval, not a production
    guarantee. Only observed languages appear. Inputs are never mutated.
    Invalid contracts or globally repeated case/evidence values raise ValueError.
    """
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a nonempty list")
    cases, evidence = set(), set()
    languages = {}
    for row in rows:
        _validate(row)
        if row["case"] in cases:
            raise ValueError("Duplicate case ID")
        if row["evidence"] in evidence:
            raise ValueError("Duplicate evidence value")
        cases.add(row["case"])
        evidence.add(row["evidence"])
        languages.setdefault(row["language"], []).append(row)
    return {
        "overall": _metrics(rows),
        "languages": {lang: _metrics(group) for lang, group in sorted(languages.items())},
    }
