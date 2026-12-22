"""Automated QA tests for M3 12 Business Questions (SQL vs Python parity)."""

import duckdb
import pandas as pd
from src.config import DB_PATH, PROCESSED_DIR, REPORTS_DIR


def test_all_12_answers_generated():
    ans = pd.read_csv(REPORTS_DIR / "business_answers.csv")
    assert len(ans) == 12
    assert ans["Final answer"].notna().all()


def test_sql_python_parity_on_key_metrics():
    df = pd.read_parquet(PROCESSED_DIR / "orders_clean_delivered.parquet")
    con = duckdb.connect(str(DB_PATH), read_only=True)
    q1_sql = con.execute("SELECT COUNT(*) FROM fact_orders_clean").fetchone()[0]
    assert q1_sql == len(df) == 316981

    post = df[df["since_launch"]]
    py_night_share = 100.0 * post["is_night"].mean()
    sql_night_share = con.execute(
        "SELECT 100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*) FROM fact_orders_clean WHERE since_launch = TRUE"
    ).fetchone()[0]
    assert abs(py_night_share - sql_night_share) < 1e-6

    # Q4 AOV parity
    py_aov = post.groupby("day_night")["gmv"].mean().to_dict()
    sql_aov = dict(con.execute("SELECT day_night, AVG(gmv) FROM fact_orders_clean WHERE since_launch = TRUE GROUP BY day_night").fetchall())
    for k in ("Night", "Day"):
        assert abs(py_aov[k] - sql_aov[k]) < 1e-4

    # Q5 On-time % parity
    py_ot = (post.groupby("day_night")["on_time"].mean() * 100.0).to_dict()
    sql_ot = dict(con.execute("SELECT day_night, 100.0 * COUNT(*) FILTER (WHERE on_time) / COUNT(*) FROM fact_orders_clean WHERE since_launch = TRUE GROUP BY day_night").fetchall())
    for k in ("Night", "Day"):
        assert abs(py_ot[k] - sql_ot[k]) < 1e-4

    # Q9 Refund rate parity
    py_ref = (post.groupby("day_night")["refund_gmv"].sum() / post.groupby("day_night")["gmv"].sum() * 100.0).to_dict()
    sql_ref = dict(con.execute("SELECT day_night, 100.0 * SUM(refund_gmv) / SUM(gmv) FROM fact_orders_clean WHERE since_launch = TRUE GROUP BY day_night").fetchall())
    for k in ("Night", "Day"):
        assert abs(py_ref[k] - sql_ref[k]) < 1e-4
    con.close()
