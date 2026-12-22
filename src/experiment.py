"""M4: Rigorous Randomized Experiment, Randomisation Checks, and Novelty Effect Analysis."""

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest, proportion_confint
from src.config import DB_PATH, REPORTS_DIR, TABLES_DIR, ensure_directories


def _bootstrap_diff_ci(x_t: np.ndarray, x_c: np.ndarray, n_boot: int = 2000, seed: int = 42) -> tuple[float, float]:
    """Compute customer-level bootstrap 95% CI for difference in means (T - C)."""
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot)
    n_t, n_c = len(x_t), len(x_c)
    for i in range(n_boot):
        bt = x_t[rng.integers(0, n_t, size=n_t)].mean()
        bc = x_c[rng.integers(0, n_c, size=n_c)].mean()
        diffs[i] = bt - bc
    return float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))


def run_randomisation_checks(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Verify 50/50 split, city balance, signup date balance, and pre-launch behaviour balance."""
    users = con.execute("""
        WITH pre AS (
            SELECT
                customer_id,
                COUNT(*) AS pre_orders,
                SUM(gmv) AS pre_gmv,
                AVG(gmv) AS pre_aov,
                AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END) AS pre_ontime_rate,
                SUM(refund_gmv) AS pre_refund_gmv
            FROM fact_orders_clean
            WHERE since_launch = FALSE
            GROUP BY customer_id
        )
        SELECT
            ea.customer_id,
            ea.experiment_group,
            c.city,
            CAST(c.signup_date AS DATE) AS signup_date,
            DATE_DIFF('day', CAST(c.signup_date AS DATE), DATE '2026-09-28') AS tenure_days,
            COALESCE(p.pre_orders, 0) AS pre_orders,
            COALESCE(p.pre_gmv, 0.0) AS pre_gmv,
            p.pre_aov,
            p.pre_ontime_rate,
            COALESCE(p.pre_refund_gmv, 0.0) AS pre_refund_gmv
        FROM fact_experiment_assignment ea
        JOIN dim_customers c ON ea.customer_id = c.customer_id
        LEFT JOIN pre p ON ea.customer_id = p.customer_id;
    """).df()

    t = users[users["experiment_group"] == "free_delivery"]
    c = users[users["experiment_group"] == "control"]

    rows = []
    # 1. Sample ratio mismatch (binomial test vs 0.5)
    binom_res = stats.binomtest(len(t), len(users), p=0.5)
    rows.append({
        "check": "Group size split (50/50 SRM check)",
        "treatment_value": f"{len(t):,} ({len(t)/len(users)*100:.2f}%)",
        "control_value": f"{len(c):,} ({len(c)/len(users)*100:.2f}%)",
        "p_value": round(float(binom_res.pvalue), 4),
        "status": "PASS" if binom_res.pvalue > 0.01 else "FAIL",
    })

    # 2. City distribution chi-square
    ct = pd.crosstab(users["city"], users["experiment_group"])
    chi2, p_city, _, _ = stats.chi2_contingency(ct)
    rows.append({
        "check": "City distribution balance (Chi-square)",
        "treatment_value": ", ".join([f"{k}:{v}" for k, v in ct["free_delivery"].items()]),
        "control_value": ", ".join([f"{k}:{v}" for k, v in ct["control"].items()]),
        "p_value": round(float(p_city), 4),
        "status": "PASS" if p_city > 0.05 else "FAIL",
    })

    # 3. Continuous pre-experiment & tenure checks
    for col, label in [
        ("tenure_days", "Customer tenure at launch (days)"),
        ("pre_orders", "Pre-launch orders per user (W1-W8)"),
        ("pre_gmv", "Pre-launch GMV per user (W1-W8, INR)"),
        ("pre_aov", "Pre-launch AOV among active users (INR)"),
        ("pre_ontime_rate", "Pre-launch on-time rate"),
        ("pre_refund_gmv", "Pre-launch refunded GMV per user (INR)"),
    ]:
        vt = t[col].dropna().to_numpy()
        vc = c[col].dropna().to_numpy()
        _, p_val = stats.ttest_ind(vt, vc, equal_var=False)
        rows.append({
            "check": label,
            "treatment_value": f"{vt.mean():.4f}",
            "control_value": f"{vc.mean():.4f}",
            "p_value": round(float(p_val), 4),
            "status": "PASS" if p_val > 0.05 else "WARN",
        })

    df_check = pd.DataFrame(rows)
    df_check.to_csv(TABLES_DIR / "experiment_randomisation_checks.csv", index=False)
    return df_check


def run_itt_analysis(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Compute customer-level ITT treatment effects, CIs, p-values, and FDR correction."""
    cust = con.execute("""
        WITH post AS (
            SELECT
                customer_id,
                COUNT(*) AS total_orders,
                COUNT(*) FILTER (WHERE is_night) AS night_orders,
                COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
                SUM(gmv) AS total_gmv,
                SUM(discount) AS total_discount,
                SUM(refund_gmv) AS total_refund_gmv,
                SUM(contribution_margin_inr) AS total_cm_order_alloc,
                AVG(gmv) AS user_aov,
                AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END) AS user_ontime_rate
            FROM vw_order_unit_economics
            WHERE since_launch = TRUE
            GROUP BY customer_id
        )
        SELECT
            ea.customer_id,
            ea.experiment_group,
            CASE WHEN COALESCE(p.night_orders, 0) >= 1 THEN 1 ELSE 0 END AS night_converted,
            COALESCE(p.night_orders, 0) AS night_orders,
            COALESCE(p.day_orders, 0) AS day_orders,
            COALESCE(p.total_orders, 0) AS total_orders,
            CASE WHEN COALESCE(p.total_orders, 0) > 0 THEN p.total_orders ELSE NULL END AS frequency_active,
            p.user_aov,
            COALESCE(p.total_gmv, 0.0) AS gmv_per_user,
            COALESCE(p.total_discount, 0.0) AS discount_per_user,
            COALESCE(p.total_cm_order_alloc, 0.0) AS cm_per_user,
            CASE WHEN COALESCE(p.total_gmv, 0.0) > 0 THEN p.total_refund_gmv / p.total_gmv ELSE NULL END AS user_refund_rate,
            p.user_ontime_rate
        FROM fact_experiment_assignment ea
        LEFT JOIN post p ON ea.customer_id = p.customer_id;
    """).df()

    t = cust[cust["experiment_group"] == "free_delivery"]
    c = cust[cust["experiment_group"] == "control"]

    # Proportion metric: night_converted
    count_t, n_t = int(t["night_converted"].sum()), len(t)
    count_c, n_c = int(c["night_converted"].sum()), len(c)
    z_stat, p_conv = proportions_ztest([count_t, count_c], [n_t, n_c])
    p_t, p_c = count_t / n_t, count_c / n_c
    se_diff = np.sqrt(p_t * (1 - p_t) / n_t + p_c * (1 - p_c) / n_c)
    ci_l, ci_u = (p_t - p_c) - 1.96 * se_diff, (p_t - p_c) + 1.96 * se_diff

    metrics_spec = [
        ("night_orders", "Night orders per assigned user", "Assigned users (42,000)"),
        ("total_orders", "Overall orders per assigned user", "Assigned users (42,000)"),
        ("day_orders", "Day orders per assigned user", "Assigned users (42,000)"),
        ("frequency_active", "Order frequency (orders / active user)", "Active post-launch users"),
        ("user_aov", "Customer-level AOV (INR)", "Active post-launch users"),
        ("gmv_per_user", "GMV per assigned user (INR)", "Assigned users (42,000)"),
        ("discount_per_user", "Discounts per assigned user (INR)", "Assigned users (42,000)"),
        ("cm_per_user", "Contribution margin per assigned user (INR)", "Assigned users (42,000)"),
        ("user_refund_rate", "Customer-level refund rate", "Active post-launch users"),
        ("user_ontime_rate", "Customer-level on-time rate", "Active post-launch users"),
    ]

    results = [{
        "metric": "Night order incidence (>=1 night order / assigned user; no exposure log)",
        "population": "Assigned users (42,000)",
        "treatment_n": n_t,
        "control_n": n_c,
        "treatment_mean": round(p_t, 5),
        "control_mean": round(p_c, 5),
        "abs_diff": round(p_t - p_c, 5),
        "rel_lift_pct": round((p_t - p_c) / p_c * 100.0, 2),
        "ci_95_low": round(ci_l, 5),
        "ci_95_high": round(ci_u, 5),
        "test_used": "Two-proportion z-test",
        "p_value": float(p_conv),
    }]

    for col, label, pop in metrics_spec:
        vt = t[col].dropna().to_numpy(dtype=float)
        vc = c[col].dropna().to_numpy(dtype=float)
        _, p_val = stats.ttest_ind(vt, vc, equal_var=False)
        ci_low, ci_high = _bootstrap_diff_ci(vt, vc, n_boot=1500, seed=42)
        m_t, m_c = float(vt.mean()), float(vc.mean())
        diff = m_t - m_c
        lift = (diff / m_c * 100.0) if m_c != 0 else np.nan
        results.append({
            "metric": label,
            "population": pop,
            "treatment_n": len(vt),
            "control_n": len(vc),
            "treatment_mean": round(m_t, 4),
            "control_mean": round(m_c, 4),
            "abs_diff": round(diff, 4),
            "rel_lift_pct": round(lift, 2),
            "ci_95_low": round(ci_low, 4),
            "ci_95_high": round(ci_high, 4),
            "test_used": "Welch t-test + Customer Bootstrap CI",
            "p_value": float(p_val),
        })

    df_res = pd.DataFrame(results)
    _, p_adj, _, _ = multipletests(df_res["p_value"], method="fdr_bh")
    df_res["p_value_fdr_bh"] = np.round(p_adj, 6)
    df_res["p_value"] = np.round(df_res["p_value"], 6)
    df_res["significant_fdr_5pct"] = df_res["p_value_fdr_bh"] < 0.05
    df_res.to_csv(REPORTS_DIR / "experiment_results.csv", index=False)
    return df_res


