"""
src/kpi_metrics.py — DAX-Equivalent Business Intelligence KPI Engine.

Implements vectorized KPI calculations mirroring Power BI DAX measures:
1. YoY & MoM Revenue Growth (%)
2. Gross Profit Margin (%) & Category / Regional Unit Economics
3. Average Order Value (AOV)
4. Pareto 80/20 Customer Concentration Analysis (Lorenz Curve)

Accounting note:
    `gross_profit = revenue - COGS`. Operating expenses, CAC, shipping, returns
    and taxes are out of scope, so every margin exposed here is a GROSS margin.
    Do not read these numbers as net profitability.

Comparison note:
    Growth measures return `None` — not `0.0` — when the comparison baseline is
    absent (e.g. asking for 2024 YoY when 2023 is outside the dataset). The UI
    renders `None` as "Año Base" / "Baseline" so an unavailable comparison is
    never displayed as flat growth.
"""

from typing import Dict, Optional, Tuple, Union
import numpy as np
import pandas as pd
from src.data_pipeline import StarSchema

KpiValue = Union[float, int, None]


def _safe_growth_pct(current: float, previous: float) -> Optional[float]:
    """Percentage change, or None when there is no usable baseline."""
    if previous <= 0:
        return None
    return round((current - previous) / previous * 100.0, 2)


def _previous_year_month(year_month: int) -> int:
    """Returns the YYYYMM key immediately preceding `year_month`."""
    year, month = divmod(year_month, 100)
    return (year - 1) * 100 + 12 if month == 1 else year_month - 1


