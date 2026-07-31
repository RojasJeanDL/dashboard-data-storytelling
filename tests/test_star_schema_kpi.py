"""
tests/test_star_schema_kpi.py — Unit & integration tests for the Star Schema,
the DAX-equivalent KPI engine and the Plotly chart layer.

No test writes to `data/`: every test that needs persistence uses pytest's
`tmp_path` fixture so the versioned dataset is never mutated by a test run.
"""

import json
import time

import pandas as pd
import pytest

from src.data_pipeline import (
    SCHEMA_VERSION,
    StarSchema,
    generate_enterprise_retail_data,
    load_star_schema,
)
from src.kpi_metrics import (
    calculate_kpi_summary,
    calculate_pareto_80_20,
    calculate_profit_margin_by_dimension,
    calculate_yoy_growth_series,
)
from src.visualization_utils import (
    create_pareto_lorenz_chart,
    create_profit_margin_chart,
    create_regional_performance_chart,
    create_revenue_yoy_chart,
)


@pytest.fixture(scope="module")
def schema() -> StarSchema:
    """A 25k-ORDER in-memory schema shared across tests (never touches disk).

    Note the grain: 25,000 orders expand to ~45,000 order lines.
    """
    return generate_enterprise_retail_data(n_orders=25000, seed=42, output_path=None)


# --------------------------------------------------------------- Data pipeline

def test_star_schema_generation_and_integrity(schema):
    """Star Schema cardinalities and 100% foreign-key referential integrity."""
    # Fact grain is the order LINE: 25,000 orders expand to more rows.
    assert schema.fact_sales["order_id"].nunique() == 25000
    assert len(schema.fact_sales) > 25000
    assert len(schema.dim_regions) == 4
    assert len(schema.dim_products) == 20
    assert len(schema.dim_customers) == 500
    assert len(schema.dim_dates) == 731  # 2024 is a leap year: 366 + 365

    assert schema.validate_referential_integrity() == {
        "region_id": 0,
        "product_id": 0,
        "customer_id": 0,
        "date_key": 0,
    }


def test_order_grain_invariants(schema):
    """The order/line model must hold the invariants a real OMS guarantees.

    An order never carries the same SKU on two lines (it consolidates them), and
    every line of an order shares the same header attributes.
    """
    assert schema.validate_order_grain() == {
        "duplicate_sku_in_order": 0,
        "inconsistent_order_header": 0,
        "duplicate_line_id": 0,
    }

    fact = schema.fact_sales
    # Line numbering is dense and 1-based within each order.
    per_order = fact.groupby("order_id")["order_line"]
    assert (per_order.min() == 1).all()
    assert (per_order.max() == per_order.count()).all()

    # order_units is the basket total, identical on every line of the order.
    recomputed = fact.groupby("order_id")["quantity"].transform("sum")
    assert (recomputed == fact["order_units"]).all()


def test_basket_composition_is_multi_line(schema):
    """REGRESSION (limitation L2): orders must genuinely carry multiple lines.

    Before this model, every order held exactly one product line, which made
    "Average Order Value" an average LINE value in disguise.
    """
    lines_per_order = schema.fact_sales.groupby("order_id").size()

    assert lines_per_order.max() > 1, "orders are still single-line"
    assert (lines_per_order > 1).mean() > 0.30, "multi-line orders are too rare to be realistic"
    assert 1.5 <= lines_per_order.mean() <= 2.5


