-- Validation Queries for Zippto Night Owl Analytical Database
SELECT 'duplicate_clean_order_ids' AS check_name, COUNT(*) - COUNT(DISTINCT order_id) AS value FROM fact_orders_clean
UNION ALL
SELECT 'test_orders_in_clean', COUNT(*) FROM fact_orders_clean WHERE is_test = TRUE
UNION ALL
SELECT 'non_delivered_in_clean', COUNT(*) FROM fact_orders_clean WHERE status != 'DELIVERED'
UNION ALL
SELECT 'night_orders_pre_launch', COUNT(*) FROM fact_orders_clean WHERE is_night = TRUE AND since_launch = FALSE
UNION ALL
SELECT 'night_orders_non_night_store', COUNT(*) FROM fact_orders_clean WHERE is_night = TRUE AND night_enabled = FALSE
UNION ALL
SELECT 'missing_experiment_group', COUNT(*) FROM fact_orders_clean WHERE experiment_group IS NULL
UNION ALL
SELECT 'store_nights_total', COUNT(*) FROM fact_store_nights
UNION ALL
SELECT 'unique_experiment_users', COUNT(DISTINCT customer_id) FROM fact_experiment_assignment;
