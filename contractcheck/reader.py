"""Read CSV, Parquet or JSON Lines into a DataFrame without guessing types.

Everything is read as text first (CSV/JSONL) so the validator, not pandas,
decides whether "007" is a valid integer or "2026-13-01" is a valid date.
Parquet keeps its own types, which the validator also accepts.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def read_data(path: str | Path) -> pd.DataFrame:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in (".csv", ".txt"):
        return pd.read_csv(p, dtype=str, keep_default_na=False, na_values=[""])
    if suffix == ".tsv":
        return pd.read_csv(p, sep="\t", dtype=str, keep_default_na=False, na_values=[""])
    if suffix in (".parquet", ".pq"):
        return pd.read_parquet(p)
    if suffix in (".jsonl", ".ndjson"):
        return pd.read_json(p, lines=True, dtype=False)
    raise ValueError(f"unsupported file type '{suffix}' (use .csv, .tsv, .parquet or .jsonl)")
