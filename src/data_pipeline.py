"""
src/data_pipeline.py — Enterprise Retail Data Pipeline & Star Schema Model.

This module is responsible for:
1. Generating a deterministic, SYNTHETIC E-Commerce / Retail dataset with a
   Power-Law (Pareto 80/20) customer spend distribution and YoY growth.
2. Structuring raw transactional data into a Star Schema (Esquema Estrella)
   equivalent to Power BI / DAX / Power Query data modeling:
   - Fact Table: fact_sales
   - Dimension Tables: dim_dates, dim_customers, dim_products, dim_regions

IMPORTANT — accounting semantics:
    The fact table exposes `gross_profit = revenue - COGS`, where COGS is
    `unit_cost * quantity`. This is GROSS profit (contribution margin), NOT net
    profit: it excludes operating expenses, customer acquisition cost, shipping,
    returns and taxes. Every label in this project reflects that distinction.

IMPORTANT — data provenance:
    All records are synthetic and generated from a fixed seed. No real company,
    customer or transaction is represented.
"""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Dict, Optional, Tuple
import numpy as np
import pandas as pd

# Bumped whenever the fact-table column contract changes.
SCHEMA_VERSION = "2.0"

# Default generation parameters. Persisted alongside the CSV so that dimensions
# can be rebuilt with the exact parameters used to build the fact table.
DEFAULT_N_ORDERS = 25000
DEFAULT_N_CUSTOMERS = 500
DEFAULT_START_DATE = "2024-01-01"
DEFAULT_END_DATE = "2025-12-31"
DEFAULT_SEED = 42

FACT_COLUMNS = [
    "order_id",
    "date_key",
    "date",
    "customer_id",
    "product_id",
    "region_id",
    "quantity",
    "unit_price",
    "unit_cost",
    "revenue",
    "cost",
    "gross_profit",
]


@dataclass
class StarSchema:
    """Dataclass holding the structured Star Schema (Esquema Estrella)."""

    fact_sales: pd.DataFrame
    dim_dates: pd.DataFrame
    dim_customers: pd.DataFrame
    dim_products: pd.DataFrame
    dim_regions: pd.DataFrame

    def get_summary_stats(self) -> Dict[str, float]:
        """Returns basic record counts and revenue audit numbers."""
        return {
            "fact_rows": len(self.fact_sales),
            "dim_dates_rows": len(self.dim_dates),
            "dim_customers_rows": len(self.dim_customers),
            "dim_products_rows": len(self.dim_products),
            "dim_regions_rows": len(self.dim_regions),
            "total_revenue": float(self.fact_sales["revenue"].sum()),
            "total_gross_profit": float(self.fact_sales["gross_profit"].sum()),
        }

    def validate_referential_integrity(self) -> Dict[str, int]:
        """Counts orphan foreign keys in the fact table against every dimension.

        Returns:
            Mapping of foreign key column -> number of fact rows whose key is
            absent from the corresponding dimension table. All zeros means the
            star schema is sound.
        """
        checks = {
            "region_id": self.dim_regions["region_id"],
            "product_id": self.dim_products["product_id"],
            "customer_id": self.dim_customers["customer_id"],
            "date_key": self.dim_dates["date_key"],
        }
        return {
            fk: int((~self.fact_sales[fk].isin(set(dim_keys))).sum())
            for fk, dim_keys in checks.items()
        }


def _generate_dim_regions() -> pd.DataFrame:
    """Generates the geographical region dimension table."""
    regions_data = [
        {"region_id": "REG-NA", "region_name": "North America", "market_zone": "Developed", "currency": "USD"},
        {"region_id": "REG-EMEA", "region_name": "Europe & MEA", "market_zone": "Developed", "currency": "EUR"},
        {"region_id": "REG-LATAM", "region_name": "Latin America", "market_zone": "Emerging", "currency": "USD"},
        {"region_id": "REG-APAC", "region_name": "Asia-Pacific", "market_zone": "Emerging", "currency": "USD"},
    ]
    return pd.DataFrame(regions_data)


