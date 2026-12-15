"""Compare two versions of a contract from the consumer's point of view.

A contract is a promise from the team that produces a dataset to the teams
that read it. A change is *breaking* when a consumer that relied on the old
promise could now get data it does not expect: a column disappears, a type
changes, nulls or duplicates become possible, new category values appear,
or a range widens. Tightening a promise is *compatible*.

If any change is breaking, the major version must go up (1.4 -> 2.0).
"""
from __future__ import annotations

from dataclasses import dataclass

from .contract import Contract


@dataclass
class Change:
    kind: str  # "breaking" or "compatible"
    column: str | None
    message: str


def _major(version: str) -> int | None:
    head = str(version).lstrip("vV").split(".")[0]
    return int(head) if head.isdigit() else None


def _wider(old, new, lower: bool) -> bool:
    """True if a bound moved so that more values are accepted."""
    if old is None:
        return False
    if new is None:
        return True
    return new < old if lower else new > old


def diff_contracts(old: Contract, new: Contract) -> list[Change]:
    changes: list[Change] = []
    old_cols = {c.name: c for c in old.columns}
    new_cols = {c.name: c for c in new.columns}

    for name, oc in old_cols.items():
        nc = new_cols.get(name)
        if nc is None:
            changes.append(Change("breaking", name, "column removed"))
            continue
        if oc.type != nc.type:
            changes.append(Change("breaking", name, f"type changed from {oc.type} to {nc.type}"))
        if oc.required and not nc.required:
            changes.append(Change("breaking", name, "no longer required: empty values may appear"))
        elif nc.required and not oc.required:
            changes.append(Change("compatible", name, "now required"))
        if oc.unique and not nc.unique:
            changes.append(Change("breaking", name, "no longer unique: duplicates may appear"))
        elif nc.unique and not oc.unique:
            changes.append(Change("compatible", name, "now unique"))
        if oc.allowed is not None:
            if nc.allowed is None:
                changes.append(Change("breaking", name, "allowed-values list removed"))
            else:
                added = sorted(set(map(str, nc.allowed)) - set(map(str, oc.allowed)))
                removed = sorted(set(map(str, oc.allowed)) - set(map(str, nc.allowed)))
                if added:
                    changes.append(Change("breaking", name, f"new allowed values: {', '.join(added)}"))
                if removed:
                    changes.append(Change("compatible", name, f"values no longer allowed: {', '.join(removed)}"))
        elif nc.allowed is not None:
            changes.append(Change("compatible", name, "allowed-values list added"))
        try:
            if _wider(oc.min, nc.min, lower=True):
                changes.append(Change("breaking", name, f"minimum relaxed from {oc.min} to {nc.min}"))
            if _wider(oc.max, nc.max, lower=False):
                changes.append(Change("breaking", name, f"maximum relaxed from {oc.max} to {nc.max}"))
        except TypeError:
            changes.append(Change("breaking", name, "range bounds changed type"))
        if (oc.pattern or None) != (nc.pattern or None):
            kind = "compatible" if oc.pattern is None else "breaking"
            changes.append(Change(kind, name, f"pattern changed from {oc.pattern!r} to {nc.pattern!r}"))
        if _wider(oc.max_length, nc.max_length, lower=False):
            changes.append(Change("breaking", name, f"max_length relaxed from {oc.max_length} to {nc.max_length}"))
        if oc.pii != nc.pii:
            changes.append(Change("breaking" if nc.pii else "compatible", name,
                                  "now marked as personal data" if nc.pii else "no longer marked as personal data"))

    for name, nc in new_cols.items():
        if name not in old_cols:
            changes.append(Change("compatible", name, f"new {'required ' if nc.required else ''}column ({nc.type})"))

    if old.primary_key != new.primary_key:
        changes.append(Change("breaking", None,
                              f"primary key changed from {old.primary_key or 'none'} to {new.primary_key or 'none'}"))
    if old.freshness and (not new.freshness or new.freshness.get("max_age_days", 0) > old.freshness["max_age_days"]):
        changes.append(Change("breaking", None, "freshness promise relaxed"))
    if old.allow_extra_columns is False and new.allow_extra_columns:
        changes.append(Change("compatible", None, "extra columns now allowed"))

    if any(c.kind == "breaking" for c in changes):
        om, nm = _major(old.version), _major(new.version)
        if om is not None and nm is not None and nm <= om:
            changes.append(Change("breaking", None,
                                  f"breaking changes need a major version bump ({old.version} -> {new.version})"))
    return changes
