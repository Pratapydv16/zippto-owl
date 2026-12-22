"""Automated QA tests for M2 Unit Economics & Store-Night Cost Allocation."""

import duckdb
import pandas as pd
from src.config import DB_PATH, REPORTS_DIR, load_cost_sheet


def test_store_nights_and_cost_reconciliation():
    cost = load_cost_sheet()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    sn = con.execute("SELECT COUNT(*), SUM(store_night_cost_inr) FROM fact_store_nights").fetchone()
    con.close()
    assert sn[0] == 16 * 56  # 16 night-enabled stores x 56 nights
    assert abs(float(sn[1]) - 16 * 56 * cost["night_store_cost_per_store_per_night_inr"]) < 0.01

    ue = pd.read_csv(REPORTS_DIR / "unit_economics.csv")
    night = ue[ue["segment"] == "Night"].iloc[0]
    assert abs(night["total_night_store_cost"] - 2060800.0) < 0.01
    assert night["cm_per_order"] < 0
