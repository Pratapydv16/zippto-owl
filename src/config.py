"""Central configuration and constants for Zippto Night Owl analytics."""

from pathlib import Path
import json

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw" / "extracted"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
CHARTS_DIR = OUTPUTS_DIR / "charts"
TABLES_DIR = OUTPUTS_DIR / "tables"
VALIDATION_DIR = OUTPUTS_DIR / "validation"
REPORTS_DIR = PROJECT_ROOT / "reports"
SQL_DIR = PROJECT_ROOT / "sql"

DB_PATH = PROCESSED_DIR / "zippto.duckdb"

LAUNCH_TIMESTAMP_IST = "2026-09-28 00:00:00"
DATASET_START_IST = "2026-08-03 00:00:00"
LAUNCH_DATE = "2026-09-28"
END_DATE = "2026-11-22"
NIGHT_HOURS = (0, 1, 2, 3)  # 00:00 through 03:59 IST

CITY_CANONICAL_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def load_cost_sheet() -> dict:
    """Load cost_sheet.json from raw extracted directory."""
    with open(RAW_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        return json.load(f)


def ensure_directories() -> None:
    """Create all output and processed directories if they do not exist."""
    for d in [PROCESSED_DIR, CHARTS_DIR, TABLES_DIR, VALIDATION_DIR, REPORTS_DIR]:
        d.mkdir(parents=True, exist_ok=True)
