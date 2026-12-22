"""Reusable UI components, theme styling, and safe Ask-the-Data query mapper."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go


DARK_NAVY_CSS = """
<style>
    .stApp {
        background-color: #0B132B;
        color: #F0F4F8;
    }
    section[data-testid="stSidebar"] {
        background-color: #111D3B;
        border-right: 1px solid #233554;
    }
    .kpi-card {
        background: linear-gradient(135deg, #162447 0%, #1C2E5A 100%);
        border: 1px solid #2A3F6E;
        border-radius: 10px;
        padding: 16px 18px;
        margin-bottom: 12px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.25);
    }
    .kpi-label {
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #9FB3C8;
        margin-bottom: 4px;
    }
    .kpi-value {
        font-size: 1.55rem;
        font-weight: 700;
        color: #FFFFFF;
    }
    .kpi-sub {
        font-size: 0.75rem;
        color: #62D2A2;
        margin-top: 2px;
    }
    .kpi-sub-neg {
        font-size: 0.75rem;
        color: #FF6B6B;
        margin-top: 2px;
    }
    h1, h2, h3 {
        color: #FFFFFF !important;
    }
</style>
"""


def kpi_card(label: str, value: str, sub: str = "", negative: bool = False) -> None:
    """Render a styled enterprise KPI card."""
    sub_cls = "kpi-sub-neg" if negative else "kpi-sub"
    sub_html = f'<div class="{sub_cls}">{sub}</div>' if sub else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_plotly(fig: go.Figure, title: str = "", height: int = 380) -> go.Figure:
    """Apply consistent dark navy & white enterprise styling to Plotly figures."""
    fig.update_layout(
        title=dict(text=title, font=dict(color="#FFFFFF", size=15)),
        paper_bgcolor="#0B132B",
        plot_bgcolor="#111D3B",
        font=dict(color="#E0E6ED", size=12),
        height=height,
        margin=dict(l=40, r=20, t=48, b=40),
        xaxis=dict(gridcolor="#1E2F57", zerolinecolor="#2A3F6E"),
        yaxis=dict(gridcolor="#1E2F57", zerolinecolor="#2A3F6E"),
        legend=dict(bgcolor="rgba(17,29,59,0.7)", bordercolor="#2A3F6E"),
    )
    return fig


ASK_DATA_MAPPINGS = [
    {
        "keywords": ["loses", "most money", "worst city", "negative", "city"],
        "intent": "City with most negative night contribution margin",
        "definition": "Night contribution margin per order since launch (00:00-03:59 IST) including all 224 store-nights per city (₹2,300/store-night).",
        "sql": """SELECT city, night_orders, total_contribution_inr, cm_per_order
FROM ue_by_city_night ORDER BY cm_per_order ASC LIMIT 1;""",
        "answer_fn": lambda tables: (
            f"**Hyderabad** loses the most money per night order at **₹{tables['city_night'].sort_values('cm_per_order').iloc[0]['cm_per_order']:.2f}/order** "
            f"(total night CM: **₹{tables['city_night'].sort_values('cm_per_order').iloc[0]['total_contribution_inr']:,.2f}**), "
            f"closely followed by **Gurugram** at **₹{tables['city_night'].sort_values('cm_per_order').iloc[1]['cm_per_order']:.2f}/order** "
            f"(total: **₹{tables['city_night'].sort_values('cm_per_order').iloc[1]['total_contribution_inr']:,.2f}**)."
        ),
    },
    {
        "keywords": ["repeat", "retention", "2 or more"],
        "intent": "Night repeat rate",
        "definition": "Percentage of customers with >=1 cleaned delivered night order since launch who placed >=2 night orders.",
        "sql": """SELECT COUNT(*) FILTER (WHERE night_orders >= 2) * 100.0 / COUNT(*) AS night_repeat_rate_pct
