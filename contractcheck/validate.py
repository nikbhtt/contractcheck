"""Check a DataFrame against a Contract and collect findings.

Each rule produces at most one Finding per column, with the number of
failing rows and up to five examples (data row numbers start at 1, the first
row after the header). Values in columns marked `pii: true` are masked in
examples so a CI log never leaks personal data.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

import pandas as pd

from .contract import Column, Contract

MAX_EXAMPLES = 5
TRUE = {"true", "t", "yes", "y", "1"}
FALSE = {"false", "f", "no", "n", "0"}


@dataclass
class Finding:
    check: str
    severity: str
    message: str
    column: str | None = None
    failing_rows: int = 0
    examples: list = field(default_factory=list)


@dataclass
class Report:
    dataset: str
    contract_version: str
    rows: int
    checks_run: int
    findings: list[Finding]

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "warn"]

    @property
    def passed(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {
            "dataset": self.dataset, "contract_version": self.contract_version,
            "rows": self.rows, "checks_run": self.checks_run, "passed": self.passed,
            "errors": len(self.errors), "warnings": len(self.warnings),
            "findings": [asdict(f) for f in self.findings],
        }


def _mask(value, col: Column):
    if not col.pii:
        return value
    s = str(value)
    return s[:1] + "***" if s else s


def _examples(series: pd.Series, mask: pd.Series, col: Column | None) -> list:
    idx = series[mask].index[:MAX_EXAMPLES]
    out = []
    for i in idx:
        v = series.loc[i]
        if col is not None:
            v = _mask(v, col)
        out.append({"row": int(i) + 1, "value": None if pd.isna(v) else str(v)})
    return out


def _parse(series: pd.Series, ctype: str) -> tuple[pd.Series, pd.Series]:
    """Return (parsed values, mask of non-null values that failed to parse)."""
    present = series.notna()
    if ctype == "string":
        return series.astype("object"), pd.Series(False, index=series.index)
    if ctype in ("integer", "float"):
        if pd.api.types.is_bool_dtype(series):
            return series, present
        num = pd.to_numeric(series, errors="coerce")
        bad = present & num.isna()
        if ctype == "integer":
            frac = num.notna() & (num != num.round())
            bad = bad | frac
        return num, bad
    if ctype == "boolean":
        if pd.api.types.is_bool_dtype(series):
            return series, pd.Series(False, index=series.index)
        low = series.astype(str).str.strip().str.lower()
        parsed = low.map(lambda v: True if v in TRUE else (False if v in FALSE else None))
        bad = present & parsed.isna()
        return parsed, bad
    if ctype == "date":
        if pd.api.types.is_datetime64_any_dtype(series):
            return series, pd.Series(False, index=series.index)
        parsed = pd.to_datetime(series.astype("object").where(present, None), format="%Y-%m-%d", errors="coerce")
        return parsed, present & parsed.isna()
    if ctype == "datetime":
        if pd.api.types.is_datetime64_any_dtype(series):
            return series, pd.Series(False, index=series.index)
        parsed = pd.to_datetime(series.astype("object").where(present, None), format="ISO8601", errors="coerce", utc=True)
        return parsed, present & parsed.isna()
    raise ValueError(ctype)


def _bound(value, ctype: str):
    if ctype in ("date", "datetime"):
        ts = pd.Timestamp(value)
        if ctype == "datetime" and ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        return ts
    return value


def validate(df: pd.DataFrame, contract: Contract, today: date | None = None) -> Report:
    today = today or date.today()
    findings: list[Finding] = []
    checks = 0
    df = df.reset_index(drop=True)

    # Schema
    checks += 1
    missing = [c.name for c in contract.columns if c.name not in df.columns]
    for name in missing:
        col = contract.column(name)
        findings.append(Finding("schema.missing_column", col.severity,
                                f"column '{name}' is in the contract but not in the data", name))
    if not contract.allow_extra_columns:
        extra = [c for c in df.columns if contract.column(str(c)) is None]
        if extra:
            findings.append(Finding("schema.extra_columns", "error",
                                    f"columns not in the contract: {', '.join(map(str, extra))}"))

    parsed_cols: dict[str, pd.Series] = {}
    for col in contract.columns:
        if col.name not in df.columns:
            continue
        s = df[col.name]
        if s.dtype == object:
            s = s.where(~s.astype(str).str.strip().eq(""), None) if len(s) else s
        present = s.notna()

        if col.required:
            checks += 1
            nulls = ~present
            if nulls.any():
                findings.append(Finding("column.required", col.severity,
                                        f"{int(nulls.sum())} empty value(s) in required column",
                                        col.name, int(nulls.sum()), _examples(s, nulls, col)))

        checks += 1
        parsed, bad = _parse(s, col.type)
        if bad.any():
            findings.append(Finding("column.type", col.severity,
                                    f"{int(bad.sum())} value(s) are not a valid {col.type}",
                                    col.name, int(bad.sum()), _examples(s, bad, col)))
        ok = present & ~bad
        parsed_cols[col.name] = parsed

        if col.min is not None or col.max is not None:
            checks += 1
            out = pd.Series(False, index=s.index)
            if col.min is not None:
                out |= ok & (parsed < _bound(col.min, col.type))
            if col.max is not None:
                out |= ok & (parsed > _bound(col.max, col.type))
            if out.any():
                rng = f"[{col.min if col.min is not None else '-inf'}, {col.max if col.max is not None else 'inf'}]"
                findings.append(Finding("column.range", col.severity,
                                        f"{int(out.sum())} value(s) outside {rng}",
                                        col.name, int(out.sum()), _examples(s, out, col)))

        if col.allowed is not None:
            checks += 1
            allowed = {str(a) for a in col.allowed}
            out = ok & ~s.astype(str).isin(allowed)
            if out.any():
                findings.append(Finding("column.allowed", col.severity,
                                        f"{int(out.sum())} value(s) not in the allowed list",
                                        col.name, int(out.sum()), _examples(s, out, col)))

        if col.pattern is not None:
            checks += 1
            rx = re.compile(col.pattern)
            out = ok & ~s.astype(str).map(lambda v: bool(rx.fullmatch(v)))
            if out.any():
                findings.append(Finding("column.pattern", col.severity,
                                        f"{int(out.sum())} value(s) do not match /{col.pattern}/",
                                        col.name, int(out.sum()), _examples(s, out, col)))

        if col.min_length is not None or col.max_length is not None:
            checks += 1
            lens = s.astype(str).str.len()
            out = pd.Series(False, index=s.index)
            if col.min_length is not None:
                out |= present & (lens < col.min_length)
            if col.max_length is not None:
                out |= present & (lens > col.max_length)
            if out.any():
                findings.append(Finding("column.length", col.severity,
                                        f"{int(out.sum())} value(s) with length outside the limits",
                                        col.name, int(out.sum()), _examples(s, out, col)))

        if col.unique:
            checks += 1
            dup = present & s.duplicated(keep=False)
            if dup.any():
                findings.append(Finding("column.unique", col.severity,
                                        f"{int(dup.sum())} row(s) share a value that should be unique",
                                        col.name, int(dup.sum()), _examples(s, dup, col)))

    # Primary key
    if contract.primary_key and all(k in df.columns for k in contract.primary_key):
        checks += 1
        keys = df[contract.primary_key].astype("object")
        keys = keys.where(~keys.astype(str).apply(lambda c: c.str.strip().eq("")), None)
        null_key = keys.isna().any(axis=1)
        dup = ~null_key & keys.duplicated(keep=False)
        bad = null_key | dup
        if bad.any():
            joined = keys.fillna("").astype(str).agg("|".join, axis=1)
            findings.append(Finding("dataset.primary_key", "error",
                                    f"{int(dup.sum())} duplicate and {int(null_key.sum())} empty key(s) "
                                    f"on ({', '.join(contract.primary_key)})",
                                    None, int(bad.sum()), _examples(joined, bad, None)))

    # Row count
    if contract.row_count:
        checks += 1
        lo, hi = contract.row_count.get("min"), contract.row_count.get("max")
        n = len(df)
        if (lo is not None and n < lo) or (hi is not None and n > hi):
            findings.append(Finding("dataset.row_count", "error",
                                    f"{n} rows, expected between {lo if lo is not None else 0} and "
                                    f"{hi if hi is not None else 'any'}"))

    # Freshness
    if contract.freshness and contract.freshness["column"] in parsed_cols:
        checks += 1
        col = contract.freshness["column"]
        latest = parsed_cols[col].dropna().max() if parsed_cols[col].notna().any() else None
        limit = int(contract.freshness["max_age_days"])
        if latest is None or pd.isna(latest):
            findings.append(Finding("dataset.freshness", "error", f"no valid values in '{col}'", col))
        else:
            age = (today - pd.Timestamp(latest).date()).days
            if age > limit:
                findings.append(Finding("dataset.freshness", "error",
                                        f"latest {col} is {pd.Timestamp(latest).date()}, {age} days old "
                                        f"(limit {limit})", col))

    return Report(contract.dataset, contract.version, len(df), checks, findings)
