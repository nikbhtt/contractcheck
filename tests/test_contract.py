import pytest

from contractcheck.contract import ContractError, parse_contract

BASE = {"dataset": "d", "version": "1.0", "columns": [{"name": "id", "type": "integer"}]}


def with_cols(*cols, **extra):
    return {**BASE, "columns": list(cols), **extra}


def test_minimal_contract_loads():
    c = parse_contract(BASE)
    assert c.dataset == "d" and c.columns[0].type == "integer"
    assert c.columns[0].severity == "error"


def test_example_contract_loads(contract):
    assert contract.primary_key == ["order_id"]
    assert contract.column("customer_email").pii is True
    assert contract.column("discount_pct").severity == "warn"


@pytest.mark.parametrize("bad, msg", [
    (with_cols({"name": "id", "type": "int"}), "type must be one of"),
    (with_cols({"name": "id", "type": "integer", "requird": True}), "unknown keys"),
    (with_cols({"name": "id", "type": "integer"}, {"name": "id", "type": "string"}), "duplicate column"),
    (with_cols({"name": "id", "type": "string", "pattern": "("}), "invalid pattern"),
    (with_cols({"name": "id", "type": "integer"}, primary_key=["missing"]), "primary_key column"),
    (with_cols({"name": "id", "type": "integer"}, freshness={"column": "id", "max_age_days": 1}), "freshness column"),
    ({"dataset": "d", "columns": [{"name": "id", "type": "integer"}]}, "missing 'version'"),
    ({**BASE, "colums": []}, "unknown keys"),
])
def test_invalid_contracts_fail_loudly(bad, msg):
    with pytest.raises(ContractError, match=msg):
        parse_contract(bad)
