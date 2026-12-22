# Zippto Night Owl — Business Analytics, Unit Economics & Experiment Case Study

Comprehensive, reproducible analytics project evaluating **Zippto Night Owl** (00:00–03:59 IST grocery delivery across Bengaluru, Mumbai, Gurugram, and Hyderabad) and its 42,000-user randomized free-delivery experiment.

## Key Findings
- **Cleaned Population:** 316,981 delivered orders across 16 weeks (from 340,249 raw rows after removing 3,702 duplicate rows, 900 unique test orders, 10,005 refund rows, and 8,661 cancelled orders, and normalizing 102,224 UTC `legacy_pos` timestamps to IST).
- **Unit Economics:** Night orders are contribution-margin negative (**-₹21.52/order**, total **-₹631,513.43**) vs Day (**+₹97.17/order**), driven by ₹58/order night rider costs and ₹2,300/store-night fixed overhead (896 store-nights = ₹2.06M). Hyderabad (**-₹52.14/order**) and Gurugram (**-₹50.65/order**) drive 84% of night losses.
- **Experiment & Novelty Effect:** Free night delivery lifted night orders/assigned user by **+14.85%** (0.7467 vs 0.6501) overall, but **reduced contribution margin per assigned user by -4.34%** (₹311.97 vs ₹326.13, FDR p < 0.0001). Weekly lift decayed from **+36.57% (Week 1)** to **-0.03% (Week 8, p = 0.994)** with **zero daytime spillover**.
- **CFO Recommendation:** **Do NOT scale free night delivery.** Pause night shifts in Hyderabad and Gurugram; keep Bengaluru and Mumbai only on paid delivery with a minimum-order-value (MOV) test.

## Architecture
- `src/`: Modular Python pipeline (`cleaning.py`, `validation.py`, `transformations.py`, `metrics.py`, `unit_economics.py`, `experiment.py`, `forecasting.py`, `report_generator.py`)
- `sql/`: Executable DuckDB SQL (`schema.sql`, `cleaning.sql`, `metrics.sql`, `experiment.sql`, `validation.sql`)
- `dashboard/`: 8-page Dark Navy & White Streamlit + Plotly dashboard (`app.py`, `components.py`) including **Ask the Data**
- `reports/`: `CFO_Memo.pdf`, `Zippto_Final_Report.pdf`, `data_quality_report.csv`, `business_answers.csv`, `unit_economics.csv`, `experiment_results.csv`
- `tests/`: Automated pytest QA suite

## Reproducibility
```bash
pip install -r requirements.txt
python -m src.cleaning
python -m src.transformations
python -m src.metrics
python -m src.unit_economics
python -m src.experiment
python -m src.forecasting
python -m src.report_generator
pytest tests/
streamlit run dashboard/app.py
```

## Limitations
- Store-night fixed costs (₹2,300/store-night) apply only to the 16 night-enabled stores post-launch; day store rent is not in the cost sheet.
- 4-week demand forecast is trained on 56 post-launch days and assumes stable promotional intensity.
