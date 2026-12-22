-- Experiment ITT & Novelty Effect Queries (DuckDB)
WITH user_post AS (
    SELECT
        ea.customer_id,
        ea.experiment_group,
        COALESCE(COUNT(o.order_id) FILTER (WHERE o.is_night), 0) AS night_orders,
        COALESCE(COUNT(o.order_id) FILTER (WHERE NOT o.is_night), 0) AS day_orders,
        COALESCE(COUNT(o.order_id), 0) AS total_orders,
        COALESCE(SUM(o.gmv), 0.0) AS total_gmv
    FROM fact_experiment_assignment ea
    LEFT JOIN fact_orders_clean o
        ON ea.customer_id = o.customer_id AND o.since_launch = TRUE
    GROUP BY ea.customer_id, ea.experiment_group
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    ROUND(AVG(CASE WHEN night_orders >= 1 THEN 1.0 ELSE 0.0 END), 4) AS night_conversion_rate,
    ROUND(AVG(night_orders), 4) AS night_orders_per_user,
    ROUND(AVG(day_orders), 4) AS day_orders_per_user,
    ROUND(AVG(total_orders), 4) AS total_orders_per_user,
    ROUND(AVG(total_gmv), 2) AS gmv_per_user
FROM user_post
GROUP BY experiment_group;
