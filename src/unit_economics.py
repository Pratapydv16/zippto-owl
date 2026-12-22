"""Comprehensive M2 Unit Economics model for Zippto Night Owl."""

import duckdb
import pandas as pd
from src.config import DB_PATH, REPORTS_DIR, TABLES_DIR, ensure_directories


def _aggregate_econ(con: duckdb.DuckDBPyConnection, group_expr: str, group_alias: str, where_clause: str = "1=1", include_store_night_fixed: bool = False, store_night_join_col: str | None = None) -> pd.DataFrame:
    """Aggregate unit economics with optional full store-night fixed cost inclusion."""
    if not include_store_night_fixed:
        sql = f"""
        SELECT
            {group_expr} AS {group_alias},
            COUNT(*) AS orders,
            ROUND(SUM(gmv), 2) AS total_gmv,
            ROUND(SUM(discount), 2) AS total_discounts,
            ROUND(SUM(delivery_fee), 2) AS total_delivery_fee,
            ROUND(SUM(refund_gmv), 2) AS total_refund_gmv,
            ROUND(SUM(net_revenue), 2) AS total_net_revenue,
            ROUND(SUM(rider_cost_per_order), 2) AS total_rider_cost,
            ROUND(SUM(packaging_cost_per_order), 2) AS total_packaging_cost,
            ROUND(SUM(allocated_night_store_cost), 2) AS total_night_store_cost,
            ROUND(SUM(contribution_margin_inr), 2) AS total_contribution_inr,
            ROUND(SUM(contribution_margin_inr) / COUNT(*), 2) AS cm_per_order,
            ROUND(100.0 * SUM(contribution_margin_inr) / NULLIF(SUM(net_revenue), 0), 2) AS cm_pct_of_net_rev,
            ROUND(SUM(contribution_margin_refund_adj_inr), 2) AS total_cm_refund_adj_inr,
            ROUND(SUM(contribution_margin_refund_adj_inr) / COUNT(*), 2) AS cm_refund_adj_per_order
        FROM vw_order_unit_economics
        WHERE {where_clause}
        GROUP BY {group_expr}
        ORDER BY {group_alias};
        """
        return con.execute(sql).df()

    # Include zero-order store-nights via fact_store_nights
    sn_col = store_night_join_col or group_alias
    sql = f"""
    WITH ord AS (
        SELECT
            {group_expr} AS grp_key,
            COUNT(*) AS orders,
            SUM(gmv) AS total_gmv,
            SUM(discount) AS total_discounts,
            SUM(delivery_fee) AS total_delivery_fee,
            SUM(refund_gmv) AS total_refund_gmv,
            SUM(net_revenue) AS total_net_revenue,
            SUM(net_revenue_refund_adj) AS total_net_revenue_refund_adj,
            SUM(rider_cost_per_order) AS total_rider_cost,
            SUM(packaging_cost_per_order) AS total_packaging_cost
        FROM vw_order_unit_economics
        WHERE {where_clause}
        GROUP BY {group_expr}
    ),
    sn AS (
        SELECT
            {sn_col} AS grp_key,
            COUNT(*) AS store_nights,
            COUNT(*) FILTER (WHERE night_orders = 0) AS zero_order_store_nights,
            SUM(store_night_cost_inr) AS total_night_store_cost
        FROM fact_store_nights
        GROUP BY {sn_col}
    )
    SELECT
        COALESCE(ord.grp_key, sn.grp_key) AS {group_alias},
        COALESCE(ord.orders, 0) AS orders,
        COALESCE(sn.store_nights, 0) AS store_nights,
        COALESCE(sn.zero_order_store_nights, 0) AS zero_order_store_nights,
        ROUND(COALESCE(ord.total_gmv, 0), 2) AS total_gmv,
        ROUND(COALESCE(ord.total_discounts, 0), 2) AS total_discounts,
        ROUND(COALESCE(ord.total_delivery_fee, 0), 2) AS total_delivery_fee,
        ROUND(COALESCE(ord.total_refund_gmv, 0), 2) AS total_refund_gmv,
        ROUND(COALESCE(ord.total_net_revenue, 0), 2) AS total_net_revenue,
        ROUND(COALESCE(ord.total_rider_cost, 0), 2) AS total_rider_cost,
        ROUND(COALESCE(ord.total_packaging_cost, 0), 2) AS total_packaging_cost,
        ROUND(COALESCE(sn.total_night_store_cost, 0), 2) AS total_night_store_cost,
        ROUND(COALESCE(ord.total_net_revenue, 0) - COALESCE(ord.total_rider_cost, 0) - COALESCE(ord.total_packaging_cost, 0) - COALESCE(sn.total_night_store_cost, 0), 2) AS total_contribution_inr,
        ROUND((COALESCE(ord.total_net_revenue, 0) - COALESCE(ord.total_rider_cost, 0) - COALESCE(ord.total_packaging_cost, 0) - COALESCE(sn.total_night_store_cost, 0)) / NULLIF(ord.orders, 0), 2) AS cm_per_order,
        ROUND(100.0 * (COALESCE(ord.total_net_revenue, 0) - COALESCE(ord.total_rider_cost, 0) - COALESCE(ord.total_packaging_cost, 0) - COALESCE(sn.total_night_store_cost, 0)) / NULLIF(ord.total_net_revenue, 0), 2) AS cm_pct_of_net_rev,
        ROUND(COALESCE(ord.total_net_revenue_refund_adj, 0) - COALESCE(ord.total_rider_cost, 0) - COALESCE(ord.total_packaging_cost, 0) - COALESCE(sn.total_night_store_cost, 0), 2) AS total_cm_refund_adj_inr,
        ROUND((COALESCE(ord.total_net_revenue_refund_adj, 0) - COALESCE(ord.total_rider_cost, 0) - COALESCE(ord.total_packaging_cost, 0) - COALESCE(sn.total_night_store_cost, 0)) / NULLIF(ord.orders, 0), 2) AS cm_refund_adj_per_order
    FROM ord
    FULL OUTER JOIN sn ON ord.grp_key = sn.grp_key
    ORDER BY {group_alias};
    """
    return con.execute(sql).df()


