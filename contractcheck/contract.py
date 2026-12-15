"""Load and check a YAML data contract.

A contract describes one dataset: its columns, their types and rules, and a
few dataset-level promises (primary key, row count, freshness). Loading is
strict on purpose: a typo in a contract ("requird: true") should fail loudly
instead of silently checking nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

TYPES = ("string", "integer", "float", "boolean", "date", "datetime")
SEVERITIES = ("error", "warn")

COLUMN_KEYS = {
    "name", "type", "required", "unique", "min", "max", "allowed", "pattern",
    "min_length", "max_length", "severity", "description", "pii",
}
DATASET_KEYS = {
    "dataset", "version", "owner", "description", "columns", "primary_key",
    "row_count", "freshness", "allow_extra_columns",
}


class ContractError(ValueError):
    """The contract file itself is invalid."""


@dataclass
class Column:
    name: str
    type: str
    required: bool = False
    unique: bool = False
    min: Any = None
    max: Any = None
    allowed: list | None = None
    pattern: str | None = None
    min_length: int | None = None
    max_length: int | None = None
    severity: str = "error"
    description: str = ""
    pii: bool = False


@dataclass
class Contract:
    dataset: str
    version: str
    columns: list[Column]
    owner: str = ""
    description: str = ""
    primary_key: list[str] = field(default_factory=list)
    row_count: dict = field(default_factory=dict)
    freshness: dict = field(default_factory=dict)
    allow_extra_columns: bool = True

    def column(self, name: str) -> Column | None:
        for c in self.columns:
            if c.name == name:
                return c
        return None


def _fail(where: str, msg: str) -> None:
    raise ContractError(f"{where}: {msg}")


def parse_contract(data: dict, source: str = "contract") -> Contract:
    if not isinstance(data, dict):
        _fail(source, "top level must be a mapping")
    unknown = set(data) - DATASET_KEYS
    if unknown:
        _fail(source, f"unknown keys {sorted(unknown)}")
    for key in ("dataset", "version", "columns"):
        if key not in data:
            _fail(source, f"missing '{key}'")
    raw_cols = data["columns"]
    if not isinstance(raw_cols, list) or not raw_cols:
        _fail(source, "'columns' must be a non-empty list")

    columns: list[Column] = []
    seen: set[str] = set()
    for i, rc in enumerate(raw_cols):
        where = f"{source}: columns[{i}]"
        if not isinstance(rc, dict) or "name" not in rc:
            _fail(where, "each column needs a 'name'")
        bad = set(rc) - COLUMN_KEYS
        if bad:
            _fail(where, f"unknown keys {sorted(bad)} in column '{rc['name']}'")
        name = str(rc["name"])
        if name in seen:
            _fail(where, f"duplicate column '{name}'")
        seen.add(name)
        ctype = rc.get("type")
        if ctype not in TYPES:
            _fail(where, f"column '{name}' type must be one of {list(TYPES)}, got {ctype!r}")
        sev = rc.get("severity", "error")
        if sev not in SEVERITIES:
            _fail(where, f"column '{name}' severity must be 'error' or 'warn'")
        if rc.get("pattern") is not None:
            try:
                re.compile(rc["pattern"])
            except re.error as e:
                _fail(where, f"column '{name}' has an invalid pattern: {e}")
        if rc.get("allowed") is not None and not isinstance(rc["allowed"], list):
            _fail(where, f"column '{name}' 'allowed' must be a list")
        columns.append(Column(
            name=name, type=ctype, required=bool(rc.get("required", False)),
            unique=bool(rc.get("unique", False)), min=rc.get("min"), max=rc.get("max"),
            allowed=rc.get("allowed"), pattern=rc.get("pattern"),
            min_length=rc.get("min_length"), max_length=rc.get("max_length"),
            severity=sev, description=str(rc.get("description", "")),
            pii=bool(rc.get("pii", False)),
        ))

    pk = data.get("primary_key") or []
    if isinstance(pk, str):
        pk = [pk]
    for k in pk:
        if k not in seen:
            _fail(source, f"primary_key column '{k}' is not defined in columns")

    rc = data.get("row_count") or {}
    if set(rc) - {"min", "max"}:
        _fail(source, "row_count accepts only 'min' and 'max'")

    fr = data.get("freshness") or {}
    if fr:
        if set(fr) != {"column", "max_age_days"}:
            _fail(source, "freshness needs exactly 'column' and 'max_age_days'")
        col = next((c for c in columns if c.name == fr["column"]), None)
        if col is None or col.type not in ("date", "datetime"):
            _fail(source, "freshness column must be a date or datetime column in the contract")

    return Contract(
        dataset=str(data["dataset"]), version=str(data["version"]), columns=columns,
        owner=str(data.get("owner", "")), description=str(data.get("description", "")),
        primary_key=list(pk), row_count=dict(rc), freshness=dict(fr),
        allow_extra_columns=bool(data.get("allow_extra_columns", True)),
    )


def load_contract(path: str | Path) -> Contract:
    p = Path(path)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ContractError(f"{p}: not valid YAML: {e}") from e
    return parse_contract(data, source=str(p))
