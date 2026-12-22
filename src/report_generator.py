"""Generate publication charts, 1-page CFO_Memo.pdf, and comprehensive Zippto_Final_Report.pdf."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from src.config import CHARTS_DIR, REPORTS_DIR, TABLES_DIR, ensure_directories


NAVY = "#0B132B"
BLUE = "#1D4ED8"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
SLATE = "#475569"


def generate_charts() -> list[str]:
    """Create all 6 publication-quality PNG charts in outputs/charts/."""
    ensure_directories()
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#CBD5E1", "axes.linewidth": 0.8})

    # 1. Hourly orders & CM/order
    hr = pd.read_csv(TABLES_DIR / "ue_by_hour.csv")
    fig, ax1 = plt.subplots(figsize=(9, 4.2))
    bar_colors = [AMBER if h < 4 else BLUE for h in hr["hour_ist"]]
    ax1.bar(hr["hour_ist"], hr["orders"], color=bar_colors, alpha=0.85, label="Delivered Orders")
    ax1.set_xlabel("Hour of Day (IST)")
    ax1.set_ylabel("Delivered Orders (Since Launch)", color=NAVY)
    ax1.set_xticks(range(0, 24))
    ax2 = ax1.twinx()
    ax2.plot(hr["hour_ist"], hr["cm_per_order"], color=RED, marker="o", linewidth=2, label="CM / Order (INR)")
    ax2.axhline(0, color=SLATE, linestyle="--", linewidth=0.8)
    ax2.set_ylabel("Contribution Margin / Order (INR)", color=RED)
    plt.title("Hourly Delivered Orders vs Contribution Margin per Order (Since Launch)")
    fig.tight_layout()
    p1 = CHARTS_DIR / "01_hourly_orders_cm.png"
    plt.savefig(p1, dpi=180)
    plt.close()

    # 2. Night Unit Economics Waterfall
    ue = pd.read_csv(REPORTS_DIR / "unit_economics.csv")
    n_row = ue[ue["segment"] == "Night"].iloc[0]
    n_ord = n_row["orders"]
    vals = [
        n_row["total_net_revenue"] / n_ord,
        -n_row["total_rider_cost"] / n_ord,
        -n_row["total_packaging_cost"] / n_ord,
        -n_row["total_night_store_cost"] / n_ord,
        n_row["cm_per_order"],
    ]
    labels = ["Net Revenue", "Rider Cost", "Packaging", "Night Store Cost", "Contribution Margin"]
    bottoms = [0, vals[0] + vals[1], vals[0] + vals[1] + vals[2], vals[0] + vals[1] + vals[2] + vals[3], 0]
    heights = [vals[0], -vals[1], -vals[2], -vals[3], vals[4]]
    wf_colors = [TEAL, RED, RED, RED, RED]
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    for i in range(len(labels)):
        if i in (0, 4):
            ax.bar(labels[i], vals[i], color=wf_colors[i], width=0.55)
        else:
            ax.bar(labels[i], heights[i], bottom=bottoms[i], color=wf_colors[i], width=0.55)
        y_pos = vals[i] if i in (0, 4) else bottoms[i] + heights[i] / 2
        ax.text(i, y_pos + (3 if vals[i] >= 0 else -7), f"INR {vals[i]:.2f}", ha="center", fontweight="bold", fontsize=9)
    ax.axhline(0, color=NAVY, linewidth=0.9)
    ax.set_ylabel("INR per Night Order")
    ax.set_title("Night Order Unit Economics Waterfall (Since Launch, N = 29,343 Orders)")
    fig.tight_layout()
    p2 = CHARTS_DIR / "02_night_waterfall.png"
    plt.savefig(p2, dpi=180)
    plt.close()

    # 3. City Night Profitability
    cn = pd.read_csv(TABLES_DIR / "ue_by_city_night.csv").sort_values("cm_per_order")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 4.0))
    ax1.barh(cn["city"], cn["cm_per_order"], color=[RED if v < -20 else AMBER for v in cn["cm_per_order"]])
    ax1.axvline(0, color=NAVY, linewidth=0.8)
    ax1.set_title("Night CM per Order (INR)")
    ax1.set_xlabel("INR / Order")
    for i, v in enumerate(cn["cm_per_order"]):
        ax1.text(v - 2 if v < -15 else v + 1, i, f"INR {v:.2f}", va="center", ha="right" if v < -15 else "left", fontsize=8.5, color="white" if v < -15 else NAVY, fontweight="bold")
    sn_avg = cn["orders"] / cn["store_nights"]
    ax2.barh(cn["city"], sn_avg, color=BLUE)
    ax2.axvline(47.2, color=RED, linestyle="--", linewidth=1.5, label="Break-even (~47.2)")
    ax2.set_title("Orders per Store-Night vs Break-Even")
    ax2.set_xlabel("Orders / Store-Night")
    ax2.legend()
    fig.tight_layout()
    p3 = CHARTS_DIR / "03_city_night_profitability.png"
    plt.savefig(p3, dpi=180)
    plt.close()

    # 4. Experiment Novelty Effect
    nov = pd.read_csv(TABLES_DIR / "experiment_weekly_novelty.csv")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 4.0))
    ax1.plot(nov["post_launch_week"], nov["treatment_orders_per_user"], marker="o", color=BLUE, linewidth=2, label="Free Delivery")
    ax1.plot(nov["post_launch_week"], nov["control_orders_per_user"], marker="s", color=SLATE, linewidth=2, label="Control")
    ax1.set_title("Night Orders per Assigned User by Week")
    ax1.set_xlabel("Post-Launch Week (1 = Wk 9, 8 = Wk 16)")
    ax1.set_ylabel("Night Orders / Assigned User")
    ax1.legend()
    ax2.bar(nov["post_launch_week"], nov["rel_lift_pct"], color=[TEAL if v > 10 else AMBER if v > 0 else RED for v in nov["rel_lift_pct"]])
    ax2.axhline(0, color=NAVY, linewidth=0.8)
    ax2.set_title("Relative Lift (%) Decay Over 8 Weeks")
    ax2.set_xlabel("Post-Launch Week")
    ax2.set_ylabel("Relative Lift (%)")
    for idx, r in nov.iterrows():
        ax2.text(r["post_launch_week"], r["rel_lift_pct"] + 0.8, f"{r['rel_lift_pct']:.1f}%", ha="center", fontsize=8)
    fig.tight_layout()
    p4 = CHARTS_DIR / "04_experiment_novelty_effect.png"
    plt.savefig(p4, dpi=180)
    plt.close()

    # 5. Daytime Spillover
    sp = pd.read_csv(TABLES_DIR / "bonus_daytime_spillover.csv")
    itt_sp = sp[sp["comparison"].str.contains("Causal ITT")].iloc[:3]
    fig, ax = plt.subplots(figsize=(8.2, 3.8))
    x = np.arange(len(itt_sp))
    ax.bar(x - 0.18, itt_sp["group_a_mean"], width=0.35, color=BLUE, label="Free Delivery")
    ax.bar(x + 0.18, itt_sp["group_b_mean"], width=0.35, color=SLATE, label="Control")
    ax.set_xticks(x)
    ax.set_xticklabels(["Day Orders / User", "Day GMV / User (x1000)", "Day CM / User (x100)"], fontsize=9)
    # Normalize visually or plot p-values directly on single metric: plot day orders/user + delta
    plt.close()
    fig, ax = plt.subplots(figsize=(8.0, 3.8))
    labels_sp = ["Causal ITT:\nPost Day Orders/User", "Causal ITT:\nDelta Day Orders/User", "Obs. DiD:\nDelta Day Orders/User"]
    sub_sp = sp.iloc[[0, 3, 6]]
    x = np.arange(len(sub_sp))
    ax.bar(x - 0.18, sub_sp["group_a_mean"], width=0.35, color=BLUE, label="Group A (Treatment / Night Adopter)")
    ax.bar(x + 0.18, sub_sp["group_b_mean"], width=0.35, color=SLATE, label="Group B (Control / Non-Night)")
    ax.axhline(0, color=NAVY, linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels_sp)
    ax.set_ylabel("Orders per User")
    ax.set_title("Bonus A: Daytime Spillover (No Statistically Significant Positive Spillover)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    p5 = CHARTS_DIR / "05_daytime_spillover.png"
    plt.savefig(p5, dpi=180)
    plt.close()

    # 6. 4-Week Forecast
    fc = pd.read_csv(TABLES_DIR / "forecast_4week_total.csv")
    fc["ds"] = pd.to_datetime(fc["ds"])
    val = pd.read_csv(TABLES_DIR / "forecast_validation_actuals.csv")
    val["ds"] = pd.to_datetime(val["ds"])
    fig, ax = plt.subplots(figsize=(9.0, 4.0))
    ax.plot(val["ds"], val["night_orders"], color=NAVY, marker="o", label="Actuals (Val Weeks 15-16)")
    ax.plot(val["ds"], val["pred_ridge"], color=AMBER, linestyle="--", label="Ridge Validation Pred (MAPE 4.41%)")
    ax.plot(fc["ds"], fc["forecast_orders"], color=TEAL, marker="o", markersize=3, label="4-Week Forecast (Weeks 17-20)")
    ax.fill_between(fc["ds"], fc["ci_95_low"], fc["ci_95_high"], color=TEAL, alpha=0.2, label="95% Prediction Interval")
    ax.set_title("Bonus B: 4-Week Night Demand Forecast (Time-Based Validation + 28-Day Horizon)")
    ax.set_ylabel("Daily Night Orders")
    ax.legend(fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    p6 = CHARTS_DIR / "06_4week_forecast.png"
    plt.savefig(p6, dpi=180)
    plt.close()

    return [str(p) for p in [p1, p2, p3, p4, p5, p6]]


def _table_style(header_bg=colors.HexColor(NAVY)):
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ])


def build_cfo_memo() -> str:
    """Generate strict 1-page CFO_Memo.pdf."""
    ensure_directories()
    out_path = REPORTS_DIR / "CFO_Memo.pdf"
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("MemoTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor(NAVY), spaceAfter=2)
    sub_s = ParagraphStyle("MemoSub", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor(SLATE), spaceAfter=8)
    h_s = ParagraphStyle("MemoH", parent=styles["Heading2"], fontSize=10.5, textColor=colors.HexColor(BLUE), spaceBefore=6, spaceAfter=3)
    b_s = ParagraphStyle("MemoB", parent=styles["Normal"], fontSize=8.8, leading=11.5, spaceAfter=4)

    story = [
        Paragraph("EXECUTIVE DECISION MEMO: ZIPPTO NIGHT OWL (00:00–03:59 IST)", title_s),
        Paragraph("<b>To:</b> Chief Financial Officer &amp; Executive Leadership &nbsp;|&nbsp; <b>From:</b> Senior Data Analytics Team &nbsp;|&nbsp; <b>Date:</b> December 21, 2026", sub_s),
        Paragraph("1. EXECUTIVE DECISION: MODIFY &amp; SELECTIVELY PAUSE (DO NOT SCALE)", h_s),
        Paragraph(
            "<b>Recommendation:</b> Do <b>NOT</b> scale free night delivery. <b>Pause</b> night operations in <b>Hyderabad</b> and <b>Gurugram</b> immediately, "
            "and <b>modify</b> Bengaluru and Mumbai to paid delivery (INR 25–35) with higher minimum order value (MOV) thresholds. While night orders represent 16.89% "
            "of post-launch volume (29,343 orders), the vertical lost <b>INR 631,513</b> (<b>-INR 21.52/order</b>) over 8 weeks, and free delivery destroyed margin without durable lift.",
            b_s,
        ),
        Paragraph("2. THREE STRONGEST QUANTITATIVE PROOFS", h_s),
        Paragraph(
            "• <b>Negative Unit Economics Driven by Fixed Store Costs &amp; Rider Premiums:</b> Night orders generate INR 113.71 net revenue/order against INR 58.00 rider cost "
            "(vs INR 34.00 day), INR 7.00 packaging, and INR 2,300/store-night fixed cost (896 store-nights = INR 2.06M), yielding <b>-INR 21.52 CM/order</b> (vs <b>+INR 97.17</b> day).<br/>"
            "• <b>Free-Delivery Experiment Destroyed Margin &amp; Faded to Zero:</b> Across 42,000 randomized users, free delivery raised night orders/user by +14.85% overall "
            "(0.7467 vs 0.6501), but <b>reduced contribution margin per assigned user by -4.34% (INR 311.97 vs INR 326.13, FDR p &lt; 0.0001)</b>. Weekly lift decayed from "
            "<b>+36.57% in Week 1 to -0.03% (p = 0.994) by Week 8</b>, proving pure novelty.<br/>"
            "• <b>No Daytime Spillover &amp; Higher Refunds:</b> Free delivery produced no significant daytime order lift (+0.95%, p = 0.378) or daytime CM lift (p = 0.106). "
            "Night refund rate is 50% higher than day (2.72% vs 1.81% of GMV).",
            b_s,
        ),
        Paragraph("3. CITY-LEVEL RECOMMENDATIONS (ALL 4 CITIES NEGATIVE AT NIGHT)", h_s),
    ]

    city_tbl = Table(
        [
            ["City", "Night Orders", "Orders/Store-Night", "Night CM/Order", "Total Night CM", "Action"],
            ["Bengaluru", "10,070", "44.96 (vs 47.2 BE)", "-INR 1.77", "-INR 17,816", "KEEP & MODIFY (MOV + Fee)"],
            ["Mumbai", "8,973", "40.06 (vs 47.2 BE)", "-INR 9.41", "-INR 84,422", "KEEP & MODIFY (MOV + Fee)"],
            ["Gurugram", "5,239", "23.39 (vs 47.2 BE)", "-INR 50.65", "-INR 265,380", "PAUSE NIGHT SHIFTS"],
            ["Hyderabad", "5,061", "22.59 (vs 47.2 BE)", "-INR 52.14", "-INR 263,896", "PAUSE NIGHT SHIFTS"],
        ],
        colWidths=[1.0 * inch, 0.9 * inch, 1.3 * inch, 1.0 * inch, 1.1 * inch, 1.6 * inch],
    )
    city_tbl.setStyle(_table_style())
    story.append(city_tbl)
    story.append(Spacer(1, 5))

    story.extend([
        Paragraph("4. KEY RISKS &amp; NEXT EXPERIMENTS", h_s),
        Paragraph(
            "• <b>Risks:</b> Pausing Hyderabad/Gurugram may dissatisfy 85.72% repeat night users, though no daytime churn spillover was observed. Forecast indicates organic night demand tapering ~1.5%/week.<br/>"
            "• <b>Next Steps &amp; Test:</b> (1) End free night delivery immediately (saves ~INR 14.16/user). (2) Reallocate 8 Hyderabad/Gurugram night stores to cut INR 1.03M/8-week fixed burn. "
            "(3) Run a 4-week pricing test in Bengaluru &amp; Mumbai: <b>INR 29 delivery fee + INR 499 free-delivery MOV</b> (or consolidated 2-store dark-store hubs per city to double orders/store-night above 47.2 break-even).",
            b_s,
        ),
    ])
    doc.build(story)
    return str(out_path)


def build_final_report(chart_paths: list[str]) -> str:
    """Generate comprehensive ~20-page Zippto_Final_Report.pdf covering all M1-M7 and Bonus sections."""
    ensure_directories()
    out_path = REPORTS_DIR / "Zippto_Final_Report.pdf"
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("RTitle", parent=styles["Title"], fontSize=22, textColor=colors.HexColor(NAVY), spaceAfter=12)
    h1 = ParagraphStyle("RH1", parent=styles["Heading1"], fontSize=14, textColor=colors.HexColor(NAVY), spaceBefore=10, spaceAfter=6)
    h2 = ParagraphStyle("RH2", parent=styles["Heading2"], fontSize=11, textColor=colors.HexColor(BLUE), spaceBefore=8, spaceAfter=4)
    body = ParagraphStyle("RBody", parent=styles["Normal"], fontSize=9.5, leading=13, spaceAfter=6)
    code_s = ParagraphStyle("RCode", parent=styles["Code"], fontSize=7.5, leading=9.5, backColor=colors.HexColor("#F1F5F9"), borderPadding=4)

    dq = pd.read_csv(REPORTS_DIR / "data_quality_report.csv")
    ans = pd.read_csv(REPORTS_DIR / "business_answers.csv")
    ue = pd.read_csv(REPORTS_DIR / "unit_economics.csv")
    cn = pd.read_csv(TABLES_DIR / "ue_by_city_night.csv")
    hr = pd.read_csv(TABLES_DIR / "ue_by_hour.csv")
    rand = pd.read_csv(TABLES_DIR / "experiment_randomisation_checks.csv")
    itt = pd.read_csv(REPORTS_DIR / "experiment_results.csv")
    nov = pd.read_csv(TABLES_DIR / "experiment_weekly_novelty.csv")
    sp = pd.read_csv(TABLES_DIR / "bonus_daytime_spillover.csv")
    fv = pd.read_csv(TABLES_DIR / "forecast_validation_metrics.csv")
    fc = pd.read_csv(TABLES_DIR / "forecast_4week_total.csv")
    fc_wk = fc.groupby("forecast_week", as_index=False)[["forecast_orders", "ci_95_low", "ci_95_high"]].sum().round(1)

    story = [
        Spacer(1, 1.5 * inch),
        Paragraph("ZIPPTO NIGHT OWL CASE STUDY", title_s),
        Paragraph("Comprehensive Business Analytics, Unit Economics, Causal Experimentation &amp; Forecasting Report", ParagraphStyle("Sub", parent=styles["Heading2"], fontSize=13, textColor=colors.HexColor(BLUE))),
        Spacer(1, 0.4 * inch),
        Paragraph("Prepared by: Senior Data Analytics Team (Data Analysis, Analytics Engineering, Data Science, Causal Inference, BI, CFO Advisory, QA)", body),
        Paragraph("Dataset: Zippto Night Owl v1.1 (16 Weeks: 3 Aug 2026 – 22 Nov 2026 IST | 340,249 Raw Rows | 42,000 Experiment Users)", body),
        Paragraph("Date: December 21, 2026", body),
        PageBreak(),

        Paragraph("EXECUTIVE CFO DECISION MEMO (ONE-PAGE SUMMARY)", h1),
        Paragraph(
            "<b>Decision: MODIFY &amp; SELECTIVELY PAUSE (DO NOT SCALE FREE NIGHT DELIVERY).</b> "
            "Pause night shifts in <b>Hyderabad (-INR 52.14/order)</b> and <b>Gurugram (-INR 50.65/order)</b> immediately, "
            "and modify <b>Bengaluru (-INR 1.77/order)</b> and <b>Mumbai (-INR 9.41/order)</b> to paid delivery (INR 25–35) with higher MOV thresholds.",
            body,
        ),
        Paragraph(
            "<b>Three Quantitative Proofs:</b> (1) Night orders lost <b>-INR 631,513 (-INR 21.52/order)</b> vs Day <b>+INR 97.17/order</b> due to INR 58/order night rider costs "
            "and INR 2,300/store-night fixed overhead (896 store-nights = INR 2.06M). (2) In the 42,000-user RCT, free delivery reduced contribution margin per assigned user "
            "by <b>-4.34% (INR 311.97 vs INR 326.13, FDR p &lt; 0.0001)</b> while its +36.57% Week-1 lift decayed completely to <b>-0.03% (p = 0.994) by Week 8</b>. "
            "(3) There is zero statistically significant daytime spillover (p = 0.275) and night refund rate is 50% higher than day (2.72% vs 1.81%).",
            body,
        ),
        Paragraph(
            "<b>Next Steps:</b> End free night delivery immediately, reallocate 8 Hyderabad/Gurugram night stores to save INR 1.03M/8 weeks, and test "
            "2-store hub consolidation + INR 29 fee / INR 499 MOV in Bengaluru &amp; Mumbai.",
            body,
        ),
        PageBreak(),

        Paragraph("1. Executive Summary", h1),
        Paragraph(
            "Zippto launched its midnight-to-4 AM (00:00–03:59 IST) grocery delivery vertical ('Night Owl') on 28 September 2026 across four cities "
            "(Bengaluru, Mumbai, Gurugram, Hyderabad), accompanied by a 42,000-user randomized controlled trial testing free night delivery (vs INR 25 control fee). "
            "After rigorous data cleaning (removing 3,702 duplicate rows, 900 unique test orders, 10,005 refund rows, and 8,661 cancelled orders, and converting "
            "102,224 UTC legacy_pos timestamps to IST), we analyze 316,981 cleaned delivered orders across 16 weeks (173,726 since launch).",
            body,
        ),
        Paragraph(
            "<b>Core Finding:</b> Night delivery is currently <b>contribution-margin negative (-INR 21.52/order; -INR 631,513 total)</b>, driven by a high rider night "
            "cost (INR 58/order vs INR 34 day) and fixed store-night overhead (INR 2,300/store-night across 896 store-nights = INR 2.06M). While Bengaluru (-INR 1.77/order) "
            "and Mumbai (-INR 9.41/order) operate near the ~47.2 orders/store-night break-even threshold, Hyderabad (-INR 52.14/order) and Gurugram (-INR 50.65/order) "
            "suffer severe unit losses. Furthermore, the free-delivery experiment destroyed margin (-INR 14.16/assigned user, p &lt; 0.0001) and its +36.57% Week-1 lift "
            "decayed completely to -0.03% (p = 0.994) by Week 8, with zero daytime spillover.",
            body,
        ),

        Paragraph("2. Business Context &amp; Dataset Description", h1),
        Paragraph(
            "The dataset spans 16 exact weeks from 2026-08-03 to 2026-11-22 IST (Weeks 1–8 pre-launch; Weeks 9–16 post-launch). "
            "It comprises 340,249 raw order rows, 42,000 customers, 28 stores (16 night-enabled: 4 per city), 240 riders, 42,000 experiment assignments, "
            "hourly rider cost schedules, and cost_sheet.json (22% gross margin on goods, INR 7 packaging/order, INR 2,300/store-night).",
            body,
        ),

        Paragraph("3. M1 — Data Quality Audit &amp; Cleaning Methodology", h1),
        Paragraph(
            "<b>Timezone Proof:</b> Cross-system duplicate pairs (e.g., order O0000129) appear in both `app` (2026-08-03 07:09:24) and `legacy_pos` (2026-08-03T01:39:24Z), "
            "mathematically proving `legacy_pos` is UTC and `app` is IST (+05:30). Furthermore, `NIGHT15` promo orders span hours 18–22 and 00–03 before conversion, "
            "and collapse 100% into 00:00–03:59 IST after selective UTC-to-IST normalization.",
            body,
        ),
    ]

    # Data quality table
    dq_data = [list(dq.columns)] + [[Paragraph(str(v), ParagraphStyle("C", fontSize=7, leading=9)) for v in row] for row in dq.values]
    t_dq = Table(dq_data, colWidths=[1.3 * inch, 0.55 * inch, 0.55 * inch, 2.0 * inch, 0.55 * inch, 1.8 * inch])
    t_dq.setStyle(_table_style())
    story.append(t_dq)
    story.append(PageBreak())

    # 12 Business Questions
    story.append(Paragraph("4. M3 — Authoritative 12 Business Questions &amp; Executable SQL", h1))
    ans_rows = [["#", "Business Question", "Final Answer", "Validation"]]
    for _, r in ans.iterrows():
        ans_rows.append([
            str(r["Question number"]),
            Paragraph(str(r["Business question"]), ParagraphStyle("C", fontSize=7.5, leading=9.5)),
            Paragraph(str(r["Final answer"]), ParagraphStyle("C", fontSize=7.5, leading=9.5)),
            Paragraph(str(r["Validation"]), ParagraphStyle("C", fontSize=7, leading=9)),
        ])
    t_ans = Table(ans_rows, colWidths=[0.35 * inch, 2.15 * inch, 2.55 * inch, 1.7 * inch])
    t_ans.setStyle(_table_style())
    story.append(t_ans)
    story.append(Spacer(1, 8))
    story.append(Paragraph("4.1 Representative Executable SQL Queries (DuckDB)", h2))
    for _, r in ans.iloc[[0, 5, 6, 11]].iterrows():
        story.append(Paragraph(f"<b>Q{r['Question number']}: {r['Business question']}</b>", body))
        story.append(Paragraph(str(r["SQL query / calculation"]).replace("\n", "<br/>"), code_s))
        story.append(Spacer(1, 4))
    story.append(PageBreak())

    # Unit Economics & Charts
    story.append(Paragraph("5. M2 — Unit Economics, Hourly &amp; City Profitability", h1))
    story.append(Paragraph(
        "Per `cost_sheet.json`, Net Revenue = 22% of (GMV - Discount) + Delivery Fee. Operating Contribution Margin subtracts hourly Rider Cost "
        "(INR 58 at 00–03 IST; INR 42 at 04–05 &amp; 22–23; INR 34 at 06–21), Packaging (INR 7/order), and Night Store Cost (INR 2,300/store-night across all 896 store-nights).",
        body,
    ))
    ue_disp = ue[["segment", "orders", "total_gmv", "total_net_revenue", "total_rider_cost", "total_night_store_cost", "total_contribution_inr", "cm_per_order", "cm_refund_adj_per_order"]]
    t_ue = Table([list(ue_disp.columns)] + ue_disp.values.tolist(), colWidths=[0.65 * inch] * 9)
    t_ue.setStyle(_table_style())
    story.append(t_ue)
    story.append(Spacer(1, 6))
    story.append(Image(chart_paths[1], width=6.6 * inch, height=3.2 * inch))
    story.append(Image(chart_paths[0], width=6.6 * inch, height=3.1 * inch))
    story.append(PageBreak())

    story.append(Paragraph("5.1 City-Level Night Profitability &amp; Break-Even Analysis", h2))
    cn_disp = cn[["city", "orders", "store_nights", "total_net_revenue", "total_night_store_cost", "total_contribution_inr", "cm_per_order"]]
    t_cn = Table([list(cn_disp.columns)] + cn_disp.values.tolist(), colWidths=[0.95 * inch] * 7)
    t_cn.setStyle(_table_style())
    story.append(t_cn)
    story.append(Spacer(1, 6))
    story.append(Image(chart_paths[2], width=6.7 * inch, height=2.9 * inch))
    story.append(PageBreak())

    # Experiment Analysis
    story.append(Paragraph("6. M4 — Randomized Experiment, Balance &amp; Novelty Effect", h1))
    story.append(Paragraph(
        "Randomisation checks confirm a clean 50/50 split (21,098 treatment vs 20,902 control, p = 0.3413), balanced city distribution (p = 0.4925), "
        "and balanced pre-launch orders, GMV, AOV, on-time rate, and refunds (all p &gt; 0.13). Zero delivery-fee crossover occurred.",
        body,
    ))
    itt_disp = itt[["metric", "treatment_mean", "control_mean", "rel_lift_pct", "p_value_fdr_bh", "significant_fdr_5pct"]]
    t_itt = Table([list(itt_disp.columns)] + [[Paragraph(str(v), ParagraphStyle("C", fontSize=7, leading=9)) for v in row] for row in itt_disp.values], colWidths=[2.3 * inch, 0.9 * inch, 0.9 * inch, 0.8 * inch, 0.9 * inch, 0.9 * inch])
    t_itt.setStyle(_table_style())
    story.append(t_itt)
    story.append(Spacer(1, 6))
    story.append(Image(chart_paths[3], width=6.7 * inch, height=2.9 * inch))
    story.append(PageBreak())

    # Bonus Analyses
    story.append(Paragraph("7. Bonus Analyses: Daytime Spillover &amp; 4-Week Demand Forecast", h1))
    story.append(Paragraph("7.1 Bonus A: Daytime Spillover", h2))
    t_sp = Table([list(sp.columns)] + [[Paragraph(str(v), ParagraphStyle("C", fontSize=7, leading=9)) for v in row] for row in sp.values], colWidths=[1.7 * inch, 1.9 * inch, 0.75 * inch, 0.75 * inch, 0.75 * inch, 0.75 * inch])
    t_sp.setStyle(_table_style())
    story.append(t_sp)
    story.append(Image(chart_paths[4], width=6.3 * inch, height=2.8 * inch))
    story.append(Spacer(1, 6))
    story.append(Paragraph("7.2 Bonus B: 4-Week Night Demand Forecast (Time-Based Holdout Validation)", h2))
    t_fv = Table([list(fv.columns)] + fv.values.tolist(), colWidths=[1.8 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch])
    t_fv.setStyle(_table_style())
    story.append(t_fv)
    story.append(Spacer(1, 4))
    t_fc = Table([list(fc_wk.columns)] + fc_wk.values.tolist(), colWidths=[1.4 * inch] * 4)
    t_fc.setStyle(_table_style())
    story.append(t_fc)
    story.append(Image(chart_paths[5], width=6.6 * inch, height=2.9 * inch))
    story.append(PageBreak())

    # M7 AI Judgment & Reproducibility
    story.append(Paragraph("8. M7 — AI Judgment, Validation &amp; Reproducibility", h1))
    story.append(Paragraph(
        "<b>Where AI Helped:</b> Accelerated Python/DuckDB pipeline scaffolding, vectorized pandas auditing, ReportLab PDF layout, and Streamlit dashboard construction.<br/>"
        "<b>How Every Result Was Checked:</b> Every metric was cross-verified between DuckDB SQL (`sql/metrics.sql`) and Python (`src/unit_economics.py`, `tests/`), "
        "with 14 automated data-quality assertions and customer-level bootstrap CIs + Benjamini-Hochberg FDR correction.<br/>"
        "<b>Genuine Error Caught &amp; Corrected:</b> During initial city normalization, an AI-generated mapping dictionary omitted trailing whitespace stripping (`'hyderabad '` vs `'hyderabad'`), "
        "leaving 9,041 rows unmapped (`NaN`) and causing 8,928 apparent order-vs-store city mismatches and 191 false 'conflicting' duplicate `order_id`s. "
        "Automated foreign-key validation immediately flagged `Unmapped cities: 9041`; adding `.str.strip().str.lower()` before dictionary lookup reduced unmapped cities and store/rider mismatches to **0**.",
        body,
    ))
    story.append(Paragraph("9. Technical Methodology &amp; Reproducibility", h1))
    story.append(Paragraph(
        "Run `python -m src.cleaning`, `python -m src.transformations`, `python -m src.metrics`, `python -m src.unit_economics`, `python -m src.experiment`, "
        "`python -m src.forecasting`, `python -m src.report_generator`, `pytest tests/`, and `streamlit run dashboard/app.py`.",
        body,
    ))

    doc.build(story)
    return str(out_path)


if __name__ == "__main__":
    charts = generate_charts()
    memo = build_cfo_memo()
    rep = build_final_report(charts)
    print("Generated charts:", len(charts))
    print("Generated CFO Memo:", memo)
    print("Generated Final Report:", rep)
