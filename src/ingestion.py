"""Raw data ingestion utilities."""

import pandas as pd
from src.config import RAW_DIR


def load_raw_tables() -> dict[str, pd.DataFrame]:
    """Load all raw CSV tables unmodified from data/raw/extracted."""
    return {
        "orders": pd.read_csv(RAW_DIR / "orders.csv"),
        "customers": pd.read_csv(RAW_DIR / "customers.csv"),
        "stores": pd.read_csv(RAW_DIR / "stores.csv"),
        "riders": pd.read_csv(RAW_DIR / "riders.csv"),
        "experiment_assignment": pd.read_csv(RAW_DIR / "experiment_assignment.csv"),
        "cost_rider_by_hour": pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv"),
    }
