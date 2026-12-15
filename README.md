# contractcheck

Validate data files against a YAML **data contract** before anyone else reads them, and catch contract changes that would break the teams downstream.

[![CI](https://github.com/nikbhtt/contractcheck/actions/workflows/ci.yml/badge.svg)](https://github.com/nikbhtt/contractcheck/actions/workflows/ci.yml)

## The problem

A daily export changes quietly: a new status value shows up, a column starts arriving empty, someone ships `2026-02-30` as a date, or a duplicate order slips in. Finance reports and forecasts built on that file break a day later, and nobody can say who promised what.

A data contract writes the promise down: which columns exist, their types and rules, the primary key, how many rows to expect and how fresh the data must be. `contractcheck` checks every file against that promise in CI or in a pipeline step, and fails with a clear list of what is wrong and where.

## What it checks

| Level | Rules |
|---|---|
| Schema | missing columns, unexpected columns (`allow_extra_columns: false`) |
| Column | `required`, `type` (string, integer, float, boolean, date, datetime), `min` / `max` (numbers and dates), `allowed` values, `pattern` (full match), `min_length` / `max_length`, `unique` |
| Dataset | `primary_key` (single or composite, duplicates and empty parts), `row_count` min/max, `freshness` (latest date no older than N days) |
| Contract change | `contractcheck diff old.yaml new.yaml` lists breaking and compatible changes and checks the major version was bumped |

Every finding says how many rows failed and shows up to five examples with their row numbers. Columns marked `pii: true` have their example values masked (`n***`), so CI logs never show personal data. Rules can be set to `severity: warn` to flag without failing.

## Quick start

```bash
pip install -e ".[parquet]"
contractcheck validate examples/contracts/orders.yaml examples/data/orders_2026-11-30.csv --today 2026-12-01
# orders_daily (contract v1.2): PASSED
# 40 rows, 28 checks, 0 errors, 0 warnings
```

The bad example has nine planted problems and one unusual-but-allowed discount:

```bash
contractcheck validate examples/contracts/orders.yaml examples/data/orders_2026-11-30_bad.csv \
  --today 2026-12-01 --format md --out report.md --junit report.xml
echo $?   # 1
```

See [examples/report_bad.md](examples/report_bad.md) for the Markdown report. The JUnit XML file plugs into the test report view of GitHub Actions, GitLab or Azure DevOps.

Check a proposed contract change:

```bash
contractcheck diff examples/contracts/orders.yaml examples/contracts/orders_v1_3.yaml
# orders_daily: 1.2 -> 1.3: 4 breaking, 1 compatible change(s)
#   BREAKING   status: new allowed values: returned
#   BREAKING   amount: no longer required: empty values may appear
#   BREAKING   discount_pct: column removed
#   COMPATIBLE channel: new column (string)
#   BREAKING   (dataset): breaking changes need a major version bump (1.2 -> 1.3)
```

### Exit codes

| Code | Meaning |
|---|---|
| 0 | data meets the contract / change is compatible |
| 1 | contract broken (errors, or warnings with `--strict`) / change is breaking |
| 2 | usage error, unreadable file or invalid contract |

## A contract

```yaml
dataset: orders_daily
version: "1.2"
owner: data-platform
primary_key: [order_id]
row_count: {min: 10}
freshness: {column: order_date, max_age_days: 2}
allow_extra_columns: false
columns:
  - name: order_id
    type: string
    required: true
    unique: true
    pattern: "ORD-[0-9]{6}"
  - name: customer_email
    type: string
    required: true
    pii: true
  - name: status
    type: string
    allowed: [placed, shipped, delivered, cancelled]
  - name: discount_pct
    type: float
    min: 0
    max: 60
    severity: warn
```

Inputs: `.csv`, `.tsv`, `.parquet` and `.jsonl`.

## Design choices

- **Strict contract loading.** Unknown keys, unknown types, bad regexes and a primary key that names a missing column all fail at load time. A typo like `requird: true` should never mean "check nothing".
- **The validator decides types, not pandas.** CSV and JSON Lines are read as text, so `1.5` in an integer column, `2026-02-30` in a date column or `maybe` in a boolean column is reported instead of silently becoming a float or NaN. Parquet keeps its native types.
- **One finding per rule per column**, with a count and examples, instead of thousands of lines for one bad column.
- **Consumer-first diff.** A change is breaking if a reader relying on the old promise could get data it does not expect: a removed column, a changed type, a rule relaxed (nulls, duplicates, new category values, wider range). Tightening is compatible.
- **Few dependencies.** pandas and PyYAML; pyarrow only for Parquet.

## Tests

29 test cases across contract loading, every rule, the diff logic and the CLI (exit codes, JSON and JUnit output, strict mode, Parquet input). CI runs them on Python 3.10 and 3.12 and also runs the tool on the examples: the good file must pass, the bad file must fail with exactly 9 errors and 1 warning, and the proposed contract change must be flagged as breaking.

```bash
pip install -e ".[dev]"
pytest -q
```

All data in this repository is synthetic.

## License

MIT
