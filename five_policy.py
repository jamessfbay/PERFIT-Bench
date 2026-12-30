"""Finite shadow policy language. Inputs deliberately exclude gold and issuer ID."""
import re

ROUNDS = 5
ARMS = ("keep", "lead", "total", "adjacent", "lexical")


def tags(question, ranked, pre, table):
    words = set(re.findall("[a-z]+", question.lower()))
    hits = [k for k in ranked if k.startswith("table_") and k != "table_0"]
    lead = pre[-1].lower() if pre else ""
    return {
        "ratio": bool(words & {"percentage", "percent", "ratio", "portion", "fraction"} or "%" in question),
        "change": bool(words & {"growth", "change", "increase", "decrease", "difference"}),
        "sum": bool(words & {"total", "sum", "combined", "aggregate"}),
        "average": bool(words & {"average", "mean"}),
        "units": bool(words & {"millions", "thousands", "billions", "million", "billion"}),
        "multiple_years": len(set(re.findall(r"\b(?:19|20)\d{2}\b", question))) >= 2,
        "short_query": len(words) <= 9,
        "table_first": bool(ranked and ranked[0] in hits),
        "no_rows": not hits,
        "single": len(hits) == 1,
        "pair": len(hits) == 2,
        "dense": len(hits) >= 3,
        "header": "table_0" in ranked,
        "long_table": len(table) > 8,
        "lead_units": bool(re.search(r"million|billion|thousand|except per", lead)),
        "lead_link": bool(lead.strip() and f"text_{len(pre)-1}" not in ranked),
        "total_available": any(i and f"table_{i}" not in ranked and
                               re.search(r"\btotal\b", " ".join(row).lower()) for i, row in enumerate(table)),
    }


def action_for(features, patches):
    for rule in reversed(patches):
        if all(features[k] == v for k, v in rule["when"].items()):
            return rule["action"]
    return "v2"
