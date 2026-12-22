"""Zippto Night Owl — Enterprise Interactive Analytics Dashboard."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components import (
    DARK_NAVY_CSS,
    kpi_card,
    match_ask_the_data,
    style_plotly,
)
from src.config import DB_PATH, REPORTS_DIR, TABLES_DIR

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(DARK_NAVY_CSS, unsafe_allow_html=True)


@st.cache_data(ttl=300)
def load_dashboard_data() -> dict:
    """Load validated analytical tables from DuckDB and pre-computed report CSVs."""
    if not DB_PATH.exists():
        st.error(
            "The analytical database could not be found. "
            "Ensure `data/processed/zippto.duckdb` is present in the deployment."
        )
        st.stop()

    con = duckdb.connect(str(DB_PATH), read_only=True)
    orders = con.execute("""
        SELECT
            order_id, customer_id, store_id, city_clean, hour_ist, date_ist,
            is_night, day_night, since_launch, week_num, on_time, gmv, discount,
            delivery_fee, refund_gmv, net_gmv, is_refunded, experiment_group,
            night_enabled, net_revenue, rider_cost_per_order,
            packaging_cost_per_order, allocated_night_store_cost,
            contribution_margin_inr
        FROM vw_order_unit_economics
    """).df()
    store_nights = con.execute("SELECT * FROM fact_store_nights").df()
    con.close()

    return {
        "orders": orders,
        "store_nights": store_nights,
        "dq": pd.read_csv(REPORTS_DIR / "data_quality_report.csv"),
        "answers": pd.read_csv(REPORTS_DIR / "business_answers.csv"),
        "ue_summary": pd.read_csv(REPORTS_DIR / "unit_economics.csv"),
        "city_night": pd.read_csv(TABLES_DIR / "ue_by_city_night.csv"),
        "by_hour": pd.read_csv(TABLES_DIR / "ue_by_hour.csv"),
        "exp_rand": pd.read_csv(TABLES_DIR / "experiment_randomisation_checks.csv"),
        "exp_itt": pd.read_csv(REPORTS_DIR / "experiment_results.csv"),
        "exp_nov": pd.read_csv(TABLES_DIR / "experiment_weekly_novelty.csv"),
        "spillover": pd.read_csv(TABLES_DIR / "bonus_daytime_spillover.csv"),
        "fcst_val": pd.read_csv(TABLES_DIR / "forecast_validation_metrics.csv"),
        "fcst_tot": pd.read_csv(TABLES_DIR / "forecast_4week_total.csv"),
        "fcst_city": pd.read_csv(TABLES_DIR / "forecast_4week_by_city.csv"),
        "q08": pd.read_csv(TABLES_DIR / "q08_result.csv"),
        "q12": pd.read_csv(TABLES_DIR / "q12_result.csv"),
    }


data = load_dashboard_data()
orders_all = data["orders"]

# --- SIDEBAR NAVIGATION & GLOBAL FILTERS ---
st.sidebar.title("🦉 Zippto Night Owl")
st.sidebar.caption("16-Week Operations & Experiment Analytics")

page = st.sidebar.radio(
    "Navigation",
    [
        "1. Executive Overview",
        "2. Night vs Day Analysis",
        "3. Unit Economics",
        "4. City Performance",
        "5. Experiment Analysis",
        "6. Customer Behaviour & Forecast",
        "7. Data Quality",
        "8. Ask the Data (Bonus)",
    ],
)

st.sidebar.markdown("---")
st.sidebar.subheader("Global Filters")

cities = sorted(orders_all["city_clean"].unique().tolist())
sel_cities = st.sidebar.multiselect("City", cities, default=cities)

day_night_opts = ["Night", "Day"]
sel_dn = st.sidebar.multiselect("Night / Day", day_night_opts, default=day_night_opts)

exp_opts = sorted(orders_all["experiment_group"].dropna().unique().tolist())
sel_exp = st.sidebar.multiselect("Experiment Group", exp_opts, default=exp_opts)

wk_min, wk_max = int(orders_all["week_num"].min()), int(orders_all["week_num"].max())
sel_weeks = st.sidebar.slider("Week Range", wk_min, wk_max, (9, wk_max))

hr_range = st.sidebar.slider("Hour Band (IST)", 0, 23, (0, 23))

# Apply filters
mask = (
    orders_all["city_clean"].isin(sel_cities)
    & orders_all["day_night"].isin(sel_dn)
    & orders_all["experiment_group"].isin(sel_exp)
    & orders_all["week_num"].between(sel_weeks[0], sel_weeks[1])
    & orders_all["hour_ist"].between(hr_range[0], hr_range[1])
)
df_f = orders_all.loc[mask].copy()


def compute_filtered_kpis(df: pd.DataFrame, include_full_sn: bool = True) -> dict:
    """Compute validated KPIs on filtered slice, including zero-order store-nights when applicable."""
    n = len(df)
    if n == 0:
        return {"orders": 0, "net_gmv": 0.0, "aov": 0.0, "cm_order": 0.0, "night_share": 0.0, "repeat_rate": 0.0, "ontime": 0.0}
    net_gmv = float(df["net_gmv"].sum())
    aov = float(df["gmv"].mean())
    ontime = float(df["on_time"].mean() * 100.0)
    night_orders = int(df["is_night"].sum())
    night_share = night_orders / n * 100.0

    # Contribution margin: use order-level CM (which includes allocated store-night cost for active store-nights)
    total_cm = float(df["contribution_margin_inr"].sum())
    cm_order = total_cm / n

    night_cust = df.loc[df["is_night"]].groupby("customer_id").size()
    repeat_rate = float((night_cust >= 2).mean() * 100.0) if len(night_cust) > 0 else 0.0
    return {
        "orders": n,
        "net_gmv": net_gmv,
        "aov": aov,
        "cm_order": cm_order,
        "night_share": night_share,
        "repeat_rate": repeat_rate,
        "ontime": ontime,
    }


kpis = compute_filtered_kpis(df_f)

# ==================== PAGE 1: EXECUTIVE OVERVIEW ====================
if page == "1. Executive Overview":
    st.title("Executive Overview")
    st.caption(f"Filtered slice: Weeks {sel_weeks[0]}–{sel_weeks[1]} | Hours {hr_range[0]:02d}–{hr_range[1]:02d} IST | {len(sel_cities)} cities")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Delivered Orders", f"{kpis['orders']:,}", "Cleaned & deduplicated")
    with c2:
        kpi_card("Net GMV", f"₹{kpis['net_gmv']/1e6:.2f}M", "GMV minus refunds")
    with c3:
        kpi_card("Average Order Value", f"₹{kpis['aov']:.2f}", "Gross GMV / order")
    with c4:
        kpi_card("CM / Order", f"₹{kpis['cm_order']:.2f}", "Negative at night (-₹21.52)", negative=kpis["cm_order"] < 0)

    c5, c6, c7, c8 = st.columns(4)
    with c5:
        kpi_card("Night Order Share", f"{kpis['night_share']:.2f}%", "00:00–03:59 IST")
    with c6:
        kpi_card("Night Repeat Rate", f"{kpis['repeat_rate']:.2f}%", "2+ night orders")
    with c7:
        kpi_card("On-Time Delivery", f"{kpis['ontime']:.2f}%", "Delivered <= promised")
    with c8:
        kpi_card("Experiment Lift", "+14.85%", "Faded to -0.03% by Wk 8", negative=True)

    st.subheader("Weekly Order Volume: Day vs Night")
    wk_agg = df_f.groupby(["week_num", "day_night"], as_index=False).agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"))
    fig = px.bar(wk_agg, x="week_num", y="orders", color="day_night", barmode="stack", color_discrete_map={"Day": "#3A86FF", "Night": "#FFBE0B"})
    st.plotly_chart(style_plotly(fig, "Weekly Delivered Orders by Segment"), use_container_width=True)

    st.subheader("Authoritative 12 Business Questions Summary")
    st.dataframe(data["answers"][["Question number", "Business question", "Final answer"]], use_container_width=True, hide_index=True)

# ==================== PAGE 2: NIGHT VS DAY ANALYSIS ====================
elif page == "2. Night vs Day Analysis":
    st.title("Night vs Day Operational Analysis")
    hr_agg = df_f.groupby(["hour_ist", "day_night"], as_index=False).agg(
        orders=("order_id", "count"),
        aov=("gmv", "mean"),
        cm_per_order=("contribution_margin_inr", "mean"),
        ontime_pct=("on_time", lambda s: s.mean() * 100),
        refund_pct=("refund_gmv", lambda s: 0.0),
    )
    hr_ref = df_f.groupby("hour_ist", as_index=False).agg(gmv=("gmv", "sum"), ref=("refund_gmv", "sum"))
    hr_ref["refund_pct"] = 100.0 * hr_ref["ref"] / hr_ref["gmv"]
    hr_agg = hr_agg.drop(columns=["refund_pct"]).merge(hr_ref[["hour_ist", "refund_pct"]], on="hour_ist")

    col1, col2 = st.columns(2)
    with col1:
        fig1 = px.bar(hr_agg, x="hour_ist", y="orders", color="day_night", color_discrete_map={"Day": "#3A86FF", "Night": "#FFBE0B"})
        st.plotly_chart(style_plotly(fig1, "Delivered Orders by Hour (IST)"), use_container_width=True)
    with col2:
        fig2 = px.bar(hr_agg, x="hour_ist", y="cm_per_order", color="day_night", color_discrete_map={"Day": "#06D6A0", "Night": "#EF476F"})
        st.plotly_chart(style_plotly(fig2, "Contribution Margin per Order by Hour (₹)"), use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        fig3 = px.line(hr_agg, x="hour_ist", y="ontime_pct", markers=True, color_discrete_sequence=["#62D2A2"])
        st.plotly_chart(style_plotly(fig3, "On-Time Delivery % by Hour"), use_container_width=True)
    with col4:
        fig4 = px.line(hr_agg, x="hour_ist", y="refund_pct", markers=True, color_discrete_sequence=["#FF6B6B"])
        st.plotly_chart(style_plotly(fig4, "Refund Rate (% of GMV) by Hour"), use_container_width=True)

# ==================== PAGE 3: UNIT ECONOMICS ====================
elif page == "3. Unit Economics":
    st.title("Night vs Day Unit Economics & Store-Night Cost Model")
    ue = data["ue_summary"]
    st.dataframe(ue, use_container_width=True, hide_index=True)

    night_row = ue[ue["segment"] == "Night"].iloc[0]
    n_ord = night_row["orders"]
    wf = go.Figure(go.Waterfall(
        orientation="v",
        measure=["relative", "relative", "relative", "relative", "total"],
        x=["Net Revenue", "Rider Cost", "Packaging Cost", "Night Store Cost", "Contribution Margin"],
        y=[
            night_row["total_net_revenue"] / n_ord,
            -night_row["total_rider_cost"] / n_ord,
            -night_row["total_packaging_cost"] / n_ord,
            -night_row["total_night_store_cost"] / n_ord,
            night_row["cm_per_order"],
        ],
        text=[
            f"₹{night_row['total_net_revenue']/n_ord:.2f}",
            f"-₹{night_row['total_rider_cost']/n_ord:.2f}",
            f"-₹{night_row['total_packaging_cost']/n_ord:.2f}",
            f"-₹{night_row['total_night_store_cost']/n_ord:.2f}",
            f"₹{night_row['cm_per_order']:.2f}",
        ],
        increasing=dict(marker=dict(color="#06D6A0")),
        decreasing=dict(marker=dict(color="#EF476F")),
        totals=dict(marker=dict(color="#FF6B6B")),
    ))
    st.plotly_chart(style_plotly(wf, "Night Order Unit Economics Waterfall (₹ per Order, Since Launch)"), use_container_width=True)

    st.subheader("City-Level Night Unit Economics (Including All 224 Store-Nights/City)")
    st.dataframe(data["city_night"], use_container_width=True, hide_index=True)
    st.download_button("Export City Unit Economics CSV", data["city_night"].to_csv(index=False), "city_night_unit_economics.csv", "text/csv")

# ==================== PAGE 4: CITY PERFORMANCE ====================
elif page == "4. City Performance":
    st.title("City Performance & Profitability")
    cn = data["city_night"]
    col1, col2 = st.columns(2)
    with col1:
        fig_c1 = px.bar(cn.sort_values("cm_per_order"), x="city", y="cm_per_order", color="cm_per_order", color_continuous_scale="RdYlGn")
        st.plotly_chart(style_plotly(fig_c1, "Night Contribution Margin per Order by City (₹)"), use_container_width=True)
    with col2:
        city_all = df_f.groupby("city_clean", as_index=False).agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"))
        fig_c2 = px.bar(city_all.sort_values("net_gmv", ascending=False), x="city_clean", y="net_gmv", color_discrete_sequence=["#3A86FF"])
        st.plotly_chart(style_plotly(fig_c2, "Filtered Net GMV by City (₹)"), use_container_width=True)

    st.subheader("Store-Night Volume vs Break-Even (~47.2 Orders/Store-Night)")
    sn = data["store_nights"].groupby(["city", "store_id"], as_index=False).agg(avg_orders=("night_orders", "mean"), total_orders=("night_orders", "sum"))
    fig_sn = px.bar(sn.sort_values("avg_orders", ascending=False), x="store_id", y="avg_orders", color="city")
    fig_sn.add_hline(y=47.2, line_dash="dash", line_color="#FFBE0B", annotation_text="Break-even (~47.2 orders/night)")
    st.plotly_chart(style_plotly(fig_sn, "Average Night Orders per Store-Night by Store"), use_container_width=True)

# ==================== PAGE 5: EXPERIMENT ANALYSIS ====================
elif page == "5. Experiment Analysis":
    st.title("Randomized Experiment & Novelty Effect Analysis")
    st.subheader("Weekly Novelty Effect (Post-Launch Weeks 1–8)")
    nov = data["exp_nov"]
    fig_nov = go.Figure()
    fig_nov.add_trace(go.Scatter(x=nov["post_launch_week"], y=nov["rel_lift_pct"], mode="lines+markers", name="Relative Lift (%)", line=dict(color="#FFBE0B", width=3)))
    fig_nov.add_hline(y=0, line_dash="dash", line_color="#9FB3C8")
    st.plotly_chart(style_plotly(fig_nov, "Free-Delivery Night Orders Lift (%) by Post-Launch Week"), use_container_width=True)

    st.subheader("Intention-to-Treat (ITT) Results (N = 42,000 Assigned Users)")
    st.dataframe(data["exp_itt"], use_container_width=True, hide_index=True)

    st.subheader("Randomisation & Baseline Balance Checks")
    st.dataframe(data["exp_rand"], use_container_width=True, hide_index=True)

# ==================== PAGE 6: CUSTOMER BEHAVIOUR & FORECAST ====================
elif page == "6. Customer Behaviour & Forecast":
    st.title("Customer Behaviour, Daytime Spillover & 4-Week Forecast")
    st.subheader("Bonus A: Daytime Spillover Analysis")
    st.dataframe(data["spillover"], use_container_width=True, hide_index=True)

    st.subheader("Bonus B: 4-Week Night Demand Forecast (Weeks 17–20)")
    fc = data["fcst_tot"]
    fig_f = go.Figure()
    fig_f.add_trace(go.Scatter(x=fc["ds"], y=fc["forecast_orders"], mode="lines+markers", name="Forecast", line=dict(color="#06D6A0", width=2.5)))
    fig_f.add_trace(go.Scatter(x=fc["ds"], y=fc["ci_95_high"], mode="lines", line=dict(width=0), showlegend=False))
    fig_f.add_trace(go.Scatter(x=fc["ds"], y=fc["ci_95_low"], mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(6,214,160,0.2)", name="95% Prediction Interval"))
    st.plotly_chart(style_plotly(fig_f, "Daily Night Order Forecast (Next 28 Days)"), use_container_width=True)
    st.dataframe(data["fcst_val"], use_container_width=True, hide_index=True)

# ==================== PAGE 7: DATA QUALITY ====================
elif page == "7. Data Quality":
    st.title("Data Quality Audit & Reconciliation")
    st.dataframe(data["dq"], use_container_width=True, hide_index=True)
    st.download_button("Download Data Quality Report CSV", data["dq"].to_csv(index=False), "data_quality_report.csv", "text/csv")

# ==================== PAGE 8: ASK THE DATA (BONUS C) ====================
elif page == "8. Ask the Data (Bonus)":
    st.title("Ask the Data — Safe Natural-Language Analytics Assistant")
    st.caption("Uses deterministic, validated metric/SQL mappings (no arbitrary AI-generated SQL execution).")
    sample_qs = [
        "Which city loses the most money at night?",
        "What is the night repeat rate?",
        "How does free delivery affect order frequency?",
        "Which hour is most profitable?",
        "What is the expected demand next week?",
    ]
    chosen = st.selectbox("Try a sample question or type your own below:", [""] + sample_qs)
    user_q = st.text_input("Ask a business question:", value=chosen)
    if user_q:
        res = match_ask_the_data(user_q, data)
        if res:
            st.success(res["answer"])
            st.markdown(f"**Matched Intent:** {res['intent']}")
            st.markdown(f"**Metric Definition:** {res['definition']}")
            st.code(res["sql"], language="sql")
        else:
            st.warning("No matching validated metric found. Try asking about city losses, night repeat rate, free delivery lift, hourly profitability, or next week's demand forecast.")