def calculate_kpi_summary(schema: StarSchema, current_year: int = 2025) -> Dict[str, KpiValue]:
    """Computes the Level 1 Executive Summary KPIs (DAX equivalent).

    Args:
        schema: StarSchema dataclass
        current_year: Target analysis year for YoY comparison

    Returns:
        Dictionary of executive KPI metrics. Growth keys are `None` when the
        prior-year (or prior-month) baseline is unavailable. `has_prior_year`
        reports whether a YoY comparison was possible at all.
    """
    df = schema.fact_sales
    df_years = df["date_key"] // 10000

    df_curr = df[df_years == current_year]
    df_prev = df[df_years == (current_year - 1)]

    rev_curr = float(df_curr["revenue"].sum())
    rev_prev = float(df_prev["revenue"].sum())

    gp_curr = float(df_curr["gross_profit"].sum())
    gp_prev = float(df_prev["gross_profit"].sum())

    margin_curr = (gp_curr / rev_curr * 100.0) if rev_curr > 0 else 0.0
    margin_prev = (gp_prev / rev_prev * 100.0) if rev_prev > 0 else None

    # Orders are counted DISTINCT: the fact table is at order-line grain, so
    # len(df) counts lines, not orders. AOV must divide by orders to be a true
    # basket-level ticket rather than an average line value.
    orders_curr = int(df_curr["order_id"].nunique())
    orders_prev = int(df_prev["order_id"].nunique())

    aov_curr = (rev_curr / orders_curr) if orders_curr > 0 else 0.0
    aov_prev = (rev_prev / orders_prev) if orders_prev > 0 else 0.0

    # Basket composition — only meaningful once orders carry multiple lines.
    lines_curr = int(len(df_curr))
    units_curr = int(df_curr["quantity"].sum())
    lines_per_order_curr = (lines_curr / orders_curr) if orders_curr > 0 else 0.0
    lines_per_order_prev = (len(df_prev) / orders_prev) if orders_prev > 0 else 0.0
    units_per_order_curr = (units_curr / orders_curr) if orders_curr > 0 else 0.0

    # MoM: last populated month of the selected year vs the calendar month before
    # it (which may fall in the previous year). Undefined when the year is empty.
    mom_rev: Optional[float] = None
    if not df_curr.empty:
        last_month = int((df_curr["date_key"] // 100).max())
        rev_last_month = float(df_curr.loc[(df_curr["date_key"] // 100) == last_month, "revenue"].sum())
        prev_month = _previous_year_month(last_month)
        rev_prev_month = float(df.loc[(df["date_key"] // 100) == prev_month, "revenue"].sum())
        mom_rev = _safe_growth_pct(rev_last_month, rev_prev_month)

    _, pareto_top_20_share = calculate_pareto_80_20(schema, year_filter=current_year)

    return {
        "year": current_year,
        "has_prior_year": rev_prev > 0,
        "revenue_curr": round(rev_curr, 2),
        "revenue_prev": round(rev_prev, 2),
        "yoy_revenue_pct": _safe_growth_pct(rev_curr, rev_prev),
        "mom_revenue_pct": mom_rev,
        "gross_profit_curr": round(gp_curr, 2),
        "gross_profit_prev": round(gp_prev, 2),
        "gross_margin_pct": round(margin_curr, 2),
        "yoy_gross_profit_pct": _safe_growth_pct(gp_curr, gp_prev),
        "gross_margin_delta_pp": round(margin_curr - margin_prev, 2) if margin_prev is not None else None,
        "orders_curr": orders_curr,
        "order_lines_curr": lines_curr,
        "aov_curr": round(aov_curr, 2),
        "yoy_aov_pct": _safe_growth_pct(aov_curr, aov_prev),
        "lines_per_order_curr": round(lines_per_order_curr, 2),
        "yoy_lines_per_order_pct": _safe_growth_pct(lines_per_order_curr, lines_per_order_prev),
        "units_per_order_curr": round(units_per_order_curr, 2),
        "pareto_top_20_share_pct": pareto_top_20_share,
    }


def calculate_yoy_growth_series(schema: StarSchema, current_year: int = 2025) -> pd.DataFrame:
    """Computes the monthly YoY comparison table for Level 2 trend analysis.

    Always returns 12 rows (Jan–Dec) so the chart keeps a stable x-axis even when
    a filter empties some months.

    Returns:
        DataFrame with columns: month, month_name, revenue_prev, revenue_curr,
        yoy_growth_pct (NaN where the prior-year baseline is zero).
    """
    df = schema.fact_sales

    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    calendar = pd.DataFrame({"month": range(1, 13)})

    if df.empty:
        calendar["revenue_curr"] = 0.0
        calendar["revenue_prev"] = 0.0
    else:
        # Group by real columns, not by external Series. Passing Series keys with
        # as_index=False drops the grouping keys entirely on pandas 2.x (KeyError
        # on "year") and raises a FutureWarning on 3.x.
        work = pd.DataFrame(
            {
                "year": df["date_key"] // 10000,
                "month": (df["date_key"] // 100) % 100,
                "revenue": df["revenue"],
            }
        )
        monthly = work.groupby(["year", "month"], as_index=False)["revenue"].sum()
        curr = monthly[monthly["year"] == current_year].rename(columns={"revenue": "revenue_curr"})
        prev = monthly[monthly["year"] == (current_year - 1)].rename(columns={"revenue": "revenue_prev"})
        calendar = calendar.merge(curr[["month", "revenue_curr"]], on="month", how="left")
        calendar = calendar.merge(prev[["month", "revenue_prev"]], on="month", how="left")
        calendar[["revenue_curr", "revenue_prev"]] = calendar[["revenue_curr", "revenue_prev"]].fillna(0.0)

    calendar["month_name"] = [month_names[m - 1] for m in calendar["month"]]
    calendar["yoy_growth_pct"] = np.where(
        calendar["revenue_prev"] > 0,
        ((calendar["revenue_curr"] - calendar["revenue_prev"]) / calendar["revenue_prev"] * 100.0).round(2),
        np.nan,
    )
    return calendar


def calculate_profit_margin_by_dimension(schema: StarSchema, dimension: str = "category") -> pd.DataFrame:
    """Computes revenue, gross profit and gross margin (%) grouped by a dimension.

    Args:
        schema: StarSchema dataclass
        dimension: One of 'category', 'sub_category', 'product_name',
            'region_name', 'market_zone', 'segment', 'country', 'tier'

    Returns:
        DataFrame sorted by revenue descending, with columns: <dimension>,
        revenue, cost, gross_profit, order_lines, orders, gross_margin_pct, aov.

    Note on `orders` at order-line grain:
        The dimension is joined onto the fact table and `order_id` is counted
        DISTINCT once per group. Pre-aggregating per product and then summing the
        counts would double-count an order that carries two products of the same
        category. `orders` therefore means "distinct orders containing this
        group", and consequently the column does not sum to the global order
        count — a multi-category basket legitimately belongs to several groups.
    """
    fact = schema.fact_sales

    if dimension in ("category", "sub_category", "product_name"):
        dim, key = schema.dim_products, "product_id"
    elif dimension in ("region_name", "market_zone"):
        dim, key = schema.dim_regions, "region_id"
    elif dimension in ("segment", "country", "tier"):
        dim, key = schema.dim_customers, "customer_id"
    else:
        raise ValueError(
            f"Unsupported dimension {dimension!r}. Expected one of: category, sub_category, "
            "product_name, region_name, market_zone, segment, country, tier."
        )

    # `map` against an indexed Series beats a full merge here: the dimension is a
    # small lookup (4-500 rows) and we only need one extra column, so there is no
    # reason to rebuild the whole 45k-row frame with merge machinery.
    lookup = dim.set_index(key)[dimension]
    enriched = fact[["order_line_id", "order_id", "revenue", "cost", "gross_profit"]].assign(
        **{dimension: fact[key].map(lookup)}
    )

    grouped = enriched.groupby(dimension, as_index=False).agg(
        revenue=("revenue", "sum"),
        cost=("cost", "sum"),
        gross_profit=("gross_profit", "sum"),
        order_lines=("order_line_id", "count"),
        orders=("order_id", "nunique"),
    )

    grouped["gross_margin_pct"] = np.where(
        grouped["revenue"] > 0,
        (grouped["gross_profit"] / grouped["revenue"] * 100.0).round(2),
        0.0,
    )
    grouped["aov"] = np.where(
        grouped["orders"] > 0,
        (grouped["revenue"] / grouped["orders"]).round(2),
        0.0,
    )
    return grouped.sort_values("revenue", ascending=False).reset_index(drop=True)


def calculate_pareto_80_20(schema: StarSchema, year_filter: Optional[int] = None) -> Tuple[pd.DataFrame, float]:
    """Computes customer revenue concentration and the Lorenz curve (Pareto 80/20).

    Args:
        schema: StarSchema dataclass
        year_filter: Optional integer year to restrict the fact table

    Returns:
        Tuple of:
        - pareto_df: per-customer rank, revenue share, cumulative share, top-20 flag
        - top_20_share_pct: % of revenue generated by the top 20% of accounts
          (0.0 when the filtered selection contains no revenue)
    """
    df = schema.fact_sales
    if year_filter is not None:
        df = df[(df["date_key"] // 10000) == year_filter]

    cust_rev = df.groupby("customer_id", as_index=False)["revenue"].sum() if not df.empty else pd.DataFrame({"customer_id": [], "revenue": []})
    cust_rev = pd.merge(
        schema.dim_customers[["customer_id", "customer_name", "tier", "segment"]],
        cust_rev,
        on="customer_id",
        how="left",
    ).fillna({"revenue": 0.0})

    cust_rev = cust_rev.sort_values("revenue", ascending=False).reset_index(drop=True)

    total_rev = float(cust_rev["revenue"].sum())
    n_customers = len(cust_rev)

    if total_rev <= 0 or n_customers == 0:
        cust_rev["revenue_share_pct"] = 0.0
        cust_rev["cum_revenue"] = 0.0
        cust_rev["cum_revenue_share_pct"] = 0.0
        cust_rev["customer_rank"] = cust_rev.index + 1
        cust_rev["customer_rank_pct"] = 0.0
        cust_rev["is_top_20_pct"] = False
        return cust_rev, 0.0

    cust_rev["revenue_share_pct"] = (cust_rev["revenue"] / total_rev * 100.0).round(4)
    cust_rev["cum_revenue"] = cust_rev["revenue"].cumsum()
    cust_rev["cum_revenue_share_pct"] = (cust_rev["cum_revenue"] / total_rev * 100.0).round(2)
    cust_rev["customer_rank"] = cust_rev.index + 1
    cust_rev["customer_rank_pct"] = (cust_rev["customer_rank"] / n_customers * 100.0).round(2)

    top_20_count = max(1, int(n_customers * 0.20))
    cust_rev["is_top_20_pct"] = cust_rev["customer_rank"] <= top_20_count

    top_20_share_pct = float(cust_rev.loc[cust_rev["is_top_20_pct"], "revenue_share_pct"].sum())

    return cust_rev, round(top_20_share_pct, 2)
