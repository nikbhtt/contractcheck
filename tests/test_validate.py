from contractcheck import validate
from contractcheck.contract import parse_contract

from .conftest import TODAY, frame


def checks(report):
    return {(f.check, f.column) for f in report.findings}


def test_good_file_passes(contract, good_df):
    r = validate(good_df, contract, today=TODAY)
    assert r.passed and r.findings == []
    assert r.rows == 40 and r.checks_run >= 20


def test_every_planted_problem_is_found(contract, bad_df):
    r = validate(bad_df, contract, today=TODAY)
    assert not r.passed
    assert checks(r) == {
        ("column.unique", "order_id"), ("dataset.primary_key", None),
        ("column.pattern", "customer_email"), ("column.type", "order_date"),
        ("column.allowed", "status"), ("column.type", "quantity"),
        ("column.required", "amount"), ("column.range", "amount"),
        ("column.allowed", "currency"), ("column.range", "discount_pct"),
    }
    # the over-60% discount is only a warning
    assert [(f.check, f.column) for f in r.warnings] == [("column.range", "discount_pct")]
    assert len(r.errors) == 9


def test_examples_point_at_the_right_rows(contract, bad_df):
    r = validate(bad_df, contract, today=TODAY)
    by = {(f.check, f.column): f for f in r.findings}
    assert by[("column.type", "order_date")].examples == [{"row": 9, "value": "2026-02-30"}]
    assert by[("column.allowed", "currency")].examples[0]["row"] == 24


def test_pii_values_are_masked_in_examples(contract, bad_df):
    r = validate(bad_df, contract, today=TODAY)
    f = next(f for f in r.findings if f.column == "customer_email")
    assert f.examples == [{"row": 6, "value": "n***"}]


def test_missing_and_extra_columns(contract, good_df):
    df = good_df.drop(columns=["currency"]).assign(notes="x")
    r = validate(df, contract, today=TODAY)
    assert ("schema.missing_column", "currency") in checks(r)
    assert ("schema.extra_columns", None) in checks(r)


def test_stale_data_fails_freshness(contract, good_df):
    from datetime import date
    r = validate(good_df, contract, today=date(2026, 12, 9))
    f = next(f for f in r.findings if f.check == "dataset.freshness")
    assert "9 days old" in f.message


def test_row_count_minimum(contract, good_df):
    r = validate(good_df.head(5), contract, today=TODAY)
    assert ("dataset.row_count", None) in checks(r)


def test_types_are_strict_but_fair():
    c = parse_contract({"dataset": "t", "version": "1", "columns": [
        {"name": "i", "type": "integer"}, {"name": "b", "type": "boolean"},
        {"name": "ts", "type": "datetime"}]})
    df = frame(i=["1", "007", "-3", "1.0", "1.5", "x"],
               b=["true", "No", "1", "0", "Y", "maybe"],
               ts=["2026-12-01T10:00:00Z", "2026-12-01 10:00", "2026-12-01", "2026-12-01T25:00", "", "yesterday"])
    r = validate(df, c, today=TODAY)
    by = {f.column: f for f in r.findings}
    assert [e["value"] for e in by["i"].examples] == ["1.5", "x"]
    assert [e["value"] for e in by["b"].examples] == ["maybe"]
    assert [e["value"] for e in by["ts"].examples] == ["2026-12-01T25:00", "yesterday"]


def test_composite_primary_key_with_empty_part():
    c = parse_contract({"dataset": "t", "version": "1", "primary_key": ["a", "b"], "columns": [
        {"name": "a", "type": "string"}, {"name": "b", "type": "string"}]})
    df = frame(a=["x", "x", "y", "z"], b=["1", "1", "1", ""])
    r = validate(df, c, today=TODAY)
    f = next(f for f in r.findings if f.check == "dataset.primary_key")
    assert f.failing_rows == 3
    assert "2 duplicate and 1 empty" in f.message


def test_date_range_and_length_rules():
    c = parse_contract({"dataset": "t", "version": "1", "columns": [
        {"name": "d", "type": "date", "min": "2024-01-01", "max": "2026-12-31"},
        {"name": "code", "type": "string", "min_length": 2, "max_length": 3}]})
    df = frame(d=["2023-12-31", "2025-06-01", "2027-01-01"], code=["A", "AB", "ABCD"])
    r = validate(df, c, today=TODAY)
    by = {(f.check, f.column): f for f in r.findings}
    assert by[("column.range", "d")].failing_rows == 2
    assert by[("column.length", "code")].failing_rows == 2
