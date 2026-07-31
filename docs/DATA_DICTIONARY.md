# 📐 Data Dictionary & Dimensional Model

**Project:** `dashboard-data-storytelling`
**Model:** Star Schema (Esquema Estrella) — 1 fact table, 4 dimension tables

---

## ⚠️ Provenance / Procedencia

**EN —** Every record is **synthetic**, generated deterministically by
`src/data_pipeline.py` from a fixed seed (`seed=42`). It represents no real
company, customer or transaction. Regenerating with the same seed reproduces a
byte-identical fact table (asserted by `test_generation_is_deterministic`).

**ES —** Todos los registros son **sintéticos**, generados de forma determinista
por `src/data_pipeline.py` con semilla fija (`seed=42`). No representan ninguna
empresa, cliente ni transacción real.

---

## 1. Schema diagram

```
                        ┌──────────────────┐
                        │    dim_dates     │
                        │  PK date_key     │
                        └────────┬─────────┘
                                 │
  ┌──────────────────┐           │           ┌──────────────────┐
  │  dim_customers   │           │           │   dim_products   │
  │  PK customer_id  │           │           │  PK product_id   │
  └────────┬─────────┘           │           └─────────┬────────┘
           │                     │                     │
           │        ┌────────────┴────────────┐        │
           └────────┤       fact_sales        ├────────┘
                    │  grain: ORDER LINE      │
                    │  PK  order_line_id      │
                    │  ..  order_id (grouping)│
                    │  FK  date_key           │
                    │  FK  customer_id        │
                    │  FK  product_id         │
                    │  FK  region_id          │
                    └────────────┬────────────┘
                                 │
                        ┌────────┴─────────┐
                        │   dim_regions    │
                        │  PK region_id    │
                        └──────────────────┘
```

Referential integrity is asserted on every load and in the test suite via
`StarSchema.validate_referential_integrity()`, which returns the orphan-key count
per foreign key. All four must be `0`.

---

## 2. `fact_sales` — Fact table (45,561 order lines / 25,000 orders)

**Grain: one row = ONE ORDER LINE.** An order (`order_id`) carries one or more
lines, each for a distinct product. This is the grain a real order management
system uses, and it is what makes AOV a genuine basket-level metric.

Basket composition (measured, not assumed):

| Lines in order | Orders | Share |
| ---: | ---: | ---: |
| 1 | 14,041 | 56.16% |
| 2 | 5,674 | 22.70% |
| 3 | 2,708 | 10.83% |
| 4 | 1,411 | 5.64% |
| 5 | 741 | 2.96% |
| 6 | 294 | 1.18% |
| 7 | 113 | 0.45% |
| 8 | 18 | 0.07% |

Mean **1.822 lines** and **4.942 units** per order; 43.84% of orders are
multi-line.

| Column | Type | Description |
| :--- | :--- | :--- |
| `order_line_id` | `str` | **Primary key.** Format `ORD-2024xxxxx-L{n}`. |
| `order_id` | `str` | Order grouping key — **not unique** at row level. Count it with `nunique()`. |
| `order_line` | `int` | Line number within the order, dense and 1-based. |
| `date_key` | `int` | FK → `dim_dates.date_key`. Integer `YYYYMMDD`. Year = `date_key // 10000`, year-month = `date_key // 100`. |
| `date` | `datetime64` | Denormalised calendar date, for display and sorting. |
| `customer_id` | `str` | FK → `dim_customers.customer_id`. |
| `product_id` | `str` | FK → `dim_products.product_id`. |
| `region_id` | `str` | FK → `dim_regions.region_id`. |
| `quantity` | `int` | Units on this line. Poisson(λ=2.5) clipped to 1–25, then summed across consolidated duplicate SKUs. |
| `order_units` | `int` | Total units across the whole order. Identical on every line of the order; drives the volume discount. |
| `unit_price` | `float` | Effective price after the volume discount (5% off when `order_units >= 10`). |
| `unit_cost` | `float` | COGS per unit, from `dim_products.unit_cost`. |
| `revenue` | `float` | `unit_price × quantity`. |
| `cost` | `float` | `unit_cost × quantity` (COGS). |
| `gross_profit` | `float` | `revenue − cost`. **Gross, not net** — see §5. |

