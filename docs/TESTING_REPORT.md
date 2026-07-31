# 🧪 Testing & Verification Report

**Project:** `dashboard-data-storytelling` — Executive BI & Data Storytelling Dashboard
**Author:** Jean Carlos Rojas Herrera (`RojasJeanDL`)
**Suite:** `tests/test_star_schema_kpi.py` — **24 tests, all passing**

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
........................                                                 [100%]
24 passed in 7.56s
```

### Data pipeline

| Test | Verifies |
| :--- | :--- |
| `test_star_schema_generation_and_integrity` | 25,000 distinct orders expanding to >25,000 order lines, dimension cardinalities (731 / 500 / 20 / 4) and **zero orphan foreign keys** across all four FKs. |
| `test_order_grain_invariants` | The three invariants a real order management system guarantees: no duplicate SKU within an order, consistent order headers across lines, unique line IDs. Also checks dense 1-based line numbering and that `order_units` equals the basket total on every line. |
| `test_basket_composition_is_multi_line` | **Regression (L2).** Orders must genuinely carry multiple lines: max > 1, at least 30% multi-line, mean between 1.5 and 2.5 lines. |
| `test_aov_is_basket_level_not_line_level` | **Regression (L2).** AOV divides by DISTINCT orders, and the resulting basket AOV is materially above the average line value. |
| `test_volume_discount_is_earned_at_order_level` | The trade discount keys off `order_units`, not per-line quantity: undiscounted lines sit at list price, discounted lines ~5% below, and at least one basket qualifies through the sum of lines each below the threshold. |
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
| `test_dimension_orders_are_not_double_counted` | **Regression.** Distinct orders per category are counted once, matched against an independent recomputation. Also asserts revenue and order-line reconciliation against the fact table. |
| `test_unsupported_dimension_raises` | An unknown grouping dimension raises `ValueError` instead of returning a bogus single-row frame. |

### Chart layer

| Test | Verifies |
| :--- | :--- |
| `test_chart_builders_render_in_both_locales_and_themes` (×4 params) | All 4 Plotly builders construct, carry a title, and serialize cleanly across `{es, en} × {dark, light}`. |
| `test_yoy_chart_labels_follow_selected_year` | **Regression.** Series names and chart title derive from the selected year — selecting 2024 never renders a "2025" label. |

---

## 3. Measured latency / Latencia medida

Produced by `python scripts/benchmark_kpis.py --repeats 30`, **45,561 order lines**,
one warm-up iteration discarded per benchmark.

**Environment:** Python 3.12.3, pandas 3.0.5, Linux x86-64, 32 CPUs.

> **Measurement caveat — read `min`, not `median`.** These runs were taken on a
> machine with a **load average of ~22.8 on 32 cores (~71% contended)** by
> unrelated workloads. Under contention the median and p95 inflate while the
> minimum stays closest to uncontended execution. The benchmark script prints the
> load average and emits this warning automatically. Reproduce on an idle machine
> for cleaner medians.

| Operation | Min | Median | p95 |
| :--- | ---: | ---: | ---: |
| Dataset generation (25k orders → 45.5k lines, in-memory) | 231.05 ms | 287.09 ms | 571.94 ms |
| Star schema load from CSV (cold, no cache) | 294.14 ms | 375.82 ms | 601.09 ms |
| KPI summary (YoY, MoM, gross margin, AOV, Pareto) | 35.06 ms | 44.43 ms | 52.41 ms |
| Monthly YoY growth series | 15.78 ms | 18.06 ms | 44.75 ms |
| Gross margin by category | 34.30 ms | 38.45 ms | 67.89 ms |
| Pareto 80/20 Lorenz curve | 17.23 ms | 21.69 ms | 23.20 ms |
| Plotly figure build + serialize (4 charts) | 98.05 ms | 110.68 ms | 320.17 ms |
| **TOTAL interactive refresh** (all KPIs + all charts) | **237.75 ms** | **258.37 ms** | **300.48 ms** |

**Reading this honestly:** moving to order-line grain grew the fact table 1.82×
(25,000 → 45,561 rows) and the interactive refresh grew roughly in proportion
(~146 ms → ~238 ms at minimum). That is the price of a correct basket model, and
it is still comfortably inside an interactive budget.

The chart layer remains the single largest component (~98 ms of the ~238 ms
refresh), not the pandas work. One optimisation was applied while measuring:
`calculate_profit_margin_by_dimension` originally used a full `merge` to attach the
dimension label to 45k rows; replacing it with a `Series.map` against the indexed
dimension removed the merge machinery for what is a 4-to-500-row lookup.

In production the CSV load is paid once and cached by `@st.cache_data`, so it does
not appear in the per-interaction path.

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
| `DIVIDE([Rev] − [Rev LY], [Rev LY])` | Boolean slice on `date_key // 10000`, guarded by `_safe_growth_pct` | `DIVIDE` returns blank on a zero denominator; the Python side returns `None`, rendered as `Año Base / Baseline`. |
| `DIVIDE([Gross Profit], [Revenue])` | `gross_profit.sum() / revenue.sum()` per slice | Gross margin only — see `docs/DATA_DICTIONARY.md` §5. |
| `DIVIDE([Revenue], DISTINCTCOUNT(Order))` | `revenue.sum() / order_id.nunique()` | The fact table is at order-line grain, so dividing by `len(df)` would yield an average line value, not AOV. |
| `CALCULATE(DISTINCTCOUNT(Order), FILTER(dim_products, ...))` | dimension mapped onto the fact table, then one `nunique()` per group | Summing per-product counts would double-count a basket holding two SKUs of the same category. |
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
