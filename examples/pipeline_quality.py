"""Bounded-cohort shape observations and selected CDC state application."""
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class ShapeCohort:
    """Top-level paths of decoded objects for one chosen version cohort."""
    required: frozenset
    optional: frozenset = frozenset()
    records: int = 0
    present: Counter = field(default_factory=Counter)
    unknown_records: int = 0

    # tag::cohort[]
    def observe(self, value):
        if type(value) is not dict:
            raise ValueError("decoded object required")
        self.records += 1
        known = self.required | self.optional
        for name in known:
            if name in value:
                self.present[name] += 1
        if set(value) - known:
            self.unknown_records += 1

    def rate(self, name):
        if name not in self.required | self.optional:
            raise ValueError("unknown metric dimension")
        if self.records == 0:
            return None
        return self.present[name] / self.records
    # end::cohort[]


@dataclass
class Projection:
    """One source epoch and monotonically sequenced key-specific changes."""
    rows: dict = field(default_factory=dict)
    seen: dict = field(default_factory=dict)

    # tag::change[]
    def apply(self, key, sequence, op, after):
        if type(sequence) is not int or sequence < 0:
            raise ValueError("invalid sequence")
        if op in ("r", "c", "u"):
            if type(after) is not dict or set(after) != {"bio"}:
                raise ValueError("invalid row image")
            if type(after["bio"]) not in (str, type(None)):
                raise ValueError("invalid biography")
            candidate = after["bio"]
        elif op == "d" and after is None:
            candidate = None
        else:
            raise ValueError("invalid operation")
        prior = self.seen.get(key)
        change = sequence, op, candidate
        if prior is not None and sequence <= prior[0]:
            if sequence == prior[0] and prior != change:
                raise ValueError("conflicting position")
            return "repeat" if prior == change else "stale"
        if op == "d":
            self.rows.pop(key, None)
        else:
            self.rows[key] = {"bio": candidate}
        self.seen[key] = change
        return "applied"
    # end::change[]
