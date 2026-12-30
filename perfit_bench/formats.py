"""Strict JSON Lines input shared by the CLI and the evaluator."""
import json


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def records(raw, path):
    for number, line in enumerate(raw.splitlines(), 1):
        try:
            yield json.loads(line, object_pairs_hook=unique_fields)
        except ValueError as error:
            raise ValueError(f"{path}:{number}: {error}") from error
