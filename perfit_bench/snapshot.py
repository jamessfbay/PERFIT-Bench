"""Evaluator-only streaming deltas. Every published result is fully re-audited."""
from dataclasses import dataclass
from threading import Lock

from . import suite
from .protocol import submission
from .scoring import _strings


@dataclass(frozen=True)
class Case:
    key: str
    available: frozenset
    required: frozenset
    prefix: tuple
    actions: frozenset
    expected: str | None

    def validate(self, row):
        ids = _strings(row["ranked"], "ranked", allow_empty=True)
        if not ids <= self.available or tuple(row["ranked"][:len(self.prefix)]) != self.prefix:
            raise ValueError("Invalid evidence or changed prefix")
        if self.actions and row["action"] not in self.actions:
            raise ValueError("Unknown action")
        evidence = self.required <= ids
        return (tuple(row["ranked"]), row.get("action"), evidence,
                evidence and row.get("action") == self.expected)


@dataclass(frozen=True)
class Snapshot:
    pin: str
    cases: tuple[Case, ...]

    @classmethod
    def open(cls, path, pin):
        with suite._connection(path, readonly=True) as db:
            spec = suite._spec(db, pin)
        tasks = spec["tasks"] or [{} for _ in spec["cases"]]
        return cls(pin, tuple(Case(c["id"], frozenset(c["available"]), frozenset(c["required"]),
                                    tuple(c["initial"]), frozenset(t.get("actions", ())), t.get("expected"))
                              for c, t in zip(spec["cases"], tasks, strict=True)))


class VerifiedStream:
    """Per-stream optimistic parent check. The shared suite owns the global trial cap."""

    def __init__(self, path, pin):
        self._path = path
        self.snapshot = Snapshot.open(path, pin)
        self._cases = {c.key:c for c in self.snapshot.cases}
        self._decisions = bool(self.snapshot.cases[0].actions)
        self._lock = Lock()
        self._state = {}
        self._receipt = None

    def submit(self, rows, *, parent=None, delta=False):
        with self._lock:
            if self._receipt is None:
                if delta or parent is not None:
                    raise ValueError("Expected initial full batch")
            elif parent != self._receipt["review_sha256"]:
                raise ValueError("Stale parent")

            changed = {}
            if not isinstance(rows, list):
                raise ValueError("Expected a list of predictions")
            if rows or not delta:
                for row in submission(rows, self._decisions):
                    key = row["id"]
                    if key not in self._cases:
                        raise ValueError("Unknown case")
                    old = self._state.get(key)
                    if old and isinstance(row["ranked"], list) and old[:2] == (
                            tuple(row["ranked"]), row.get("action")):
                        continue
                    changed[key] = self._cases[key].validate(row)
            if not delta and len(rows) != len(self._cases):
                raise ValueError("Incomplete roster")

            state = self._state | changed
            pin = self.snapshot.pin
            if changed:
                predictions = [dict(id=k, ranked=list(v[0]), **({"action":v[1]} if self._decisions else {}))
                               for k, v in state.items()]
                receipt = suite.submit(self._path, pin, predictions)
            else:
                receipt = self._receipt
            # The replay reads and hashes the stored suite, validates the scorer version,
            # regrades EVERY stored prediction and checks the stored review digest.
            audit = suite.audit(self._path, pin, receipt["trial"])
            review = audit["review"]
            if (receipt != audit["receipt"]
                    or review["evidence"]["overall"]["candidate"] != sum(v[2] for v in state.values())
                    or self._decisions and review["decisions"]["candidate"] != sum(v[3] for v in state.values())):
                raise ValueError("Incremental verification mismatch")
            self._state = state
            self._receipt = receipt.copy()
            return dict(audit, changed=len(changed), audited=len(state))