def _generate_dim_products() -> pd.DataFrame:
    """Generates the product catalog with per-category gross margins."""
    products_data = [
        # Electronics (Gross margin ~24-28%)
        {"product_id": "PRD-001", "product_name": "ProBook Ultra 15", "category": "Electronics", "sub_category": "Laptops", "base_price": 1299.0, "unit_cost": 961.0},
        {"product_id": "PRD-002", "product_name": "4K Executive Display 32", "category": "Electronics", "sub_category": "Monitors", "base_price": 499.0, "unit_cost": 369.0},
        {"product_id": "PRD-003", "product_name": "Enterprise Server Node X", "category": "Electronics", "sub_category": "Servers", "base_price": 3499.0, "unit_cost": 2589.0},
        {"product_id": "PRD-004", "product_name": "Wireless Noise-Cancel Headset", "category": "Electronics", "sub_category": "Audio", "base_price": 249.0, "unit_cost": 179.0},
        {"product_id": "PRD-005", "product_name": "Smart Docking Station Gen2", "category": "Electronics", "sub_category": "Accessories", "base_price": 189.0, "unit_cost": 138.0},
        # Software & SaaS (Gross margin ~78-85%)
        {"product_id": "PRD-006", "product_name": "BI Analytics Pro License (Anual)", "category": "Software & SaaS", "sub_category": "Analytics", "base_price": 1499.0, "unit_cost": 250.0},
        {"product_id": "PRD-007", "product_name": "Cloud Data Engine Seat", "category": "Software & SaaS", "sub_category": "Cloud", "base_price": 899.0, "unit_cost": 150.0},
        {"product_id": "PRD-008", "product_name": "CyberSecurity Zero-Trust Pack", "category": "Software & SaaS", "sub_category": "Security", "base_price": 2199.0, "unit_cost": 390.0},
        {"product_id": "PRD-009", "product_name": "ERP Financial Suite License", "category": "Software & SaaS", "sub_category": "ERP", "base_price": 4599.0, "unit_cost": 820.0},
        {"product_id": "PRD-010", "product_name": "AI Quantitative Engine Add-on", "category": "Software & SaaS", "sub_category": "AI/ML", "base_price": 3299.0, "unit_cost": 500.0},
        # Home & Office Equipment (Gross margin ~38-44%)
        {"product_id": "PRD-011", "product_name": "Ergonomic Executive Chair Pro", "category": "Home & Office", "sub_category": "Furniture", "base_price": 649.0, "unit_cost": 389.0},
        {"product_id": "PRD-012", "product_name": "Standing Motorized Desk 60", "category": "Home & Office", "sub_category": "Furniture", "base_price": 799.0, "unit_cost": 469.0},
        {"product_id": "PRD-013", "product_name": "Acoustic Pod Workspace Unit", "category": "Home & Office", "sub_category": "Architecture", "base_price": 5499.0, "unit_cost": 3290.0},
        {"product_id": "PRD-014", "product_name": "LED Smart Desk Lamp", "category": "Home & Office", "sub_category": "Lighting", "base_price": 119.0, "unit_cost": 69.0},
        {"product_id": "PRD-015", "product_name": "Conference Video Bar 4K", "category": "Home & Office", "sub_category": "AV Equipment", "base_price": 899.0, "unit_cost": 520.0},
        # Corporate Apparel & Merch (Gross margin ~48-55%)
        {"product_id": "PRD-016", "product_name": "Executive Merino Wool Jacket", "category": "Apparel & Merch", "sub_category": "Outerwear", "base_price": 210.0, "unit_cost": 105.0},
        {"product_id": "PRD-017", "product_name": "Premium Leather Business Bag", "category": "Apparel & Merch", "sub_category": "Bags", "base_price": 310.0, "unit_cost": 150.0},
        {"product_id": "PRD-018", "product_name": "Corporate Polo Tech-Dry Pack (5)", "category": "Apparel & Merch", "sub_category": "Apparel", "base_price": 150.0, "unit_cost": 70.0},
        {"product_id": "PRD-019", "product_name": "Insulated Titanium Water Bottle", "category": "Apparel & Merch", "sub_category": "Accessories", "base_price": 45.0, "unit_cost": 21.0},
        {"product_id": "PRD-020", "product_name": "Luxury Corporate Gift Set", "category": "Apparel & Merch", "sub_category": "Gifts", "base_price": 280.0, "unit_cost": 135.0},
    ]
    df = pd.DataFrame(products_data)
    df["target_gross_margin"] = ((df["base_price"] - df["unit_cost"]) / df["base_price"]).round(4)
    return df


def _generate_dim_customers(n_customers: int = DEFAULT_N_CUSTOMERS) -> Tuple[pd.DataFrame, np.ndarray]:
    """Generates customer accounts with a Zipf / Power-Law Pareto spend weight.

    The distribution is deterministic by construction (no RNG involved): account
    rank `i` receives weight proportional to `1 / i**1.05`, which yields an
    empirical Lorenz curve close to the classic 80/20 concentration.

    Returns:
        dim_customers: DataFrame with customer metadata
        pareto_weights: Normalized probability weights for order assignment
    """
    raw_weights = 1.0 / (np.arange(1, n_customers + 1) ** 1.05)
    pareto_weights = raw_weights / raw_weights.sum()

    segments = []
    countries = []
    tiers = []

    country_pool = ["United States", "Germany", "United Kingdom", "Mexico", "Brazil", "Japan", "Canada", "France"]

    for i in range(n_customers):
        if i < int(n_customers * 0.05):
            tiers.append("Enterprise Diamond")
            segments.append("B2B Enterprise")
        elif i < int(n_customers * 0.20):
            tiers.append("Corporate Platinum")
            segments.append("B2B Mid-Market")
        elif i < int(n_customers * 0.50):
            tiers.append("Business Gold")
            segments.append("B2B SMB")
        else:
            tiers.append("Standard Silver")
            segments.append("B2C Prosumer")

        countries.append(country_pool[i % len(country_pool)])

    df = pd.DataFrame(
        {
            "customer_id": [f"CUST-{i+1:04d}" for i in range(n_customers)],
            "customer_name": [f"Account {i+1} ({tiers[i]})" for i in range(n_customers)],
            "segment": segments,
            "country": countries,
            "tier": tiers,
        }
    )
    return df, pareto_weights


