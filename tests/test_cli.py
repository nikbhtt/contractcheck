import json
import xml.etree.ElementTree as ET

import pandas as pd

from contractcheck.cli import main

from .conftest import EX

CONTRACT = str(EX / "contracts" / "orders.yaml")
GOOD = str(EX / "data" / "orders_2026-11-30.csv")
BAD = str(EX / "data" / "orders_2026-11-30_bad.csv")


def test_exit_codes(tmp_path, capsys):
    assert main(["validate", CONTRACT, GOOD, "--today", "2026-12-01"]) == 0
    assert main(["validate", CONTRACT, BAD, "--today", "2026-12-01"]) == 1
    assert main(["validate", str(tmp_path / "nope.yaml"), GOOD]) == 2
    assert main(["diff", CONTRACT, str(EX / "contracts" / "orders_v1_3.yaml")]) == 1
    assert main(["diff", CONTRACT, CONTRACT]) == 0


def test_json_and_junit_output(tmp_path):
    out, junit = tmp_path / "r.json", tmp_path / "r.xml"
    main(["validate", CONTRACT, BAD, "--today", "2026-12-01", "--format", "json",
          "--out", str(out), "--junit", str(junit)])
    data = json.loads(out.read_text())
    assert data["passed"] is False and data["errors"] == 9 and data["warnings"] == 1
    suite = ET.parse(junit).getroot()
    assert suite.get("failures") == "9" and len(suite.findall("testcase")) == 10


def test_strict_mode_fails_on_warnings(tmp_path):
    df = pd.read_csv(GOOD, dtype=str, keep_default_na=False)
    df.loc[0, "discount_pct"] = "70"
    p = tmp_path / "warn.csv"
    df.to_csv(p, index=False)
    assert main(["validate", CONTRACT, str(p), "--today", "2026-12-01"]) == 0
    assert main(["validate", CONTRACT, str(p), "--today", "2026-12-01", "--strict"]) == 1


def test_parquet_input_keeps_native_types(tmp_path):
    df = pd.read_csv(GOOD, dtype=str, keep_default_na=False)
    df["quantity"] = df["quantity"].astype(int)
    df["amount"] = df["amount"].astype(float)
    df["order_date"] = pd.to_datetime(df["order_date"])
    df["discount_pct"] = pd.to_numeric(df["discount_pct"].replace("", None))
    p = tmp_path / "orders.parquet"
    df.to_parquet(p, index=False)
    assert main(["validate", CONTRACT, str(p), "--today", "2026-12-01"]) == 0