def run_unit_economics() -> dict[str, pd.DataFrame]:
    """Run all unit economics cuts and save CSVs."""
    ensure_directories()
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # 1. Store-night audit
    sn_summary = con.execute("""
        SELECT
            city,
            COUNT(DISTINCT store_id) AS night_stores,
            COUNT(*) AS total_store_nights,
            COUNT(*) FILTER (WHERE night_orders = 0) AS zero_order_store_nights,
            ROUND(AVG(night_orders), 2) AS avg_orders_per_store_night,
            ROUND(SUM(store_night_cost_inr), 2) AS total_store_night_cost_inr
        FROM fact_store_nights
        GROUP BY city
        ORDER BY city;
    """).df()

    # 2. Night vs Day since launch (including full store-night fixed cost on Night)
    night_vs_day = con.execute("""
        WITH ord AS (
            SELECT
                day_night,
                COUNT(*) AS orders,
                SUM(gmv) AS total_gmv,
                SUM(discount) AS total_discounts,
                SUM(delivery_fee) AS total_delivery_fee,
                SUM(refund_gmv) AS total_refund_gmv,
                SUM(net_revenue) AS total_net_revenue,
                SUM(net_revenue_refund_adj) AS total_net_revenue_refund_adj,
                SUM(rider_cost_per_order) AS total_rider_cost,
                SUM(packaging_cost_per_order) AS total_packaging_cost
            FROM vw_order_unit_economics
            WHERE since_launch = TRUE
            GROUP BY day_night
        ),
        sn AS (
            SELECT SUM(store_night_cost_inr) AS total_night_store_cost FROM fact_store_nights
        )
        SELECT
            ord.day_night AS segment,
            ord.orders,
            ROUND(ord.total_gmv, 2) AS total_gmv,
            ROUND(ord.total_discounts, 2) AS total_discounts,
            ROUND(ord.total_delivery_fee, 2) AS total_delivery_fee,
            ROUND(ord.total_refund_gmv, 2) AS total_refund_gmv,
            ROUND(ord.total_net_revenue, 2) AS total_net_revenue,
            ROUND(ord.total_rider_cost, 2) AS total_rider_cost,
            ROUND(ord.total_packaging_cost, 2) AS total_packaging_cost,
            ROUND(CASE WHEN ord.day_night = 'Night' THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_night_store_cost,
            ROUND(ord.total_net_revenue - ord.total_rider_cost - ord.total_packaging_cost - CASE WHEN ord.day_night = 'Night' THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_contribution_inr,
            ROUND((ord.total_net_revenue - ord.total_rider_cost - ord.total_packaging_cost - CASE WHEN ord.day_night = 'Night' THEN sn.total_night_store_cost ELSE 0.0 END) / ord.orders, 2) AS cm_per_order,
            ROUND(100.0 * (ord.total_net_revenue - ord.total_rider_cost - ord.total_packaging_cost - CASE WHEN ord.day_night = 'Night' THEN sn.total_night_store_cost ELSE 0.0 END) / ord.total_net_revenue, 2) AS cm_pct_of_net_rev,
            ROUND(ord.total_net_revenue_refund_adj - ord.total_rider_cost - ord.total_packaging_cost - CASE WHEN ord.day_night = 'Night' THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_refund_adj_inr,
            ROUND((ord.total_net_revenue_refund_adj - ord.total_rider_cost - ord.total_packaging_cost - CASE WHEN ord.day_night = 'Night' THEN sn.total_night_store_cost ELSE 0.0 END) / ord.orders, 2) AS cm_refund_adj_per_order
        FROM ord CROSS JOIN sn
        ORDER BY ord.day_night DESC;
    """).df()

    # 3. Hourly (since launch)
    by_hour = _aggregate_econ(con, "hour_ist", "hour_ist", "since_launch = TRUE", include_store_night_fixed=False)

    # 4. City (Night since launch, with full store-night fixed cost)
    by_city_night = _aggregate_econ(con, "city_clean", "city", "since_launch = TRUE AND is_night = TRUE", include_store_night_fixed=True, store_night_join_col="city")

    # 5. City x Day/Night (since launch, with full store-night fixed cost on Night)
    by_city_day = _aggregate_econ(con, "city_clean", "city", "since_launch = TRUE AND is_night = FALSE", include_store_night_fixed=False)
    by_city_night_tag = by_city_night.copy()
    by_city_night_tag.insert(1, "day_night", "Night")
    by_city_day_tag = by_city_day.copy()
    by_city_day_tag.insert(1, "day_night", "Day")
    by_city_day_tag["store_nights"] = 0
    by_city_day_tag["zero_order_store_nights"] = 0
    by_city_day_night = pd.concat([by_city_night_tag, by_city_day_tag], ignore_index=True)

    # 6. Store (Night since launch, with full store-night fixed cost)
    by_store_night = _aggregate_econ(con, "store_id", "store_id", "since_launch = TRUE AND is_night = TRUE", include_store_night_fixed=True, store_night_join_col="store_id")

    # 7. Week (1..16, all orders; and 9..16 night only)
    by_week_all = _aggregate_econ(con, "week_num", "week_num", "1=1", include_store_night_fixed=False)
    by_week_night = _aggregate_econ(con, "week_num", "week_num", "since_launch = TRUE AND is_night = TRUE", include_store_night_fixed=False)

    # 8. Experiment group (since launch Night, and since launch All)
    by_exp_night = _aggregate_econ(con, "experiment_group", "experiment_group", "since_launch = TRUE AND is_night = TRUE", include_store_night_fixed=False)
    by_exp_all = _aggregate_econ(con, "experiment_group", "experiment_group", "since_launch = TRUE", include_store_night_fixed=False)

    # Save tables
    sn_summary.to_csv(TABLES_DIR / "store_night_audit.csv", index=False)
    night_vs_day.to_csv(REPORTS_DIR / "unit_economics.csv", index=False)
    by_hour.to_csv(TABLES_DIR / "ue_by_hour.csv", index=False)
    by_city_night.to_csv(TABLES_DIR / "ue_by_city_night.csv", index=False)
    by_city_day_night.to_csv(TABLES_DIR / "ue_by_city_day_night.csv", index=False)
    by_store_night.to_csv(TABLES_DIR / "ue_by_store_night.csv", index=False)
    by_week_all.to_csv(TABLES_DIR / "ue_by_week_all.csv", index=False)
    by_week_night.to_csv(TABLES_DIR / "ue_by_week_night.csv", index=False)
    by_exp_night.to_csv(TABLES_DIR / "ue_by_exp_night.csv", index=False)
    by_exp_all.to_csv(TABLES_DIR / "ue_by_exp_all.csv", index=False)

    con.close()
    return {
        "sn_summary": sn_summary,
        "night_vs_day": night_vs_day,
        "by_hour": by_hour,
        "by_city_night": by_city_night,
        "by_city_day_night": by_city_day_night,
        "by_store_night": by_store_night,
        "by_week_all": by_week_all,
        "by_week_night": by_week_night,
        "by_exp_night": by_exp_night,
    }


if __name__ == "__main__":
    res = run_unit_economics()
    print("=== STORE-NIGHT AUDIT ===")
    print(res["sn_summary"].to_string(index=False))
    print("\n=== NIGHT VS DAY (SINCE LAUNCH) ===")
    print(res["night_vs_day"].to_string(index=False))
    print("\n=== CITY NIGHT UNIT ECONOMICS (SINCE LAUNCH) ===")
    print(res["by_city_night"].to_string(index=False))