def _generate_dim_dates(start_date: str = DEFAULT_START_DATE, end_date: str = DEFAULT_END_DATE) -> pd.DataFrame:
    """Generates the full calendar dimension table with YoY/MoM flags."""
    dates = pd.date_range(start=start_date, end=end_date, freq="D")
    df = pd.DataFrame({"date": dates})
    df["date_key"] = df["date"].dt.strftime("%Y%m%d").astype(int)
    df["year"] = df["date"].dt.year
    df["quarter"] = df["date"].dt.quarter
    df["month"] = df["date"].dt.month
    df["month_name"] = df["date"].dt.strftime("%b")
    df["day"] = df["date"].dt.day
    df["day_name"] = df["date"].dt.strftime("%a")
    df["is_weekend"] = df["date"].dt.dayofweek.isin([5, 6]).astype(int)
    df["year_month"] = df["date"].dt.strftime("%Y-%m")
    return df


def _meta_path(data_path: Path) -> Path:
    """Returns the sidecar metadata path for a given fact-table CSV path."""
    return data_path.with_suffix(".meta.json")


def generate_enterprise_retail_data(
    n_orders: int = DEFAULT_N_ORDERS,
    start_date: str = DEFAULT_START_DATE,
    end_date: str = DEFAULT_END_DATE,
    seed: int = DEFAULT_SEED,
    n_customers: int = DEFAULT_N_CUSTOMERS,
    output_path: Optional[str] = "data/enterprise_retail_sales.csv",
) -> StarSchema:
    """Generates a synthetic enterprise retail dataset and returns a StarSchema.

    Args:
        n_orders: Total sales transactions to simulate across the date range
        start_date: Beginning date of simulation
        end_date: Ending date of simulation
        seed: Random seed for exact reproducibility
        n_customers: Number of customer accounts in dim_customers
        output_path: CSV output path. A sidecar `.meta.json` recording the
            generation parameters is written next to it so that `load_star_schema`
            can rebuild the dimensions with the exact same parameters.

    Returns:
        StarSchema dataclass containing the fact table and 4 dimension tables.
    """
    rng = np.random.default_rng(seed)

    # 1. Generate Dimensions
    dim_regions = _generate_dim_regions()
    dim_products = _generate_dim_products()
    dim_customers, customer_weights = _generate_dim_customers(n_customers=n_customers)
    dim_dates = _generate_dim_dates(start_date=start_date, end_date=end_date)

    # 2. Temporal probability distribution: 2025 is up-weighted vs 2024, plus Q4
    #    seasonality. Note these are *relative sampling weights*, so the realised
    #    YoY growth is lower than the raw 1.185 factor once weights are normalised
    #    over the full calendar (see docs/DATA_DICTIONARY.md).
    days = len(dim_dates)
    day_years = dim_dates["year"].to_numpy()
    day_months = dim_dates["month"].to_numpy()

    base_trend = np.where(day_years == 2025, 1.185, 1.0)
    seasonality = np.where(np.isin(day_months, [11, 12]), 1.45, 1.0)  # Nov/Dec peak
    day_weights = base_trend * seasonality
    day_weights = day_weights / day_weights.sum()

    # 3. Sample fact transactions (fully vectorized)
    sampled_day_indices = rng.choice(days, size=n_orders, p=day_weights)
    sampled_dates = dim_dates.iloc[sampled_day_indices].reset_index(drop=True)

    sampled_cust_indices = rng.choice(len(dim_customers), size=n_orders, p=customer_weights)
    sampled_customers = dim_customers.iloc[sampled_cust_indices].reset_index(drop=True)

    # Product popularity weights (Software and Electronics higher volume)
    prod_weights = np.array([4, 4, 2, 5, 5, 6, 6, 4, 3, 4, 3, 3, 1, 4, 3, 4, 4, 5, 4, 3], dtype=float)
    prod_weights = prod_weights / prod_weights.sum()
    sampled_prod_indices = rng.choice(len(dim_products), size=n_orders, p=prod_weights)
    sampled_products = dim_products.iloc[sampled_prod_indices].reset_index(drop=True)

    # Region weights (NA 40%, EMEA 30%, LATAM 18%, APAC 12%)
    region_weights = np.array([0.40, 0.30, 0.18, 0.12])
    sampled_reg_indices = rng.choice(len(dim_regions), size=n_orders, p=region_weights)
    sampled_regions = dim_regions.iloc[sampled_reg_indices].reset_index(drop=True)

    # Quantity: Poisson mixture clipped to 1..25 units per line item
    quantities = rng.poisson(lam=2.5, size=n_orders)
    quantities = np.clip(quantities, 1, 25)

    # Financials
    unit_prices = sampled_products["base_price"].to_numpy()
    unit_costs = sampled_products["unit_cost"].to_numpy()

    # Volume discount: orders of 10+ units get 5% off list price
    discount_multiplier = np.where(quantities >= 10, 0.95, 1.0)
    effective_unit_prices = (unit_prices * discount_multiplier).round(2)

    revenues = (effective_unit_prices * quantities).round(2)
    costs = (unit_costs * quantities).round(2)
    gross_profits = (revenues - costs).round(2)

    fact_sales = pd.DataFrame(
        {
            "order_id": [f"ORD-{202400000 + i + 1}" for i in range(n_orders)],
            "date_key": sampled_dates["date_key"].to_numpy(),
            "date": sampled_dates["date"].to_numpy(),
            "customer_id": sampled_customers["customer_id"].to_numpy(),
            "product_id": sampled_products["product_id"].to_numpy(),
            "region_id": sampled_regions["region_id"].to_numpy(),
            "quantity": quantities,
            "unit_price": effective_unit_prices,
            "unit_cost": unit_costs,
            "revenue": revenues,
            "cost": costs,
            "gross_profit": gross_profits,
        }
    )

    fact_sales = fact_sales.sort_values("date_key").reset_index(drop=True)

    # 4. Persist fact table + generation metadata
    if output_path:
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        fact_sales.to_csv(out_file, index=False)
        _meta_path(out_file).write_text(
            json.dumps(
                {
                    "schema_version": SCHEMA_VERSION,
                    "n_orders": n_orders,
                    "n_customers": n_customers,
                    "start_date": start_date,
                    "end_date": end_date,
                    "seed": seed,
                    "fact_columns": FACT_COLUMNS,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    return StarSchema(
        fact_sales=fact_sales,
        dim_dates=dim_dates,
        dim_customers=dim_customers,
        dim_products=dim_products,
        dim_regions=dim_regions,
    )


def load_star_schema(
    data_path: str = "data/enterprise_retail_sales.csv",
    force_regenerate: bool = False,
) -> StarSchema:
    """Loads the star schema from disk, or regenerates it if missing/stale.

    The dimension tables are *not* stored on disk; they are rebuilt in memory.
    To keep that rebuild consistent with the persisted fact table, the generation
    parameters are read back from the sidecar `.meta.json`. If that file is
    missing, its schema version does not match, or the reconstructed schema has
    orphan foreign keys, the dataset is regenerated from scratch rather than
    silently serving a broken model.

    Raises:
        ValueError: if a freshly regenerated schema still fails integrity checks.
    """
    path = Path(data_path)
    meta_file = _meta_path(path)

    if force_regenerate or not path.exists() or not meta_file.exists():
        return generate_enterprise_retail_data(output_path=data_path)

    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return generate_enterprise_retail_data(output_path=data_path)

    if meta.get("schema_version") != SCHEMA_VERSION:
        return generate_enterprise_retail_data(output_path=data_path)

    fact_sales = pd.read_csv(path, parse_dates=["date"])

    missing_cols = [c for c in FACT_COLUMNS if c not in fact_sales.columns]
    if missing_cols:
        return generate_enterprise_retail_data(output_path=data_path)

    schema = StarSchema(
        fact_sales=fact_sales,
        dim_dates=_generate_dim_dates(
            start_date=meta.get("start_date", DEFAULT_START_DATE),
            end_date=meta.get("end_date", DEFAULT_END_DATE),
        ),
        dim_customers=_generate_dim_customers(
            n_customers=meta.get("n_customers", DEFAULT_N_CUSTOMERS)
        )[0],
        dim_products=_generate_dim_products(),
        dim_regions=_generate_dim_regions(),
    )

    orphans = schema.validate_referential_integrity()
    if any(orphans.values()):
        # Persisted fact table is inconsistent with the rebuilt dimensions.
        schema = generate_enterprise_retail_data(output_path=data_path)
        orphans = schema.validate_referential_integrity()
        if any(orphans.values()):
            raise ValueError(f"Star schema referential integrity violated after regeneration: {orphans}")

    return schema
