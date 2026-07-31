# 📊 Executive BI & Data Storytelling Dashboard

**Author:** Jean Carlos Rojas Herrera (`RojasJeanDL`)
**Target roles:** Data Analyst · BI Developer · AI Trainer

### ▶️ **[Open the live dashboard](https://rojasjeandl-bi-dashboard.streamlit.app/)** — no install required

[![Live demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://rojasjeandl-bi-dashboard.streamlit.app/)
[![Tests](https://github.com/RojasJeanDL/dashboard-data-storytelling/actions/workflows/tests.yml/badge.svg)](https://github.com/RojasJeanDL/dashboard-data-storytelling/actions/workflows/tests.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.30%2B-FF4B4B.svg)](https://streamlit.io)
[![Plotly](https://img.shields.io/badge/Plotly-5.18%2B-3F4F75.svg)](https://plotly.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Bilingual](https://img.shields.io/badge/UI-English%20%7C%20Español-9cf.svg)](#)

> ### ⚠️ This dashboard runs on synthetic data
> Every record is **generated deterministically from a fixed seed** by
> [`src/data_pipeline.py`](src/data_pipeline.py). It represents no real company,
> customer or transaction. The point of the project is the **modelling and
> engineering**, not the business conclusions.
>
> *Todos los datos son **sintéticos**, generados de forma determinista con semilla
> fija. No representan ninguna empresa, cliente ni transacción real.*

---

![Executive dashboard, dark theme](images/01_dashboard_overview_dark.png)

---

## 🇬🇧 What this is

An executive Business Intelligence dashboard built on a **Star Schema** over
**25,000 synthetic B2B/B2C orders — 45,561 order lines** (2024–2025), implementing
Python equivalents of Power BI **DAX** measures and presenting them as a
**three-level visual hierarchy** with a written analytical narrative.

The fact table is at **order-line grain**: an order carries one or more product
lines, exactly as a real order management system records it. That is what makes
Average Order Value a genuine basket metric rather than an average line value.

**Level 1 — Executive summary.** Four KPI cards: revenue with YoY, gross profit
and margin, orders with basket-level AOV and lines per order, Pareto top-20%
concentration.
**Level 2 — Dynamics.** Monthly revenue trajectory with YoY growth on a secondary
axis; gross margin by product category.
**Level 3 — Distribution & audit.** Empirical Lorenz curve for the Pareto 80/20
test, regional revenue vs gross profit, and a filterable, exportable order table.

## 🇪🇸 Qué es

Un dashboard ejecutivo de Business Intelligence construido sobre un **Esquema
Estrella** de 25.000 pedidos sintéticos B2B/B2C — **45.561 líneas de pedido**
(2024–2025), que implementa en Python los equivalentes de las medidas **DAX** de
Power BI y los presenta en una **jerarquía visual de tres niveles** con narrativa
analítica escrita.

La tabla de hechos tiene **grano de línea de pedido**: un pedido agrupa una o más
líneas de producto, como lo registra un sistema de gestión de pedidos real. Es lo
que convierte el ticket medio (AOV) en una métrica de cesta legítima.

---

## 📸 Screenshots

### Level 1 — KPI cards and the analytical narrative
![KPI cards and storytelling narrative](images/02_kpi_cards_storytelling.png)

### Level 3 — Pareto 80/20 Lorenz curve
The dashed diagonal is the theoretical line of perfect equality. The gap between
it and the orange curve *is* the concentration.

![Pareto 80/20 Lorenz curve](images/03_pareto_lorenz_curve.png)

### Level 2 — Revenue trajectory with YoY growth
![YoY revenue trend](images/04_yoy_revenue_trend.png)

### Light theme, Spanish locale
Both themes and both languages are switchable at runtime from the top executive control bar (100% full-width layout, no vertical sidebar).

![Light theme, Spanish](images/05_dashboard_light_es.png)

---

## 🚀 Quick start

**The fastest route is the [live dashboard](https://rojasjeandl-bi-dashboard.streamlit.app/)** — it runs in the
browser with nothing to install. Run it locally only if you want to inspect or
modify the code:

```bash
git clone https://github.com/RojasJeanDL/dashboard-data-storytelling.git
cd dashboard-data-storytelling

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

streamlit run app.py
```

The dataset regenerates itself on first run if `data/` is empty, so there is no
separate setup step. One-click launchers are also provided:
[`run_dashboard.sh`](run_dashboard.sh) (Linux/macOS) and
[`run_dashboard_windows.bat`](run_dashboard_windows.bat) (Windows).

### Run the tests and the benchmark

```bash
pip install -r requirements-dev.txt
pytest -q                              # 24 tests
python scripts/benchmark_kpis.py       # reproduces the latency table in the report
```

---

## 📁 Project structure

```
dashboard-data-storytelling/
├── app.py                       # Streamlit dashboard: 3-level hierarchy, EN/ES, dark/light
├── src/
│   ├── data_pipeline.py         # Synthetic generator + Star Schema + integrity validation
│   ├── kpi_metrics.py           # DAX-equivalent KPI engine (YoY, MoM, margin, AOV, Pareto)
│   └── visualization_utils.py   # Corporate Plotly theme and the 4 chart builders
├── tests/
│   └── test_star_schema_kpi.py  # 24 unit/integration/regression tests
├── scripts/
│   └── benchmark_kpis.py        # Reproducible latency benchmark
├── notebooks/
│   └── executive_data_storytelling.ipynb   # Executed, with rendered charts
├── docs/
│   ├── DATA_DICTIONARY.md       # Dimensional model, column semantics, limitations
│   └── TESTING_REPORT.md        # Test matrix and measured latency
├── data/                        # Generated fact table + generation metadata sidecar
├── images/                      # Dashboard screenshots
├── requirements.txt             # Runtime dependencies
└── requirements-dev.txt         # Test + notebook + benchmark dependencies
```

---

## 🧮 Methodology

### Dimensional model
One fact table (`fact_sales`, **45,561 order lines across 25,000 orders**) joined to
four conformed dimensions (`dim_dates`, `dim_customers`, `dim_products`,
`dim_regions`). Full column semantics are in
**[docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md)**.

**Order-line grain and its invariants.** Basket sizes follow a measured
distribution (56% single-line, mean 1.82 lines and 4.94 units per order). Three
invariants are enforced and tested, mirroring what a real OMS guarantees: an order
never carries the same SKU on two lines (duplicates are consolidated by summing
units), every line of an order shares the same header attributes, and line IDs are
unique. The volume discount is earned by the **order** on total basket units, so a
4 + 8 unit basket qualifies even though neither line reaches the threshold alone.

Referential integrity is not assumed — `StarSchema.validate_referential_integrity()`
counts orphan keys per foreign key on every load, and the loader regenerates the
dataset rather than serving a broken model. The generation parameters travel with
the data in a `.meta.json` sidecar so dimensions are always rebuilt with the same
parameters that produced the facts.

### KPI engine
Year and month slicing use integer arithmetic on `date_key` (`YYYYMMDD`) instead
of pandas datetime accessors: `date_key // 10000` for the year, `date_key // 100`
for the year-month.

**Counting orders by dimension is done once, not summed.** The dimension label is
mapped onto the fact table and `order_id` counted distinct per group. Aggregating
per product and then summing would double-count a basket holding two SKUs of the
same category. As a result `orders` means *"distinct orders containing this
group"* and does not sum to the global order count — that is correct, and it is
under test.

**Growth metrics return `None`, never `0.0`, when the baseline is missing.**
Selecting 2024 — which has no 2023 to compare against — shows `Baseline / Año Base`, not "+0.0%
growth". Reporting an unavailable comparison as flat growth fabricates a business
fact, and there is a regression test pinning this behaviour.

### Pareto verification
Customer spend follows a power law (`weight ∝ 1/rank^1.05`). The Lorenz curve
**measures** the resulting concentration rather than asserting it: the top 20% of
accounts generate **80.98%** of 2025 revenue. The curve's monotonicity and
endpoint are both under test.

---

## ⚠️ Known limitations

These are properties of the model, stated up front rather than buried:

| # | Limitation | Why it matters |
| :-- | :--- | :--- |
| **L1** | **`gross_profit` is gross, not net.** It excludes OPEX, customer acquisition cost, shipping, returns and tax. | The blended ~64% margin is a *gross* margin. It is not comparable to a real retailer's net margin, and nothing in this repo labels it "net profit". |
| **L3** | **The catalogue is SaaS-heavy** (~83% gross margin, ~61% of revenue). | This is what pushes the blended margin above physical-retail norms. |
| **L4** | **Only 2024–2025 exist.** | YoY is defined for 2025 only; 2024 correctly reports `Baseline / Año Base`. |
| **L5** | **Sampling weights ≠ realised growth.** The generator up-weights 2025 by 1.185, but weights are normalised across the full calendar. | Realised YoY is **+16.19%**, not +18.5%. The dashboard reports the measured value. |
| **L6** | **All amounts are USD.** `dim_regions.currency` is descriptive only. | No FX translation is modelled. |
| **L7** | **`app.py` has no automated tests.** | The Streamlit layer is verified manually; the KPI engine and chart builders beneath it are covered. |
| **L8** | **Basket size is independent of customer segment.** Line counts come from one global distribution, so a B2B Enterprise account has the same basket profile as a B2C Prosumer. | Segment-level basket analysis would not be meaningful on this data. |
| **L9** | **No returns, cancellations or partial shipments.** Every line is a completed sale. | Net revenue equals gross revenue; there is no returns rate to analyse. |

> **Resolved in schema 3.0 — former L2 (single-line orders).** The fact table moved
> to order-line grain with a realistic basket distribution. The previous model
> understated AOV by **45.1%**: $2,913.70 average line value vs **$5,310.42** true
> basket AOV for 2025. The notebook quantifies this directly.

---

## 🛠️ Stack

`Python 3.10+` · `pandas` · `numpy` · `Streamlit` · `Plotly` · `pytest`

Tested on Python 3.12.3 with pandas 3.0.5, numpy 2.5.1, Streamlit 1.60.0,
Plotly 6.9.0. No external CDN is contacted at runtime — fonts use a system stack,
so the dashboard renders correctly offline.

---

## 📄 License

Code released under the [MIT License](LICENSE). The dataset is synthetic and
generated by this repository; no third-party data is redistributed.

---

*Built by Jean Carlos Rojas Herrera (`RojasJeanDL`) as part of a Data Analytics &
BI portfolio.*
