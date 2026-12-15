from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from contractcheck import load_contract
from contractcheck.reader import read_data

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
TODAY = date(2026, 12, 1)


@pytest.fixture
def contract():
    return load_contract(EX / "contracts" / "orders.yaml")


@pytest.fixture
def good_df():
    return read_data(EX / "data" / "orders_2026-11-30.csv")


@pytest.fixture
def bad_df():
    return read_data(EX / "data" / "orders_2026-11-30_bad.csv")


def frame(**cols):
    return pd.DataFrame({k: pd.Series(v, dtype="object") for k, v in cols.items()})
