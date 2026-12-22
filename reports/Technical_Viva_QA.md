# Zippto Night Owl — Mock Technical Viva (20 Questions & Answers)

## Section A: Data Cleaning & Audit
1. **Q1: How did you distinguish exact duplicates from cross-system duplicates, and which record did you retain?**
   - **A:** Out of 340,249 raw rows, 3,702 rows shared a duplicate `order_id`: 1,133 were exact row duplicates and 2,569 were cross-system duplicates (`app` vs `legacy_pos`) or city-spelling variants. After normalizing `city` (`city_clean`) and `created_at` (`created_at_ist`), we verified `conflicting_dupes = 0`—meaning every duplicate `order_id` pair was 100% identical across all business fields. Retaining `keep="first"` is therefore invariant and auditable.
2. **Q2: Why did you get 9,041 unmapped cities during initial cleaning, and how did you catch it?**
   - **A:** Raw `city` values included `'hyderabad '` and `'bengaluru '` with trailing whitespace. Our automated foreign-key validation (`city_clean != store.city`) immediately flagged 9,041 unmapped rows (`NaN`). Applying `.str.strip().str.lower()` before dictionary lookup reduced unmapped cities and store/rider/customer mismatches to `0`.
3. **Q3: How did you handle `REFUNDED` rows so they did not inflate order counts or distort GMV?**
   - **A:** All 10,005 unique `REFUNDED` rows (`status='REFUNDED'`, `-R` suffix, negative `gmv`, `delivered_minutes=NaN`) were separated from `DELIVERED` orders, aggregated by `base_order_id`, and left-joined onto `fact_orders_clean` as `refund_gmv`. Every refund matched a `DELIVERED` base order (`0` matched `CANCELLED`, `0` exceeded original GMV), preserving `316,981` delivered orders.
4. **Q4: Why were 917 rows missing from `customers.csv` and `experiment_assignment.csv`?**
   - **A:** All 917 rows had `is_test=True`, `customer_id='C_TEST_QA'`, and `T*` order IDs (`900` unique test orders: 870 `DELIVERED`, 30 `CANCELLED`). Excluding `is_test=True` left `0` missing customer/experiment references.

## Section B: Timezone Handling
5. **Q5: How did you prove which timestamps were UTC vs IST rather than blindly shifting all timestamps?**
   - **A:** First, cross-system duplicate pairs (e.g., `O0000129`) appeared in `legacy_pos` at `2026-08-03T01:39:24Z` and in `app` at `2026-08-03 07:09:24`—an exact `+05:30` offset. Second, `NIGHT15` promo orders spanned raw hours `18–22` (`legacy_pos`) and `00–03` (`app`), and collapsed 100% into `00:00–03:59 IST` after converting only `legacy_pos` (`102,224` raw rows) from UTC to `Asia/Kolkata`.
6. **Q6: Why must timestamps be normalized before night/day classification?**
   - **A:** Converting `legacy_pos` from UTC to IST shifts `18:30–22:29 UTC` into `00:00–03:59 IST`. Without conversion, ~30% of `legacy_pos` night orders would be misclassified as daytime orders, understating night volume, distorting hourly rider costs (₹58 vs ₹34/42), and corrupting pre/post launch boundaries (`2026-09-28 00:00 IST`).

## Section C: Contribution Margin & Unit Economics
7. **Q7: Explain the difference between Gross GMV, Net GMV, Net Revenue, and Contribution Margin in this project.**
   - **A:** Gross GMV is basket value (`₹13,940,154` night since launch). Net GMV subtracts refunds (`GMV - refund_gmv`). Per `cost_sheet.json`, **Net Revenue** is Zippto's take: `0.22 * (GMV - Discount) + Delivery Fee` (`₹3,336,582` night). **Contribution Margin** subtracts rider cost (`₹58` at 00–03 IST), packaging (`₹7`), and night store fixed cost (`₹2,300/store-night`), yielding `-₹631,513` (`-₹21.52/order`).
8. **Q8: How did you prevent zero-order store-nights from being omitted in night store cost allocation?**
   - **A:** We constructed `fact_store_nights` as a complete Cartesian grid of all `16` night-enabled stores × `56` post-launch nights (`2026-09-28` to `2026-11-22` = `896` store-nights = `₹2,060,800`), then left-joined night orders. Even though all 896 store-nights had ≥1 order in this dataset, the SQL/Python architecture guarantees zero-order store-nights are never dropped.
9. **Q9: How does refund-adjusted contribution margin affect your conclusion?**
   - **A:** Under refund-adjusted sensitivity (`0.22 * (Net GMV - Discount) + Delivery Fee`), night CM drops further from `-₹21.52/order` to `-₹24.36/order` (`-₹714,893` total), reinforcing the conclusion that night delivery is unprofitable.
