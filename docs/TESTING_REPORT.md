# 🧪 Testing & Verification Report

**Project:** `dashboard-data-storytelling` — Executive BI & Data Storytelling Dashboard
**Author:** Jean Carlos Rojas Herrera (`RojasJeanDL`)
**Suite:** `tests/test_star_schema_kpi.py` — **19 tests, all passing**

> Every number in this report is reproducible from this repository.
> Test results: `pytest -q`. Latency figures: `python scripts/benchmark_kpis.py`.
> Nothing here is estimated or carried over from a previous run.

---

## 1. Scope / Alcance

**EN —** This report documents the automated verification of the Star Schema data
model, the DAX-equivalent KPI engine, and the Plotly chart layer. It covers
correctness (accounting identities, referential integrity, Lorenz monotonicity),
null semantics for unavailable comparisons, graceful degradation on empty
selections, and measured latency.

**ES —** Este informe documenta la verificación automatizada del modelo Esquema
Estrella, el motor de KPIs equivalente a DAX y la capa de gráficos Plotly. Cubre
corrección (identidades contables, integridad referencial, monotonía de Lorenz),
semántica de nulos para comparaciones no disponibles, degradación controlada ante
selecciones vacías, y latencia medida.

---

## 2. Test matrix / Matriz de pruebas

```
$ pytest -q
...................                                                      [100%]
19 passed in 2.57s
```

### Data pipeline

| Test | Verifies |
| :--- | :--- |
| `test_star_schema_generation_and_integrity` | Fact/dimension cardinalities (25,000 / 731 / 500 / 20 / 4) and **zero orphan foreign keys** across all four FKs. |
| `test_gross_profit_accounting_identity` | `gross_profit == revenue − cost` and `cost == unit_cost × quantity` on **every row** (max residual < $0.01). |
| `test_generation_is_deterministic` | The same seed reproduces a byte-identical fact table (`assert_frame_equal`). |
| `test_load_star_schema_roundtrip_and_metadata` | Persist → reload preserves integrity; the sidecar `.meta.json` carries the real generation parameters, so dimensions are rebuilt with `n_customers=120`, not hardcoded defaults. |
| `test_load_star_schema_recovers_from_stale_metadata` | A stale `schema_version` triggers full regeneration rather than silently serving a model with orphan keys. |

### KPI engine

| Test | Verifies |
| :--- | :--- |
| `test_pareto_80_20_distribution` | Top 20% of accounts concentrate 75–85% of revenue. |
| `test_pareto_lorenz_curve_properties` | Cumulative share is monotonic non-decreasing and terminates in [99%, 100%]. |
| `test_dax_kpi_calculations_and_latency` | All four KPI families execute correctly and within the 500 ms budget. |
| `test_gross_margin_matches_manual_aggregation` | The engine's gross margin equals an independent naive recomputation (±0.01). |
| `test_missing_baseline_year_returns_none_not_zero` | **Regression.** 2024 has no 2023 baseline → every growth metric is `None`, never `0.0`, while absolute 2024 figures stay valid. |
| `test_empty_fact_table_does_not_crash` | **Regression.** An empty selection returns zeros/`None` instead of raising `ValueError: cannot convert float NaN to integer`. |
| `test_yoy_series_always_spans_twelve_months` | A sparse filter still yields 12 rows, so the trend chart keeps a stable x-axis. |
| `test_star_schema_filtering_and_immutability` | Dimension filtering never mutates the parent fact table. |
| `test_unsupported_dimension_raises` | An unknown grouping dimension raises `ValueError` instead of returning a bogus single-row frame. |

### Chart layer

| Test | Verifies |
| :--- | :--- |
| `test_chart_builders_render_in_both_locales_and_themes` (×4 params) | All 4 Plotly builders construct, carry a title, and serialize cleanly across `{es, en} × {dark, light}`. |
| `test_yoy_chart_labels_follow_selected_year` | **Regression.** Series names and chart title derive from the selected year — selecting 2024 never renders a "2025" label. |

---

## 3. Measured latency / Latencia medida

Produced by `python scripts/benchmark_kpis.py --repeats 30`, 25,000 fact rows,
one warm-up iteration discarded per benchmark.

**Environment:** Python 3.12.3, pandas 3.0.5, Linux x86-64.
These figures are hardware-dependent — reproduce them on your own machine rather
than treating them as a guarantee.

| Operation | Median | p95 |
| :--- | ---: | ---: |
| Dataset generation (25k orders, in-memory) | 52.04 ms | 83.52 ms |
| Star schema load from CSV (cold, no cache) | 73.02 ms | 104.88 ms |
| KPI summary (YoY, MoM, gross margin, AOV, Pareto) | 13.90 ms | 16.72 ms |
| Monthly YoY growth series | 9.88 ms | 12.74 ms |
| Gross margin by category | 22.37 ms | 24.06 ms |
| Pareto 80/20 Lorenz curve | 7.57 ms | 8.02 ms |
| Plotly figure build + serialize (4 charts) | 83.34 ms | 117.62 ms |
| **TOTAL interactive refresh** (all KPIs + all charts) | **145.84 ms** | **179.35 ms** |

**Reading this honestly:** the KPI engine itself is not the cost centre — the four
KPI families together account for ~54 ms of the refresh, while building and
serialising the Plotly payloads costs ~83 ms. Optimising pandas further would
yield little; the chart layer is where the remaining headroom is. In production
the CSV load is paid once and cached by `@st.cache_data`, so it does not appear
in the per-interaction path.

### Design note: integer date arithmetic

Year and month slicing use integer division on `date_key` (`YYYYMMDD`) —
`date_key // 10000` for the year, `date_key // 100` for the year-month — rather
than `.dt.year` / `.dt.to_period("M")`. This avoids materialising intermediate
datetime accessors on every filter change. The benchmark above measures the
current implementation; no baseline comparison against the datetime-accessor
version is published here because none is retained in the codebase.

---

## 4. DAX ↔ Python equivalence

| Power BI / DAX | Python (`src/kpi_metrics.py`) | Note |
| :--- | :--- | :--- |
| `DIVIDE([Rev] − [Rev LY], [Rev LY])` | Boolean slice on `date_key // 10000`, guarded by `_safe_growth_pct` | `DIVIDE` returns blank on a zero denominator; the Python side returns `None`, rendered as `N/A`. |
| `DIVIDE([Gross Profit], [Revenue])` | `gross_profit.sum() / revenue.sum()` per slice | Gross margin only — see `docs/DATA_DICTIONARY.md` §5. |
| `DIVIDE([Revenue], DISTINCTCOUNT(Order))` | `revenue.sum() / order_id.nunique()` | Orders are single-line in this dataset (limitation L2). |
| `RANKX` + cumulative `CALCULATE` | `groupby` → `sort_values` → `cumsum` | O(N log N) over 500 accounts. |
| `CALCULATE(..., FILTER(dim, ...))` | Boolean mask over FK columns, then `StarSchema` rebuild | Produces a filtered **copy**; the parent fact table is never mutated (`test_star_schema_filtering_and_immutability`). |

---

## 5. Known gaps in coverage

Stated explicitly rather than implied by a green badge:

- **`app.py` has no automated tests.** The Streamlit layer is verified manually
  and by the screenshots in `images/`. The chart builders it calls are covered.
- **No visual regression testing.** Theme and layout changes are reviewed by eye.
- **No property-based testing.** Distributional assertions use fixed ranges
  (e.g. Pareto 75–85%) rather than generated inputs.
- **Latency is measured on one machine.** No cross-platform or CI-runner
  benchmark baseline is published.
