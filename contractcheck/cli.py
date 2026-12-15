"""Command line: `contractcheck validate` and `contractcheck diff`.

Exit codes are meant for CI:
  0  everything passed
  1  the data broke the contract, or the contract change is breaking
  2  usage error, unreadable file or invalid contract
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .contract import ContractError, load_contract
from .diff import diff_contracts
from .reader import read_data
from .report import FORMATS, to_junit
from .validate import validate


def _validate(args) -> int:
    contract = load_contract(args.contract)
    today = date.fromisoformat(args.today) if args.today else None
    worst = 0
    for path in args.data:
        report = validate(read_data(path), contract, today=today)
        text = FORMATS[args.format](report)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        if args.junit:
            Path(args.junit).write_text(to_junit(report), encoding="utf-8")
        if not report.passed or (args.strict and report.warnings):
            worst = 1
    return worst


def _diff(args) -> int:
    old, new = load_contract(args.old), load_contract(args.new)
    changes = diff_contracts(old, new)
    breaking = [c for c in changes if c.kind == "breaking"]
    print(f"{old.dataset}: {old.version} -> {new.version}: "
          f"{len(breaking)} breaking, {len(changes) - len(breaking)} compatible change(s)")
    for c in changes:
        print(f"  {c.kind.upper():10} {c.column or '(dataset)'}: {c.message}")
    return 1 if breaking else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="contractcheck", description="Validate data files against YAML data contracts.")
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check data files against a contract")
    v.add_argument("contract")
    v.add_argument("data", nargs="+")
    v.add_argument("--format", choices=sorted(FORMATS), default="text")
    v.add_argument("--out", help="write the report to this file")
    v.add_argument("--junit", help="also write JUnit XML for CI test reports")
    v.add_argument("--strict", action="store_true", help="fail on warnings too")
    v.add_argument("--today", help="override today's date for freshness checks (YYYY-MM-DD)")
    d = sub.add_parser("diff", help="list breaking and compatible changes between two contract versions")
    d.add_argument("old")
    d.add_argument("new")
    args = p.parse_args(argv)
    try:
        return _validate(args) if args.cmd == "validate" else _diff(args)
    except (ContractError, ValueError, FileNotFoundError, OSError) as e:
        print(f"contractcheck: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