10. **Q10: Why are Bengaluru and Mumbai near break-even while Hyderabad and Gurugram lose >₹50/order?**
    - **A:** Variable contribution before store fixed cost is `~₹48.71/order` (`₹113.71` net rev - `₹58` rider - `₹7` packaging). Break-even volume is `₹2,300 / ₹48.71 ≈ 47.2` orders/store-night. Bengaluru (`44.96`) and Mumbai (`40.06`) are close, whereas Hyderabad (`22.59`) and Gurugram (`23.39`) are at <50% of break-even density.

## Section D: Experiment Design & Statistical Validity
11. **Q11: Why did you report "night order incidence" instead of "conversion rate"?**
    - **A:** True conversion rate requires an exposed/session denominator (users who opened the app during 00:00–03:59 IST). Because the dataset only provides `42,000` assigned users and order logs, dividing `>=1 night order` by `42,000` is **order incidence among assigned users**, not session conversion.
12. **Q12: Why is Intention-to-Treat (ITT) mandatory here, and how did you check contamination?**
    - **A:** ITT preserves randomisation by analyzing all 42,000 users in their original assigned groups regardless of whether they ordered at night. We also verified `0` delivery-fee crossover: 100% of night orders in `free_delivery` paid `₹0` and 100% in `control` paid `₹25`.
13. **Q13: How did you avoid order-level pseudoreplication in your hypothesis tests and confidence intervals?**
    - **A:** Because randomisation occurred at the `customer_id` level (`42,000` users) and customers place multiple orders (`85.72%` night repeat rate), treating orders as independent would artificially shrink standard errors. We aggregated all metrics to the customer level first (`N = 21,098` vs `20,902`) and computed customer-level Welch t-tests and 1,500-iteration customer-level bootstrap CIs.
14. **Q14: How did you handle multiple comparisons across the 11 ITT metrics?**
    - **A:** We applied Benjamini-Hochberg False Discovery Rate (FDR) correction (`multipletests(..., method='fdr_bh')`). Both night orders/user (`+14.85%`, `p_fdr < 0.0001`) and CM/assigned user (`-4.34%`, `p_fdr = 0.000046`) remain significant, while night order incidence (`p_fdr = 0.4611`) and day orders/user (`p_fdr = 0.3784`) are non-significant.
15. **Q15: Customer tenure at launch had `p = 0.0088` in baseline checks. Does that invalidate randomisation?**
    - **A:** No. With `N = 42,000`, a tiny 2.95-day difference (`253.62` vs `256.57` days, ~1.1% relative) achieves statistical significance without practical bias. All behavioral baselines (pre-launch orders/user `p = 0.826`, GMV `p = 0.534`, AOV `p = 0.134`, on-time `p = 0.231`, refunds `p = 0.136`) and city/group splits (`p = 0.493`, `p = 0.341`) passed cleanly.

## Section E: Novelty Effect & Business Strategy
16. **Q16: Why is the +14.85% overall experiment lift misleading for a scaling decision?**
    - **A:** First, it came at a **-₹14.16/user** (`-4.34%`) contribution margin loss. Second, weekly decomposition revealed massive novelty decay: `+36.57%` in Week 1, `+27.19%` in Week 2, tapering to `+7.47%` (`p = 0.062`) in Week 7 and **`-0.03%` (`p = 0.994`) in Week 8**.
17. **Q17: Could free night delivery be justified as a customer acquisition / daytime spillover loss leader?**
    - **A:** No. Night order incidence did not move significantly (`21.53%` vs `21.18%`, `p_fdr = 0.461`), and causal ITT daytime orders/user (`+0.95%`, `p = 0.275`) and daytime CM/user (`p = 0.106`) showed zero statistically significant spillover.
18. **Q18: How did you validate the 4-week night demand forecast without data leakage?**
    - **A:** We used a strict chronological split: first 42 days (Weeks 9–14) for training, final 14 days (Weeks 15–16) for holdout validation. A Trend + Day-of-Week Ridge model achieved `MAE = 22.59`, `RMSE = 26.24`, and `MAPE = 4.41%`, outperforming the DOW Mean baseline (`MAPE = 4.76%`).
19. **Q19: How did you ensure the Ask-the-Data feature is safe for production BI?**
    - **A:** Rather than executing arbitrary LLM-generated SQL against DuckDB (which risks SQL injection or hallucinated joins), `match_ask_the_data()` maps user questions to audited, predefined SQL queries and metric definitions.
20. **Q20: What exact pricing/operational experiment should Zippto run next in Bengaluru and Mumbai?**
    - **A:** End free night delivery immediately, pause Hyderabad and Gurugram night shifts, and test two levers in Bengaluru & Mumbai: (a) consolidating from 4 to 2 night-enabled dark stores per city (halving fixed cost to `₹4,600/night` across the same demand) and (b) testing a `₹29` delivery fee with `₹499` MOV waiver to raise variable margin above `₹55/order`.