The accounting identity `gross_profit = revenue − cost` is asserted row-by-row in
`test_gross_profit_accounting_identity`.

### Order-grain invariants

`StarSchema.validate_order_grain()` enforces what a real OMS guarantees, and all
three must return `0`:

| Invariant | Meaning |
| :--- | :--- |
| `duplicate_sku_in_order` | An order never carries the same product on two lines. The generator **consolidates** duplicate SKUs by summing units, exactly as an order system would. |
| `inconsistent_order_header` | Every line of an order shares the same `date_key`, `customer_id` and `region_id` — header attributes cannot vary line to line. |
| `duplicate_line_id` | `order_line_id` is unique across the fact table. |

### Commercial terms

The volume discount is earned by the **order**, on total basket units, not by an
individual line. A basket of 4 + 8 units qualifies even though neither line
reaches the threshold on its own. 3,144 orders (12.6%) earn it.

### Sidecar metadata

`data/enterprise_retail_sales.meta.json` records the generation parameters
(`schema_version`, `n_orders`, `n_customers`, `start_date`, `end_date`, `seed`).
`load_star_schema()` reads it to rebuild the dimensions with the *same*
parameters that produced the fact table. Without it, dimensions rebuilt from
hardcoded defaults could silently orphan foreign keys.

---

## 3. Dimension tables

### `dim_dates` (731 rows — 2024-01-01 → 2025-12-31, 2024 is a leap year)

| Column | Type | Description |
| :--- | :--- | :--- |
| `date_key` | `int` | Primary key, `YYYYMMDD`. |
| `date` | `datetime64` | Calendar date. |
| `year`, `quarter`, `month`, `day` | `int` | Calendar parts. |
| `month_name`, `day_name` | `str` | Abbreviated names (`Jan`, `Mon`). |
| `is_weekend` | `int` | 1 for Sat/Sun. |
| `year_month` | `str` | `YYYY-MM`. |

### `dim_customers` (500 rows)

| Column | Type | Description |
| :--- | :--- | :--- |
| `customer_id` | `str` | Primary key, `CUST-0001`…`CUST-0500`. |
| `customer_name` | `str` | Synthetic account label. |
| `segment` | `str` | `B2B Enterprise` / `B2B Mid-Market` / `B2B SMB` / `B2C Prosumer`. |
| `country` | `str` | One of 8 countries, round-robin assigned. |
| `tier` | `str` | `Enterprise Diamond` (top 5%), `Corporate Platinum` (5–20%), `Business Gold` (20–50%), `Standard Silver` (50–100%). |

Order assignment uses a Zipf/power-law weight `∝ 1 / rank^1.05`, which is what
produces the empirical Pareto concentration (~80%). The distribution is
deterministic by construction — no RNG is involved in building the weights.

### `dim_products` (20 rows)

| Column | Type | Description |
| :--- | :--- | :--- |
| `product_id` | `str` | Primary key, `PRD-001`…`PRD-020`. |
| `product_name` | `str` | Catalogue name. |
| `category` | `str` | `Software & SaaS`, `Electronics`, `Home & Office`, `Apparel & Merch`. |
| `sub_category` | `str` | 20 distinct sub-categories. |
| `base_price` | `float` | List price before volume discount. |
| `unit_cost` | `float` | COGS per unit. |
| `target_gross_margin` | `float` | `(base_price − unit_cost) / base_price`, rounded to 4 dp. |

### `dim_regions` (4 rows)

| Column | Type | Description |
| :--- | :--- | :--- |
| `region_id` | `str` | Primary key: `REG-NA`, `REG-EMEA`, `REG-LATAM`, `REG-APAC`. |
| `region_name` | `str` | North America, Europe & MEA, Latin America, Asia-Pacific. |
| `market_zone` | `str` | `Developed` / `Emerging`. |
| `currency` | `str` | Nominal reporting currency. **All monetary values in the fact table are USD** — no FX conversion is modelled. |

