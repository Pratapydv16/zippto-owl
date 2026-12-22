"""Compute and export the 12 mandatory business questions via executable DuckDB SQL."""

import duckdb
import pandas as pd
from src.config import DB_PATH, REPORTS_DIR, TABLES_DIR, ensure_directories

QUESTIONS_SQL = [
    {
        "question_number": 1,
        "business_question": "Number of cleaned delivered orders across all 16 weeks",
        "definition": "Unique non-test orders with status='DELIVERED' across all 16 weeks (2026-08-03 to 2026-11-22 IST).",
        "sql": """
SELECT COUNT(*) AS cleaned_delivered_orders
FROM fact_orders_clean;
""".strip(),
    },
    {
        "question_number": 2,
        "business_question": "Net GMV (GMV minus refunds) by city since launch, ranked",
        "definition": "Sum of (gmv - refund_gmv) for cleaned delivered orders placed >= 2026-09-28 00:00 IST, ranked descending by city.",
        "sql": """
SELECT
    city_clean AS city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv,
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank
FROM fact_orders_clean
WHERE since_launch = TRUE
GROUP BY city_clean
ORDER BY city_rank;
""".strip(),
    },
    {
        "question_number": 3,
        "business_question": "Percentage of since-launch orders that are night orders",
        "definition": "Night orders (00:00-03:59 IST) / total cleaned delivered orders since 2026-09-28 00:00 IST * 100.",
        "sql": """
SELECT
    COUNT(*) FILTER (WHERE is_night) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 4) AS night_order_share_pct
FROM fact_orders_clean
WHERE since_launch = TRUE;
""".strip(),
    },
    {
        "question_number": 4,
        "business_question": "Average GMV order value of night and day orders since launch",
        "definition": "Mean gross GMV per cleaned delivered order since launch, split by Night (00:00-03:59 IST) vs Day.",
        "sql": """
SELECT
    day_night,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv_aov
FROM fact_orders_clean
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;
""".strip(),
    },
    {
        "question_number": 5,
        "business_question": "On-time percentage for night and day orders since launch",
        "definition": "Percentage of cleaned delivered orders since launch with delivered_minutes <= promised_minutes.",
        "sql": """
SELECT
    day_night,
    COUNT(*) AS orders,
    COUNT(*) FILTER (WHERE on_time) AS on_time_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE on_time) / COUNT(*), 2) AS on_time_pct
FROM fact_orders_clean
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;
""".strip(),
    },
    {
        "question_number": 6,
        "business_question": "Contribution margin per order for night and day orders since launch (including zero-order store-nights)",
        "definition": "Net revenue [0.22*(GMV-discount)+delivery_fee] minus rider cost, packaging (7 INR), and full night store cost (2,300 INR * 896 store-nights).",
        "sql": """
WITH order_econ AS (
    SELECT
        day_night,
        COUNT(*) AS orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost_per_order) AS total_rider_cost,
        SUM(packaging_cost_per_order) AS total_packaging_cost
    FROM vw_order_unit_economics
    WHERE since_launch = TRUE
    GROUP BY day_night
),
store_night_total AS (
    SELECT SUM(store_night_cost_inr) AS total_night_store_cost
    FROM fact_store_nights
)
SELECT
    oe.day_night,
    oe.orders,
    ROUND(oe.total_net_revenue
        - oe.total_rider_cost
        - oe.total_packaging_cost
        - CASE WHEN oe.day_night = 'Night' THEN snt.total_night_store_cost ELSE 0.0 END, 2) AS total_contribution_inr,
    ROUND((oe.total_net_revenue
        - oe.total_rider_cost
        - oe.total_packaging_cost
        - CASE WHEN oe.day_night = 'Night' THEN snt.total_night_store_cost ELSE 0.0 END) / oe.orders, 2) AS contribution_margin_per_order
FROM order_econ oe
CROSS JOIN store_night_total snt
ORDER BY oe.day_night DESC;
""".strip(),
    },
    {
        "question_number": 7,
        "business_question": "City with the most negative contribution margin per night order",
        "definition": "Night contribution margin per order by city since launch, including all store-nights (even zero-order) for that city.",
        "sql": """
WITH city_orders AS (
    SELECT
        city_clean AS city,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost_per_order) AS total_rider_cost,
        SUM(packaging_cost_per_order) AS total_packaging_cost
    FROM vw_order_unit_economics
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY city_clean
),
city_store_nights AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        SUM(store_night_cost_inr) AS total_night_store_cost
    FROM fact_store_nights
    GROUP BY city
)
SELECT
    co.city,
    co.night_orders,
    csn.store_nights,
    ROUND(co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - csn.total_night_store_cost, 2) AS total_night_cm_inr,
    ROUND((co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - csn.total_night_store_cost) / co.night_orders, 2) AS cm_per_night_order
FROM city_orders co
JOIN city_store_nights csn ON co.city = csn.city
ORDER BY cm_per_night_order ASC;
""".strip(),
    },
    {
        "question_number": 8,
        "business_question": "Night repeat rate: % of customers with >=1 night order who placed >=2 night orders",
        "definition": "Customers with >=2 cleaned delivered night orders since launch / customers with >=1 cleaned delivered night order since launch * 100.",
        "sql": """
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM fact_orders_clean
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    COUNT(*) FILTER (WHERE night_order_count >= 2) AS repeat_night_customers,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_order_count >= 2) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;
""".strip(),
    },
    {
        "question_number": 9,
        "business_question": "Refunded GMV as a percentage of GMV for night and day orders since launch",
        "definition": "Sum(refund_gmv) / Sum(gmv) * 100 for cleaned delivered orders since launch, split by Night vs Day.",
        "sql": """
SELECT
    day_night,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 4) AS refund_rate_pct
FROM fact_orders_clean
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;
""".strip(),
    },
    {
        "question_number": 10,
        "business_question": "Number of duplicate order rows removed",
        "definition": "Raw order rows (340,249) minus unique order_ids (336,547), comprising exact and cross-system duplicates.",
        "sql": """
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;
""".strip(),
    },
    {
        "question_number": 11,
        "business_question": "Number of raw rows with UTC timestamps",
        "definition": "Raw order rows from legacy_pos with ISO-8601 UTC ('Z') timestamps.",
        "sql": """
SELECT
    COUNT(*) AS raw_utc_rows
FROM raw_orders
WHERE source_system = 'legacy_pos' AND created_at LIKE '%Z';
""".strip(),
    },
    {
        "question_number": 12,
        "business_question": "Experiment night orders per assigned user for free-delivery and control groups, and % lift",
        "definition": "Cleaned delivered night orders since launch per assigned user (denominator = all 42,000 assigned users in experiment_assignment), and % lift = (T - C)/C * 100.",
        "sql": """
WITH user_night AS (
    SELECT
        ea.customer_id,
        ea.experiment_group,
        COALESCE(COUNT(o.order_id), 0) AS night_orders
    FROM fact_experiment_assignment ea
    LEFT JOIN fact_orders_clean o
        ON ea.customer_id = o.customer_id
       AND o.since_launch = TRUE
       AND o.is_night = TRUE
    GROUP BY ea.customer_id, ea.experiment_group
),
grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders) AS night_orders_per_user
    FROM user_night
    GROUP BY experiment_group
)
SELECT
    MAX(CASE WHEN experiment_group = 'free_delivery' THEN assigned_users END) AS treatment_users,
    MAX(CASE WHEN experiment_group = 'control' THEN assigned_users END) AS control_users,
    ROUND(MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END), 4) AS treatment_rate,
    ROUND(MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END), 4) AS control_rate,
    ROUND(100.0 * (
        MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) -
        MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END)
    ) / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END), 2) AS lift_pct
FROM grp;
""".strip(),
    },
]


