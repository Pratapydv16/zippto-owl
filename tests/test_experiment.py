"""Automated QA tests for M4 Experiment Assignment & Statistical Validity."""

import pandas as pd
from src.config import REPORTS_DIR, TABLES_DIR
from src.ingestion import load_raw_tables


def test_experiment_assignment_uniqueness():
    raw = load_raw_tables()
    exp = raw["experiment_assignment"]
    assert exp["customer_id"].duplicated().sum() == 0
    assert len(exp) == 42000
    assert set(exp["experiment_group"].unique()) == {"free_delivery", "control"}


def test_experiment_outputs_and_novelty():
    itt = pd.read_csv(REPORTS_DIR / "experiment_results.csv")
    nov = pd.read_csv(TABLES_DIR / "experiment_weekly_novelty.csv")
    assert len(itt) == 11
    assert len(nov) == 8
    # Week 8 novelty decay check
    wk8 = nov[nov["post_launch_week"] == 8].iloc[0]
    assert wk8["p_value"] > 0.05