Sampling weights: NA 40%, EMEA 30%, LATAM 18%, APAC 12%.

---

## 4. KPI definitions (`src/kpi_metrics.py`)

| Metric | Formula | DAX analogue |
| :--- | :--- | :--- |
| **YoY Revenue %** | `(rev_curr − rev_prev) / rev_prev × 100` | `DIVIDE([Rev] − [Rev LY], [Rev LY])` |
| **MoM Revenue %** | Last populated month of the selected year vs the preceding calendar month (may cross the year boundary) | `DIVIDE([Rev] − [Rev PM], [Rev PM])` |
| **Gross Margin %** | `gross_profit.sum() / revenue.sum() × 100` | `DIVIDE([Gross Profit], [Revenue])` |
| **AOV** | `revenue.sum() / order_id.nunique()` | `DIVIDE([Revenue], DISTINCTCOUNT(Order))` |
| **Lines per order** | `len(fact) / order_id.nunique()` | `DIVIDE(COUNTROWS(Sales), DISTINCTCOUNT(Order))` |
| **Units per order** | `quantity.sum() / order_id.nunique()` | `DIVIDE(SUM(Qty), DISTINCTCOUNT(Order))` |
| **Pareto Top-20% share** | Rank customers by revenue desc; sum the revenue share of the first `⌊0.20 × N⌋` accounts | `RANKX` + cumulative `CALCULATE` |

### Counting orders by dimension

`calculate_profit_margin_by_dimension` joins the dimension onto the fact table and
counts `order_id` **distinct once per group**. Pre-aggregating per product and then
summing those counts would double-count any basket carrying two SKUs of the same
category.

Consequence to read carefully: `orders` means *"distinct orders containing this
group"*, so the column **does not sum to the global order count** (38,645 vs
25,000). A multi-category basket legitimately belongs to several groups. Revenue,
cost, gross profit and `order_lines` do reconcile exactly.

### Null semantics

Growth metrics return **`None`, never `0.0`**, when the comparison baseline is
absent (e.g. 2024 YoY, where 2023 is outside the dataset). The UI renders `None`
as `Año Base` / `Baseline`. Reporting an unavailable comparison as flat growth would fabricate a
business fact. Enforced by `test_missing_baseline_year_returns_none_not_zero`.

---

## 5. Known limitations

| # | Limitation | Consequence |
| :-- | :--- | :--- |
| **L1** | `gross_profit` excludes OPEX, CAC, shipping, returns and tax. | The blended ~64% margin is a **gross** margin. It is not comparable to a real retailer's net margin and must never be labelled "net profit". |
| **L3** | Catalogue is weighted toward Software & SaaS (~83% gross margin, ~61% of revenue). | Inflates the blended margin well above physical-retail norms. |
| **L4** | Only 2024–2025 exist. | YoY is defined for 2025 only; 2024 correctly reports `None`. |
| **L5** | The generator up-weights 2025 by a factor of 1.185, but day weights are normalised across the full calendar (Q4 seasonality is present in both years). | Realised YoY is **+16.19%**, not +18.5%. The dashboard reports the measured value, not the design intent. |
| **L6** | All amounts are USD; `dim_regions.currency` is descriptive only. | No FX translation, so EMEA figures are not true EUR. |
| **L8** | Basket size is drawn from one global distribution, independent of customer segment. A B2B Enterprise account has the same basket profile as a B2C Prosumer. | Segment-level basket analysis would not be meaningful on this data. |
| **L9** | No returns, cancellations or partial shipments; every line is a completed sale. | Net revenue equals gross revenue; there is no returns rate to analyse. |

> **Resolved in schema 3.0 — former L2 (single-line orders).** The fact table moved
> from one-row-per-order to one-row-per-order-line with a realistic basket-size
> distribution. AOV is now a true basket metric: the previous model understated it
> by **45.1%** ($2,913.70 average line value vs $5,310.42 basket AOV in 2025).