def run_novelty_analysis(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Measure weekly treatment effect (Weeks 9-16) to test for novelty decay."""
    weekly = con.execute("""
        WITH weeks AS (SELECT DISTINCT week_num FROM fact_orders_clean WHERE since_launch = TRUE),
        grid AS (
            SELECT ea.customer_id, ea.experiment_group, w.week_num
            FROM fact_experiment_assignment ea CROSS JOIN weeks w
        ),
        agg AS (
            SELECT customer_id, week_num, COUNT(*) AS night_orders, SUM(gmv) AS night_gmv
            FROM fact_orders_clean
            WHERE since_launch = TRUE AND is_night = TRUE
            GROUP BY customer_id, week_num
        )
        SELECT
            g.week_num,
            g.experiment_group,
            g.customer_id,
            COALESCE(a.night_orders, 0) AS night_orders,
            COALESCE(a.night_gmv, 0.0) AS night_gmv
        FROM grid g
        LEFT JOIN agg a ON g.customer_id = a.customer_id AND g.week_num = a.week_num;
    """).df()

    rows = []
    for wk in sorted(weekly["week_num"].unique()):
        sub = weekly[weekly["week_num"] == wk]
        vt = sub[sub["experiment_group"] == "free_delivery"]["night_orders"].to_numpy(dtype=float)
        vc = sub[sub["experiment_group"] == "control"]["night_orders"].to_numpy(dtype=float)
        _, p_val = stats.ttest_ind(vt, vc, equal_var=False)
        m_t, m_c = vt.mean(), vc.mean()
        se = np.sqrt(vt.var(ddof=1) / len(vt) + vc.var(ddof=1) / len(vc))
        diff = m_t - m_c
        rows.append({
            "week_num": int(wk),
            "post_launch_week": int(wk - 8),
            "treatment_orders_per_user": round(float(m_t), 4),
            "control_orders_per_user": round(float(m_c), 4),
            "abs_lift": round(float(diff), 4),
            "rel_lift_pct": round(float(diff / m_c * 100.0), 2),
            "ci_95_low": round(float(diff - 1.96 * se), 4),
            "ci_95_high": round(float(diff + 1.96 * se), 4),
            "p_value": round(float(p_val), 6),
        })

    df_nov = pd.DataFrame(rows)
    df_nov.to_csv(TABLES_DIR / "experiment_weekly_novelty.csv", index=False)
    return df_nov


def run_all_experiment_analyses() -> dict[str, pd.DataFrame]:
    """Run all M4 experiment checks, ITT results, and novelty effect analysis."""
    ensure_directories()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    rand_df = run_randomisation_checks(con)
    itt_df = run_itt_analysis(con)
    nov_df = run_novelty_analysis(con)
    con.close()
    return {"randomisation": rand_df, "itt": itt_df, "novelty": nov_df}


if __name__ == "__main__":
    out = run_all_experiment_analyses()
    print("=== RANDOMISATION CHECKS ===")
    print(out["randomisation"].to_string(index=False))
    print("\n=== ITT EXPERIMENT RESULTS ===")
    print(out["itt"][["metric", "treatment_mean", "control_mean", "rel_lift_pct", "p_value_fdr_bh", "significant_fdr_5pct"]].to_string(index=False))
    print("\n=== WEEKLY NOVELTY EFFECT ===")
    print(out["novelty"].to_string(index=False))
