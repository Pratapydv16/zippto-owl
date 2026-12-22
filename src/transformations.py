"""Build the DuckDB analytical database from raw and cleaned tables."""

import duckdb
import pandas as pd
from src.config import (
    DB_PATH,
    END_DATE,
    LAUNCH_DATE,
    PROCESSED_DIR,
    RAW_DIR,
    ensure_directories,
    load_cost_sheet,
)


def build_duckdb_database() -> None:
    """Create and populate zippto.duckdb with raw, cleaned, dimension, and store-night tables."""
    ensure_directories()
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    cost_sheet = load_cost_sheet()

    # Load raw tables
    con.execute(f"CREATE TABLE raw_orders AS SELECT * FROM read_csv_auto('{RAW_DIR.as_posix()}/orders.csv', header=true, types={{'created_at': 'VARCHAR'}});")
    con.execute(f"CREATE TABLE dim_customers AS SELECT * FROM read_csv_auto('{RAW_DIR.as_posix()}/customers.csv', header=true);")
    con.execute(f"CREATE TABLE dim_stores AS SELECT * FROM read_csv_auto('{RAW_DIR.as_posix()}/stores.csv', header=true);")
    con.execute(f"CREATE TABLE dim_riders AS SELECT * FROM read_csv_auto('{RAW_DIR.as_posix()}/riders.csv', header=true);")
    con.execute(f"CREATE TABLE fact_experiment_assignment AS SELECT * FROM read_csv_auto('{RAW_DIR.as_posix()}/experiment_assignment.csv', header=true);")
    con.execute(f"CREATE TABLE cost_rider_by_hour AS SELECT * FROM read_csv_auto('{RAW_DIR.as_posix()}/cost_rider_by_hour.csv', header=true);")

    # Cost parameters table
    cost_df = pd.DataFrame([{
        "gross_margin_on_goods": float(cost_sheet["gross_margin_on_goods"]),
        "packaging_cost_per_order": float(cost_sheet["packaging_cost_per_order"]),
        "night_store_cost_per_store_per_night_inr": float(cost_sheet["night_store_cost_per_store_per_night_inr"]),
    }])
    con.register("cost_df_view", cost_df)
    con.execute("CREATE TABLE cost_parameters AS SELECT * FROM cost_df_view;")

    # Cleaned tables from parquet
    con.execute(f"CREATE TABLE fact_orders_clean AS SELECT * FROM read_parquet('{(PROCESSED_DIR / 'orders_clean_delivered.parquet').as_posix()}');")
    con.execute(f"CREATE TABLE fact_refunds_clean AS SELECT * FROM read_parquet('{(PROCESSED_DIR / 'orders_refunds.parquet').as_posix()}');")
    con.execute(f"CREATE TABLE fact_cancelled_clean AS SELECT * FROM read_parquet('{(PROCESSED_DIR / 'orders_cancelled.parquet').as_posix()}');")

    # Build complete store-night calendar (16 night-enabled stores x 56 nights since launch)
    con.execute(f"""
        CREATE TABLE fact_store_nights AS
        WITH nights AS (
            SELECT CAST(range AS DATE) AS night_date
            FROM range(DATE '{LAUNCH_DATE}', DATE '{END_DATE}' + INTERVAL 1 DAY, INTERVAL 1 DAY)
        ),
        night_stores AS (
            SELECT store_id, city
            FROM dim_stores
            WHERE night_enabled = TRUE
        ),
        night_orders_agg AS (
            SELECT
                store_id,
                CAST(date_ist AS DATE) AS night_date,
                COUNT(*) AS night_orders,
                SUM(gmv) AS night_gmv,
                SUM(discount) AS night_discount,
                SUM(delivery_fee) AS night_delivery_fee,
                SUM(refund_gmv) AS night_refund_gmv
            FROM fact_orders_clean
            WHERE is_night = TRUE AND since_launch = TRUE
            GROUP BY store_id, CAST(date_ist AS DATE)
        )
        SELECT
            ns.store_id,
            ns.city,
            n.night_date,
            COALESCE(noa.night_orders, 0) AS night_orders,
            COALESCE(noa.night_gmv, 0.0) AS night_gmv,
            COALESCE(noa.night_discount, 0.0) AS night_discount,
            COALESCE(noa.night_delivery_fee, 0.0) AS night_delivery_fee,
            COALESCE(noa.night_refund_gmv, 0.0) AS night_refund_gmv,
            {float(cost_sheet["night_store_cost_per_store_per_night_inr"])} AS store_night_cost_inr,
            CASE WHEN COALESCE(noa.night_orders, 0) > 0
                 THEN {float(cost_sheet["night_store_cost_per_store_per_night_inr"])} / noa.night_orders
                 ELSE NULL END AS allocated_cost_per_order
        FROM night_stores ns
        CROSS JOIN nights n
        LEFT JOIN night_orders_agg noa
            ON ns.store_id = noa.store_id AND n.night_date = noa.night_date
        ORDER BY n.night_date, ns.store_id;
    """)

    # Order-level enriched view with unit economics (excluding zero-order store-night fixed cost which is in fact_store_nights)
    con.execute("""
        CREATE VIEW vw_order_unit_economics AS
        SELECT
            o.*,
            cp.gross_margin_on_goods,
            cp.packaging_cost_per_order,
            cr.rider_cost_per_order,
            (cp.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
            (cp.gross_margin_on_goods * (o.net_gmv - o.discount) + o.delivery_fee) AS net_revenue_refund_adj,
            CASE WHEN o.is_night AND o.since_launch
                 THEN sn.allocated_cost_per_order
                 ELSE 0.0 END AS allocated_night_store_cost,
            (cp.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee)
                - cr.rider_cost_per_order
                - cp.packaging_cost_per_order
                - CASE WHEN o.is_night AND o.since_launch THEN sn.allocated_cost_per_order ELSE 0.0 END
                AS contribution_margin_inr,
            (cp.gross_margin_on_goods * (o.net_gmv - o.discount) + o.delivery_fee)
                - cr.rider_cost_per_order
                - cp.packaging_cost_per_order
                - CASE WHEN o.is_night AND o.since_launch THEN sn.allocated_cost_per_order ELSE 0.0 END
                AS contribution_margin_refund_adj_inr
        FROM fact_orders_clean o
        CROSS JOIN cost_parameters cp
        JOIN cost_rider_by_hour cr ON o.hour_ist = cr.hour
        LEFT JOIN fact_store_nights sn
            ON o.store_id = sn.store_id
           AND CAST(o.date_ist AS DATE) = sn.night_date
           AND o.is_night = TRUE
           AND o.since_launch = TRUE;
    """)

    con.close()
    print(f"DuckDB database built at {DB_PATH}")


if __name__ == "__main__":
    build_duckdb_database()
