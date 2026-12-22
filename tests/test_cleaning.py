"""Automated QA tests for M1 Data Cleaning & Validation."""

import pandas as pd
from src.config import PROCESSED_DIR, REPORTS_DIR
from src.ingestion import load_raw_tables


def test_no_duplicate_clean_order_ids():
    df = pd.read_parquet(PROCESSED_DIR / "orders_clean_delivered.parquet")
    assert df["order_id"].duplicated().sum() == 0
    assert len(df) == 316981


def test_test_orders_excluded():
    df = pd.read_parquet(PROCESSED_DIR / "orders_clean_delivered.parquet")
    assert df["is_test"].sum() == 0
    assert not df["order_id"].str.startswith("T").any()


def test_timezone_and_night_classification():
    df = pd.read_parquet(PROCESSED_DIR / "orders_clean_delivered.parquet")
    assert ((df["is_night"]) & (~df["since_launch"])).sum() == 0
    night15 = df[df["promo_code"] == "NIGHT15"]
    assert set(night15["hour_ist"].unique()).issubset({0, 1, 2, 3})


def test_refund_reconciliation_and_referential_integrity():
    raw = load_raw_tables()
    df = pd.read_parquet(PROCESSED_DIR / "orders_clean_delivered.parquet")
    ref = pd.read_parquet(PROCESSED_DIR / "orders_refunds.parquet")
    assert abs(df["refund_gmv"].sum() - ref["gmv"].abs().sum()) < 0.01
    assert df["customer_id"].isin(raw["customers"]["customer_id"]).all()
    assert df["store_id"].isin(raw["stores"]["store_id"]).all()
    assert df["rider_id"].isin(raw["riders"]["rider_id"]).all()
    dq = pd.read_csv(REPORTS_DIR / "data_quality_report.csv")
    assert len(dq) >= 7
