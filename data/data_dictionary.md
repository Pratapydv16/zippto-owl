# Zippto Night Owl Data Dictionary

## Raw Tables (`data/raw/extracted/`)
- `orders.csv` (340,249 rows): Raw order events across 16 weeks (2026-08-03 to 2026-11-22 IST). Contains `order_id`, `customer_id`, `store_id`, `rider_id`, `city` (13 raw spelling variants), `created_at` (mixed IST for `app`, UTC `...Z` for `legacy_pos`), `source_system`, `status` (`DELIVERED`, `REFUNDED`, `CANCELLED`), `gmv`, `discount`, `delivery_fee`, `promo_code` (`SAVE15`, `NIGHT15`), `promised_minutes`, `delivered_minutes`, `is_test`.
- `customers.csv` (42,000 rows): `customer_id`, `city`, `signup_date`.
- `stores.csv` (28 rows): `store_id`, `city`, `night_enabled` (16 True, 12 False — 4 night-enabled per city).
- `riders.csv` (240 rows): `rider_id`, `city`.
- `experiment_assignment.csv` (42,000 rows): `customer_id`, `experiment_group` (`free_delivery`: 21,098; `control`: 20,902), `assigned_at` (`2026-09-28`).
- `cost_rider_by_hour.csv` (24 rows): `hour` (0–23 IST), `rider_cost_per_order` (₹58 for 00–03, ₹42 for 04–05 & 22–23, ₹34 for 06–21).
- `cost_sheet.json`: `gross_margin_on_goods` = 0.22, `packaging_cost_per_order` = ₹7.0, `night_store_cost_per_store_per_night_inr` = ₹2,300.0, `Net revenue = 22% of (GMV - discount) + delivery fee`.

## Analytical DuckDB Tables (`data/processed/zippto.duckdb`)
- `fact_orders_clean` (316,981 rows): Deduplicated, non-test, `DELIVERED` orders with `created_at_ist`, `city_clean`, `hour_ist`, `is_night`, `since_launch`, `week_num`, `on_time`, `refund_gmv`, `net_gmv`, `experiment_group`, `night_enabled`.
- `fact_refunds_clean` (10,005 rows): Deduplicated non-test `REFUNDED` rows linked via `base_order_id`.
- `fact_cancelled_clean` (8,661 rows): Deduplicated non-test `CANCELLED` orders.
- `fact_store_nights` (896 rows): Complete grid of 16 night-enabled stores × 56 post-launch nights (`2026-09-28` to `2026-11-22`), ensuring zero-order store-nights are never omitted.
- `vw_order_unit_economics`: Order-level join of `fact_orders_clean`, `cost_parameters`, `cost_rider_by_hour`, and `fact_store_nights`.
