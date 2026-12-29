"""Run the real DAX measures from the Power BI model and compare them with pandas.

The DAX is translated to SQL (npm package dax-sql) and executed by DuckDB on the
same CSV files that Power BI loads. If a measure is wrong, the test fails.
"""
import json
import shutil
import subprocess
from pathlib import Path

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "powerbi/TeleopDataQuality.SemanticModel/definition"
CSV = {
    "Episodes": "fact_episode", "Issues": "fact_issue", "Date": "dim_date", "Lab": "dim_lab",
    "Scene": "dim_scene", "Action": "dim_action", "Object": "dim_object", "Check": "dim_check",
}
pytestmark = pytest.mark.skipif(shutil.which("node") is None or not (ROOT / "tests/node_modules").exists(), reason="needs node and: npm install --prefix tests")

QUERIES = {
    "total": """EVALUATE ROW("n", [Episode Count], "min", [Clip Minutes], "med", [Median Clip Seconds],
        "ok", [Usable Episodes], "okp", [Usable %], "redo", [Rework Episodes], "quick", [Quick Fix Episodes], "after", [Usable % After Quick Fix], "iss", [Issue Total], "rate", [Issue Rate],
        "idle", [Average Idle Share], "light", [Average Light Level], "delay", [Average Start Delay], "combos", [Task Combinations], "cov", [Coverage %],
        "lim", [Selected Idle Limit], "kept", [Kept % at Limit], "head", [Headline], "col", [Usable Color])""",
    "by_lab": """EVALUATE SUMMARIZECOLUMNS(Lab[Lab], "ok", [Usable %], "diff", [Usable vs All Labs], "rank", [Lab Rank], "col", [Usable Color])""",
    "by_month": """EVALUATE SUMMARIZECOLUMNS('Date'[Month Number], "n", [Episode Count], "prev", [Episodes Previous Month],
        "mom", [Episodes MoM %], "run", [Episodes Running Total], "ok", [Usable %])""",
    "by_check": """EVALUATE SUMMARIZECOLUMNS('Check'[Check], "iss", [Issue Total], "rate", [Issue Rate], "n", [Episode Count], "ok", [Usable %])""",
    "lab_check": """EVALUATE SUMMARIZECOLUMNS(Lab[Lab], 'Check'[Check], "rate", [Issue Rate])""",
    "what_if": """EVALUATE SUMMARIZECOLUMNS('Idle Limit'[Idle Limit %], "kept", [Kept % at Limit])""",
}


@pytest.fixture(scope="module")
def tables():
    return {name: pd.read_csv(ROOT / f"data/processed/{file}.csv") for name, file in CSV.items()}


@pytest.fixture(scope="module")
def dax(tables):
    out = subprocess.run(["node", "dax_to_sql.mjs", str(MODEL)], input=json.dumps(QUERIES), capture_output=True, text=True, encoding="utf-8", cwd=ROOT / "tests")
    assert out.returncode == 0, out.stderr
    con = duckdb.connect()
    for name in CSV:
        con.execute(f"""CREATE TABLE "{name}" AS SELECT * FROM read_csv('{(ROOT / 'data/processed').as_posix()}/{CSV[name]}.csv', header=true)""")
    return {name: con.execute(sql).df() for name, sql in json.loads(out.stdout).items()}


@pytest.fixture(scope="module")
def flat(tables):
    df = tables["Episodes"].merge(tables["Lab"], on="Lab Key").merge(tables["Action"], on="Action Key").merge(tables["Object"], on="Object Key")
    return df.assign(month=pd.to_datetime(df["Date"]).dt.month)


def test_totals(dax, flat, tables):
    r = dax["total"].iloc[0].to_dict()
    assert r["n"] == len(flat) == 1000
    assert r["min"] == pytest.approx(flat["Clip Seconds"].sum() / 60)
    assert r["med"] == pytest.approx(flat["Clip Seconds"].median())
    assert r["ok"] == flat["Usable"].sum()
    assert r["okp"] == pytest.approx(flat["Usable"].mean())
    assert r["redo"] == (flat["Usable"] == 0).sum()
    kinds = tables["Issues"].merge(tables["Check"], on="Check Key").groupby("Episode Key")["Fix Type"].agg(set)
    quick = (kinds == {"Edit"}).sum()
    assert r["quick"] == quick
    assert r["after"] == pytest.approx((flat["Usable"].sum() + quick) / len(flat))
    assert r["iss"] == len(tables["Issues"])
    assert r["rate"] == pytest.approx(1 - flat["Usable"].mean())
    assert r["idle"] == pytest.approx(flat["Idle Share"].mean())
    assert r["light"] == pytest.approx(flat["Light Level"].mean())
    assert r["delay"] == pytest.approx(flat["Idle Start Seconds"].mean())
    combos = len(flat[["Action", "Object"]].drop_duplicates())
    assert (r["combos"], r["cov"]) == (combos, pytest.approx(combos / 100))
    assert r["lim"] == pytest.approx(0.10)
    assert r["kept"] == pytest.approx((flat["Idle Share"] <= 0.10).mean())
    assert r["head"] == "84% of the episodes pass all checks. Most common problem: Unclear instruction."


def test_by_lab(dax, flat):
    got = dax["by_lab"].set_index("Lab")
    want = flat.groupby("Lab")["Usable"].mean()
    pd.testing.assert_series_equal(got["ok"].sort_index(), want.sort_index(), check_names=False)
    pd.testing.assert_series_equal(got["diff"].sort_index(), (want - flat["Usable"].mean()).sort_index(), check_names=False)
    assert got["rank"].sort_index().tolist() == want.rank(ascending=False, method="dense").astype(int).sort_index().tolist()


def test_by_month(dax, flat):
    got = dax["by_month"].set_index("Month Number")
    n = flat.groupby("month").size()
    assert got["n"].dropna().astype(int).to_dict() == n.to_dict()
    assert got.loc[5, "prev"] == n[4]
    assert got.loc[5, "mom"] == pytest.approx(n[5] / n[4] - 1)
    assert got.loc[6, "run"] == n.loc[:6].sum()


def test_by_check(dax, flat, tables):
    got = dax["by_check"].set_index("Check")
    want = tables["Issues"].merge(tables["Check"], on="Check Key").groupby("Check").size()
    assert got["iss"].astype(int).to_dict() == want.to_dict()
    assert got["n"].astype(int).to_dict() == want.to_dict()  # picking a check filters the episodes
    assert (got["rate"] * 1000).round().astype(int).to_dict() == want.to_dict()
    assert got["ok"].nunique() == 1  # Usable % ignores the selected check


def test_lab_check_matrix(dax, flat, tables):
    got = dax["lab_check"].set_index(["Lab", "Check"])["rate"].dropna()
    joined = tables["Issues"].merge(flat, on="Episode Key").merge(tables["Check"], on="Check Key")
    want = joined.groupby(["Lab", "Check"]).size() / flat.groupby("Lab").size()
    pd.testing.assert_series_equal(got[got > 0].sort_index(), want.sort_index(), check_names=False)


def test_what_if_curve(dax, flat):
    got = dax["what_if"].set_index("Idle Limit %")["kept"]
    assert len(got) == 16
    for limit, kept in got.items():
        assert kept == pytest.approx((flat["Idle Share"] <= limit / 100).mean())
