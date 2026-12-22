-- Zippto Night Owl: All 12 Mandatory Business Questions (Executable DuckDB SQL)

-- Q1: Number of cleaned delivered orders across all 16 weeks
SELECT COUNT(*) AS cleaned_delivered_orders FROM fact_orders_clean;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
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

-- Q3: Percentage of since-launch orders that are night orders
SELECT
    COUNT(*) FILTER (WHERE is_night) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 4) AS night_order_share_pct
FROM fact_orders_clean
WHERE since_launch = TRUE;

-- Q4: Average GMV order value of night and day orders since launch
SELECT
    day_night,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv_aov
FROM fact_orders_clean
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- Q5: On-time percentage for night and day orders since launch
SELECT
    day_night,
    COUNT(*) AS orders,
    COUNT(*) FILTER (WHERE on_time) AS on_time_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE on_time) / COUNT(*), 2) AS on_time_pct
FROM fact_orders_clean
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- Q6: Contribution margin per order for night and day orders since launch (including zero-order store-nights)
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
    SELECT SUM(store_night_cost_inr) AS total_night_store_cost FROM fact_store_nights
)
SELECT
    oe.day_night,
    oe.orders,
    ROUND(oe.total_net_revenue - oe.total_rider_cost - oe.total_packaging_cost
        - CASE WHEN oe.day_night = 'Night' THEN snt.total_night_store_cost ELSE 0.0 END, 2) AS total_contribution_inr,
    ROUND((oe.total_net_revenue - oe.total_rider_cost - oe.total_packaging_cost
        - CASE WHEN oe.day_night = 'Night' THEN snt.total_night_store_cost ELSE 0.0 END) / oe.orders, 2) AS contribution_margin_per_order
FROM order_econ oe CROSS JOIN store_night_total snt
ORDER BY oe.day_night DESC;

-- Q7: City with the most negative contribution margin per night order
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
    SELECT city, COUNT(*) AS store_nights, SUM(store_night_cost_inr) AS total_night_store_cost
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

-- Q8: Night repeat rate
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_order_count
    FROM fact_orders_clean
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    COUNT(*) FILTER (WHERE night_order_count >= 2) AS repeat_night_customers,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_order_count >= 2) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refunded GMV as a percentage of GMV for night and day orders since launch
SELECT
    day_night,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 4) AS refund_rate_pct
FROM fact_orders_clean
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- Q10: Number of duplicate order rows removed
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed FROM raw_orders;

-- Q11: Number of raw rows with UTC timestamps
SELECT COUNT(*) AS raw_utc_rows FROM raw_orders WHERE source_system = 'legacy_pos' AND created_at LIKE '%Z';

-- Q12: Experiment night orders per assigned user and % lift
WITH user_night AS (
    SELECT ea.customer_id, ea.experiment_group, COALESCE(COUNT(o.order_id), 0) AS night_orders
    FROM fact_experiment_assignment ea
    LEFT JOIN fact_orders_clean o
        ON ea.customer_id = o.customer_id AND o.since_launch = TRUE AND o.is_night = TRUE
    GROUP BY ea.customer_id, ea.experiment_group
),
grp AS (
    SELECT experiment_group, COUNT(*) AS assigned_users, AVG(night_orders) AS night_orders_per_user
    FROM user_night
    GROUP BY experiment_group
)
SELECT
    ROUND(MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END), 4) AS treatment_rate,
    ROUND(MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END), 4) AS control_rate,
    ROUND(100.0 * (
        MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) -
        MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END)
    ) / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END), 2) AS lift_pct
FROM grp;