def format_answer(qnum: int, df: pd.DataFrame) -> str:
    """Format query output DataFrame into a concise authoritative answer string."""
    if qnum == 1:
        return f"{int(df.iloc[0, 0]):,} delivered orders"
    if qnum == 2:
        parts = [f"#{int(r['city_rank'])} {r['city']}: INR {r['net_gmv']:,.2f}" for _, r in df.iterrows()]
        return "; ".join(parts)
    if qnum == 3:
        r = df.iloc[0]
        return f"{r['night_order_share_pct']:.2f}% ({int(r['night_orders']):,} / {int(r['total_orders_since_launch']):,})"
    if qnum == 4:
        parts = [f"{r['day_night']}: INR {r['avg_gmv_aov']:,.2f}" for _, r in df.iterrows()]
        return " | ".join(parts)
    if qnum == 5:
        parts = [f"{r['day_night']}: {r['on_time_pct']:.2f}%" for _, r in df.iterrows()]
        return " | ".join(parts)
    if qnum == 6:
        parts = [f"{r['day_night']}: INR {r['contribution_margin_per_order']:,.2f}/order" for _, r in df.iterrows()]
        return " | ".join(parts)
    if qnum == 7:
        r = df.iloc[0]
        return f"{r['city']} (INR {r['cm_per_night_order']:,.2f}/night order; total INR {r['total_night_cm_inr']:,.2f})"
    if qnum == 8:
        r = df.iloc[0]
        return f"{r['night_repeat_rate_pct']:.2f}% ({int(r['repeat_night_customers']):,} / {int(r['night_customers']):,} night customers)"
    if qnum == 9:
        parts = [f"{r['day_night']}: {r['refund_rate_pct']:.2f}%" for _, r in df.iterrows()]
        return " | ".join(parts)
    if qnum == 10:
        return f"{int(df.iloc[0]['duplicate_order_rows_removed']):,} duplicate rows removed"
    if qnum == 11:
        return f"{int(df.iloc[0]['raw_utc_rows']):,} raw UTC rows"
    if qnum == 12:
        r = df.iloc[0]
        return (
            f"Free-delivery: {r['treatment_rate']:.4f} | "
            f"Control: {r['control_rate']:.4f} | "
            f"Lift: +{r['lift_pct']:.2f}%"
        )
    return df.to_json(orient="records")


def run_all_business_questions() -> pd.DataFrame:
    """Execute all 12 SQL queries against zippto.duckdb and save results."""
    ensure_directories()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    rows = []
    for item in QUESTIONS_SQL:
        qnum = item["question_number"]
        df = con.execute(item["sql"]).df()
        df.to_csv(TABLES_DIR / f"q{qnum:02d}_result.csv", index=False)
        rows.append({
            "Question number": qnum,
            "Business question": item["business_question"],
            "Final answer": format_answer(qnum, df),
            "SQL query / calculation": item["sql"],
            "Definition": item["definition"],
            "Validation": f"Executed on zippto.duckdb; {len(df)} result row(s) saved to outputs/tables/q{qnum:02d}_result.csv",
        })
    con.close()
    ans_df = pd.DataFrame(rows)
    ans_df.to_csv(REPORTS_DIR / "business_answers.csv", index=False)
    return ans_df


if __name__ == "__main__":
    out = run_all_business_questions()
    for _, r in out.iterrows():
        print(f"Q{r['Question number']:02d}: {r['Business question']} -> {r['Final answer']}")
