"""Automated data validation checks."""

import pandas as pd
from src.config import PROCESSED_DIR, VALIDATION_DIR, ensure_directories
from src.ingestion import load_raw_tables


def run_data_validations() -> pd.DataFrame:
    """Verify integrity of cleaned datasets against raw data and business rules."""
    ensure_directories()
    raw = load_raw_tables()
    delivered = pd.read_parquet(PROCESSED_DIR / "orders_clean_delivered.parquet")
    refunds = pd.read_parquet(PROCESSED_DIR / "orders_refunds.parquet")
    customers = raw["customers"]
    stores = raw["stores"]
    riders = raw["riders"]
    exp = raw["experiment_assignment"]

    checks = [
        ("No duplicate clean order_ids", int(delivered["order_id"].duplicated().sum()) == 0, int(delivered["order_id"].duplicated().sum())),
        ("Zero test orders in clean delivered", int(delivered["is_test"].sum()) == 0, int(delivered["is_test"].sum())),
        ("Only DELIVERED status in clean delivered", int((delivered["status"] != "DELIVERED").sum()) == 0, int((delivered["status"] != "DELIVERED").sum())),
        ("Zero negative GMV in clean delivered", int((delivered["gmv"] <= 0).sum()) == 0, int((delivered["gmv"] <= 0).sum())),
        ("Zero null delivered_minutes in clean delivered", int(delivered["delivered_minutes"].isna().sum()) == 0, int(delivered["delivered_minutes"].isna().sum())),
        ("Zero unmapped cities", int(delivered["city_clean"].isna().sum()) == 0, int(delivered["city_clean"].isna().sum())),
        ("All customers exist in customers.csv", int((~delivered["customer_id"].isin(customers["customer_id"])).sum()) == 0, int((~delivered["customer_id"].isin(customers["customer_id"])).sum())),
        ("All stores exist in stores.csv", int((~delivered["store_id"].isin(stores["store_id"])).sum()) == 0, int((~delivered["store_id"].isin(stores["store_id"])).sum())),
        ("All riders exist in riders.csv", int((~delivered["rider_id"].isin(riders["rider_id"])).sum()) == 0, int((~delivered["rider_id"].isin(riders["rider_id"])).sum())),
        ("All customers have experiment_group", int(delivered["experiment_group"].isna().sum()) == 0, int(delivered["experiment_group"].isna().sum())),
        ("Zero night orders before launch", int(((delivered["is_night"]) & (~delivered["since_launch"])).sum()) == 0, int(((delivered["is_night"]) & (~delivered["since_launch"])).sum())),
        ("Zero night orders on non-night-enabled stores", int(((delivered["is_night"]) & (~delivered["night_enabled"])).sum()) == 0, int(((delivered["is_night"]) & (~delivered["night_enabled"])).sum())),
        ("Refunded GMV matches negative refund rows", abs(float(delivered["refund_gmv"].sum()) - float(refunds["gmv"].abs().sum())) < 0.01, round(abs(float(delivered["refund_gmv"].sum()) - float(refunds["gmv"].abs().sum())), 4)),
        ("Unique experiment assignment per customer", int(exp["customer_id"].duplicated().sum()) == 0, int(exp["customer_id"].duplicated().sum())),
    ]

    val_df = pd.DataFrame(checks, columns=["check_name", "passed", "observed_value"])
    val_df.to_csv(VALIDATION_DIR / "cleaning_validation.csv", index=False)
    return val_df


if __name__ == "__main__":
    df = run_data_validations()
    print(df.to_string(index=False))