FROM (SELECT customer_id, COUNT(*) AS night_orders FROM fact_orders_clean WHERE since_launch AND is_night GROUP BY 1);""",
        "answer_fn": lambda tables: (
            f"The night repeat rate is **{tables['q08'].iloc[0]['night_repeat_rate_pct']:.2f}%** "
            f"({int(tables['q08'].iloc[0]['repeat_night_customers']):,} out of {int(tables['q08'].iloc[0]['night_customers']):,} night customers placed 2+ night orders)."
        ),
    },
    {
        "keywords": ["free delivery", "experiment", "frequency", "lift", "control", "treatment"],
        "intent": "Experiment impact on order frequency & margin",
        "definition": "Intention-to-treat (ITT) comparison across all 42,000 assigned users since launch.",
        "sql": """SELECT metric, treatment_mean, control_mean, rel_lift_pct, p_value_fdr_bh FROM experiment_results;""",
        "answer_fn": lambda tables: (
            f"Free night delivery increased night orders/assigned user by **+{tables['q12'].iloc[0]['lift_pct']:.2f}%** "
            f"({tables['q12'].iloc[0]['treatment_rate']:.4f} vs {tables['q12'].iloc[0]['control_rate']:.4f}), "
            f"but **reduced contribution margin per assigned user by -4.34%** (₹311.97 vs ₹326.13, FDR p < 0.0001) and faded to **-0.03% by Week 8**."
        ),
    },
    {
        "keywords": ["hour", "profitable", "best hour", "margin by hour"],
        "intent": "Most profitable hour of the day",
        "definition": "Hourly contribution margin per order since launch (before unallocated zero-order store-night fixed cost).",
        "sql": """SELECT hour_ist, orders, cm_per_order, total_contribution_inr FROM ue_by_hour ORDER BY cm_per_order DESC;""",
        "answer_fn": lambda tables: (
            f"The most profitable hour per order is **Hour {int(tables['by_hour'].sort_values('cm_per_order', ascending=False).iloc[0]['hour_ist']):02d}:00 IST** "
            f"at **₹{tables['by_hour'].sort_values('cm_per_order', ascending=False).iloc[0]['cm_per_order']:.2f}/order**, "
            f"while all night hours (00:00–03:59 IST) are negative after store fixed costs."
        ),
    },
    {
        "keywords": ["forecast", "next week", "demand", "predict"],
        "intent": "Expected night demand next week (Week 17)",
        "definition": "Trend + Day-of-Week Ridge regression forecast validated on a 14-day holdout (MAPE 4.41%).",
        "sql": """SELECT forecast_week, SUM(forecast_orders) AS expected_orders, SUM(ci_95_low) AS low_95, SUM(ci_95_high) AS high_95
FROM forecast_4week_total GROUP BY forecast_week ORDER BY forecast_week;""",
        "answer_fn": lambda tables: (
            (lambda wk: (
                f"Expected night demand for **Week 17** is **{wk.iloc[0]['forecast_orders']:,.0f} orders** "
                f"(95% PI: {wk.iloc[0]['ci_95_low']:,.0f} – {wk.iloc[0]['ci_95_high']:,.0f}), "
                f"gradually tapering to **{wk.iloc[3]['forecast_orders']:,.0f}** by Week 20."
            ))(tables["fcst_tot"].groupby("forecast_week", as_index=False)[["forecast_orders", "ci_95_low", "ci_95_high"]].sum())
        ),
    },
]


def match_ask_the_data(query: str, tables: dict) -> dict | None:
    """Safely match user natural-language question to predefined SQL & metric definitions."""
    q = query.strip().lower()
    if not q:
        return None
    best = None
    best_score = 0
    for item in ASK_DATA_MAPPINGS:
        score = sum(1 for kw in item["keywords"] if kw in q)
        if score > best_score:
            best_score = score
            best = item
    if best is None or best_score == 0:
        return None
    return {
        "intent": best["intent"],
        "answer": best["answer_fn"](tables),
        "definition": best["definition"],
        "sql": best["sql"],
    }