def test_aov_is_basket_level_not_line_level(schema):
    """AOV must divide by DISTINCT orders, not by fact rows."""
    fact = schema.fact_sales
    curr = fact[fact["date_key"] // 10000 == 2025]

    kpi = calculate_kpi_summary(schema, current_year=2025)
    expected_aov = curr["revenue"].sum() / curr["order_id"].nunique()
    avg_line_value = curr["revenue"].sum() / len(curr)

    assert kpi["aov_curr"] == pytest.approx(expected_aov, abs=0.01)
    # The whole point of the fix: basket AOV is strictly above line value.
    assert kpi["aov_curr"] > avg_line_value * 1.2


def test_volume_discount_is_earned_at_order_level(schema):
    """The trade discount applies to the basket total, not to a single line."""
    fact = schema.fact_sales
    products = schema.dim_products.set_index("product_id")["base_price"]
    list_price = fact["product_id"].map(products)

    discounted = fact["order_units"] >= 10
    # Discounted lines sit ~5% below list; undiscounted lines sit at list.
    assert (fact.loc[~discounted, "unit_price"] == list_price[~discounted].round(2)).all()
    ratio = (fact.loc[discounted, "unit_price"] / list_price[discounted]).mean()
    assert 0.94 <= ratio <= 0.96

    # A single 12-unit line and a basket of 4+8 units must both qualify: the
    # threshold is evaluated on order_units, so per-line quantity alone cannot
    # explain every discounted row.
    multi_line_discounted = discounted & (fact["quantity"] < 10)
    assert multi_line_discounted.any(), "no basket earned the discount across lines"


def test_gross_profit_accounting_identity(schema):
    """gross_profit must equal revenue - COGS on every single row."""
    fact = schema.fact_sales
    residual = (fact["revenue"] - fact["cost"] - fact["gross_profit"]).abs().max()
    assert residual < 0.01, f"Accounting identity violated by {residual}"
    assert (fact["cost"] - (fact["unit_cost"] * fact["quantity"])).abs().max() < 0.01


def test_generation_is_deterministic():
    """The same seed must reproduce a byte-identical fact table."""
    a = generate_enterprise_retail_data(n_orders=2000, seed=7, output_path=None)
    b = generate_enterprise_retail_data(n_orders=2000, seed=7, output_path=None)
    pd.testing.assert_frame_equal(a.fact_sales, b.fact_sales)


def test_load_star_schema_roundtrip_and_metadata(tmp_path):
    """Persisting then loading must preserve integrity and write a valid sidecar."""
    csv_path = tmp_path / "sales.csv"
    generate_enterprise_retail_data(n_orders=3000, seed=11, n_customers=120, output_path=str(csv_path))

    meta = json.loads((tmp_path / "sales.meta.json").read_text(encoding="utf-8"))
    assert meta["schema_version"] == SCHEMA_VERSION
    assert meta["n_customers"] == 120 and meta["seed"] == 11

    reloaded = load_star_schema(data_path=str(csv_path))
    # Dimensions must be rebuilt from the sidecar, not from hardcoded defaults.
    assert len(reloaded.dim_customers) == 120
    assert reloaded.validate_referential_integrity() == {
        "region_id": 0, "product_id": 0, "customer_id": 0, "date_key": 0,
    }


def test_load_star_schema_recovers_from_stale_metadata(tmp_path):
    """A stale schema_version must trigger regeneration, never a broken model."""
    csv_path = tmp_path / "sales.csv"
    generate_enterprise_retail_data(n_orders=1500, seed=3, n_customers=90, output_path=str(csv_path))

    meta_path = tmp_path / "sales.meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["schema_version"] = "0.0-stale"
    meta_path.write_text(json.dumps(meta), encoding="utf-8")

    reloaded = load_star_schema(data_path=str(csv_path))
    assert not any(reloaded.validate_referential_integrity().values())
    # Regenerated with defaults: 25,000 orders, expanded to order-line grain.
    assert reloaded.fact_sales["order_id"].nunique() == 25000
    assert len(reloaded.dim_customers) == 500


# ------------------------------------------------------------------ KPI engine

def test_pareto_80_20_distribution(schema):
    """Top 20% of accounts must concentrate 75%-85% of revenue (power law)."""
    pareto_df, top_20_share = calculate_pareto_80_20(schema)
    assert len(pareto_df) == 500
    assert 75.0 <= top_20_share <= 85.0, f"Expected ~80% concentration, got {top_20_share}%"


def test_pareto_lorenz_curve_properties(schema):
    """Lorenz cumulative share must be monotonic and terminate at 100%."""
    pareto_df, _ = calculate_pareto_80_20(schema)
    cum = pareto_df["cum_revenue_share_pct"].tolist()
    assert cum == sorted(cum)
    assert cum[0] >= 0.0
    assert 99.0 <= cum[-1] <= 100.0001


def test_dax_kpi_calculations_and_latency(schema):
    """Full KPI engine executes correctly and within the interactive latency budget."""
    start = time.perf_counter()
    kpi = calculate_kpi_summary(schema, current_year=2025)
    yoy_series = calculate_yoy_growth_series(schema, current_year=2025)
    margin_cat = calculate_profit_margin_by_dimension(schema, dimension="category")
    _, top_20_share = calculate_pareto_80_20(schema, year_filter=2025)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    assert kpi["revenue_curr"] > 0
    assert kpi["gross_profit_curr"] > 0
    assert 10.0 <= kpi["gross_margin_pct"] <= 75.0
    assert kpi["order_lines_curr"] > kpi["orders_curr"]
    assert 1.5 <= kpi["lines_per_order_curr"] <= 2.5
    assert len(yoy_series) == 12
    assert len(margin_cat) == 4
    assert 75.0 <= top_20_share <= 85.0
    assert elapsed_ms < 500.0, f"KPI latency exceeded budget: {elapsed_ms:.2f} ms"


def test_gross_margin_matches_manual_aggregation(schema):
    """The engine's gross margin must equal a naive independent recomputation."""
    fact = schema.fact_sales
    curr = fact[fact["date_key"] // 10000 == 2025]
    expected = curr["gross_profit"].sum() / curr["revenue"].sum() * 100.0

    kpi = calculate_kpi_summary(schema, current_year=2025)
    assert kpi["gross_margin_pct"] == pytest.approx(expected, abs=0.01)


def test_missing_baseline_year_returns_none_not_zero(schema):
    """REGRESSION: 2024 has no 2023 baseline -> growth must be None, never 0.0.

    Reporting an unavailable comparison as 0% growth silently fabricates a
    business fact, which is worse than showing nothing.
    """
    kpi = calculate_kpi_summary(schema, current_year=2024)

    assert kpi["has_prior_year"] is False
    assert kpi["yoy_revenue_pct"] is None
    assert kpi["yoy_gross_profit_pct"] is None
    assert kpi["yoy_aov_pct"] is None
    assert kpi["gross_margin_delta_pp"] is None
    # ...while the absolute figures for 2024 remain fully valid.
    assert kpi["revenue_curr"] > 0
    assert kpi["gross_margin_pct"] > 0

    kpi_2025 = calculate_kpi_summary(schema, current_year=2025)
    assert kpi_2025["has_prior_year"] is True
    assert isinstance(kpi_2025["yoy_revenue_pct"], float)


def test_empty_fact_table_does_not_crash(schema):
    """REGRESSION: an empty selection must degrade gracefully, not raise."""
    empty = StarSchema(
        fact_sales=schema.fact_sales.iloc[0:0],
        dim_dates=schema.dim_dates,
        dim_customers=schema.dim_customers,
        dim_products=schema.dim_products,
        dim_regions=schema.dim_regions,
    )

    kpi = calculate_kpi_summary(empty, current_year=2025)
    assert kpi["revenue_curr"] == 0
    assert kpi["yoy_revenue_pct"] is None
    assert kpi["mom_revenue_pct"] is None
    assert kpi["pareto_top_20_share_pct"] == 0.0

    yoy = calculate_yoy_growth_series(empty, current_year=2025)
    assert len(yoy) == 12 and yoy["revenue_curr"].sum() == 0

    pareto_df, share = calculate_pareto_80_20(empty, year_filter=2025)
    assert share == 0.0 and len(pareto_df) == 500


def test_yoy_series_always_spans_twelve_months(schema):
    """A sparse filter must not shrink the x-axis of the trend chart."""
    sparse = schema.fact_sales[schema.fact_sales["date_key"] // 100 == 202503]
    sparse_schema = StarSchema(
        fact_sales=sparse,
        dim_dates=schema.dim_dates,
        dim_customers=schema.dim_customers,
        dim_products=schema.dim_products,
        dim_regions=schema.dim_regions,
    )
    yoy = calculate_yoy_growth_series(sparse_schema, current_year=2025)
    assert list(yoy["month"]) == list(range(1, 13))
    assert yoy.loc[yoy["month"] == 3, "revenue_curr"].iloc[0] > 0


def test_star_schema_filtering_and_immutability(schema):
    """UI dimension filtering must never mutate the parent fact table."""
    orig_rev = float(schema.fact_sales["revenue"].sum())
    region_id = schema.dim_regions["region_id"].iloc[0]

    filtered = StarSchema(
        fact_sales=schema.fact_sales[schema.fact_sales["region_id"] == region_id].reset_index(drop=True),
        dim_dates=schema.dim_dates,
        dim_customers=schema.dim_customers,
        dim_products=schema.dim_products,
        dim_regions=schema.dim_regions,
    )
    kpi_filtered = calculate_kpi_summary(filtered, current_year=2025)

    assert float(schema.fact_sales["revenue"].sum()) == orig_rev
    assert 0 < kpi_filtered["revenue_curr"] < orig_rev


def test_dimension_orders_are_not_double_counted(schema):
    """REGRESSION: distinct orders per group must be counted once, not summed.

    At order-line grain, pre-aggregating orders per product and then summing per
    category inflates any order carrying two products of the same category.
    """
    fact = schema.fact_sales
    by_cat = calculate_profit_margin_by_dimension(schema, dimension="category")

    enriched = fact.merge(schema.dim_products[["product_id", "category"]], on="product_id", how="left")
    for _, row in by_cat.iterrows():
        expected = enriched.loc[enriched["category"] == row["category"], "order_id"].nunique()
        assert row["orders"] == expected, f"{row['category']}: {row['orders']} != {expected}"
        # A category is reached by fewer orders than it has lines whenever any
        # basket carries two SKUs of that category.
        assert row["orders"] <= row["order_lines"]

    # Revenue still reconciles exactly against the fact table.
    assert by_cat["revenue"].sum() == pytest.approx(fact["revenue"].sum(), abs=0.01)
    assert by_cat["order_lines"].sum() == len(fact)


def test_unsupported_dimension_raises(schema):
    """An unknown grouping dimension must fail loudly, not return a bogus frame."""
    with pytest.raises(ValueError, match="Unsupported dimension"):
        calculate_profit_margin_by_dimension(schema, dimension="not_a_column")


# ----------------------------------------------------------------- Chart layer

@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("dark_mode", [True, False])
def test_chart_builders_render_in_both_locales_and_themes(schema, lang, dark_mode):
    """Smoke-test every Plotly builder across both locales and both themes."""
    yoy = calculate_yoy_growth_series(schema, current_year=2025)
    margins = calculate_profit_margin_by_dimension(schema, dimension="category")
    regions = calculate_profit_margin_by_dimension(schema, dimension="region_name")
    pareto_df, share = calculate_pareto_80_20(schema, year_filter=2025)

    figures = [
        create_revenue_yoy_chart(yoy, lang=lang, dark_mode=dark_mode, current_year=2025),
        create_profit_margin_chart(margins, lang=lang, dark_mode=dark_mode),
        create_pareto_lorenz_chart(pareto_df, top_20_share=share, lang=lang, dark_mode=dark_mode),
        create_regional_performance_chart(regions, lang=lang, dark_mode=dark_mode),
    ]
    for fig in figures:
        assert len(fig.data) >= 1
        assert fig.layout.title.text
        fig.to_dict()  # must serialize cleanly for the Streamlit transport


def test_yoy_chart_labels_follow_selected_year(schema):
    """REGRESSION: chart series labels must never hardcode a year."""
    yoy = calculate_yoy_growth_series(schema, current_year=2024)
    fig = create_revenue_yoy_chart(yoy, lang="en", dark_mode=True, current_year=2024)

    names = [trace.name for trace in fig.data]
    assert any("2024" in n for n in names) and any("2023" in n for n in names)
    assert not any("2025" in n for n in names)
    assert "2024" in fig.layout.title.text and "2025" not in fig.layout.title.text
