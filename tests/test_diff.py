from contractcheck import diff_contracts, load_contract
from contractcheck.contract import parse_contract

from .conftest import EX


def c(version, **col):
    return parse_contract({"dataset": "t", "version": version,
                           "columns": [{"name": "x", "type": "string", **col}]})


def kinds(changes):
    return [(ch.kind, ch.message) for ch in changes]


def test_example_proposal_is_breaking_and_needs_major_bump():
    old = load_contract(EX / "contracts" / "orders.yaml")
    new = load_contract(EX / "contracts" / "orders_v1_3.yaml")
    ch = diff_contracts(old, new)
    breaking = {(x.column, x.message) for x in ch if x.kind == "breaking"}
    assert ("status", "new allowed values: returned") in breaking
    assert ("amount", "no longer required: empty values may appear") in breaking
    assert ("discount_pct", "column removed") in breaking
    assert any("major version bump" in m for _, m in breaking)
    assert [(x.column, x.kind) for x in ch if x.column == "channel"] == [("channel", "compatible")]


def test_tightening_is_compatible():
    ch = diff_contracts(c("1.0", allowed=["a", "b", "c"], max_length=10),
                        c("1.1", allowed=["a", "b"], max_length=5, required=True))
    assert all(x.kind == "compatible" for x in ch)


def test_relaxing_a_range_is_breaking():
    old = parse_contract({"dataset": "t", "version": "1.0", "columns": [{"name": "n", "type": "float", "min": 0, "max": 10}]})
    new = parse_contract({"dataset": "t", "version": "2.0", "columns": [{"name": "n", "type": "float", "min": -5, "max": 10}]})
    assert kinds(diff_contracts(old, new)) == [("breaking", "minimum relaxed from 0 to -5")]


def test_major_bump_satisfies_the_version_rule():
    ch = diff_contracts(c("1.4", allowed=["a"]), c("2.0", allowed=["a", "b"]))
    assert kinds(ch) == [("breaking", "new allowed values: b")]


def test_identical_contracts_have_no_changes():
    assert diff_contracts(c("1.0", pattern="[a-z]+"), c("1.0", pattern="[a-z]+")) == []
