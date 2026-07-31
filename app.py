"""
app.py — Enterprise Business Intelligence & Data Storytelling Executive Dashboard.

Architecture:
- 3-Level Visual Hierarchy
  (L1: Summary KPI cards, L2: Trends & category unit economics, L3: Pareto 80/20
   Lorenz curve, regional split & granular audit)
- Star Schema (Esquema Estrella) driven by a DAX-equivalent Python KPI engine
- Full bilingual localization (English / Español) and a dark/light corporate theme

Data: 100% synthetic, deterministically generated from a fixed seed.
Profit: GROSS profit (revenue - COGS) throughout. Not net profitability.
"""

from pathlib import Path
from typing import Optional, Tuple

import pandas as pd
import streamlit as st

from src.data_pipeline import StarSchema, load_star_schema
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

# Offline-safe system font stack: no external font CDN request is issued.
FONT_STACK = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"

st.set_page_config(
    page_title="Executive BI Dashboard | Data Storytelling",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def inject_custom_css(dark_mode: bool) -> None:
    """Injects the institutional design system (elevated KPI cards, section rules)."""
    bg_color = "#0B0F19" if dark_mode else "#F8FAFC"
    sidebar_bg = "#0F1523" if dark_mode else "#FFFFFF"
    card_bg = "#111827" if dark_mode else "#FFFFFF"
    card_border = "#1F2937" if dark_mode else "#E2E8F0"
    text_color = "#F9FAFB" if dark_mode else "#0F172A"
    sub_color = "#9CA3AF" if dark_mode else "#64748B"
    accent_blue = "#3B82F6"
    emerald_green = "#10B981"
    amber_gold = "#F59E0B"

    st.markdown(
        f"""
    <style>
    html, body, [class*="css"] {{
        font-family: {FONT_STACK};
        color: {text_color};
    }}

    .stApp {{ background-color: {bg_color}; }}

    /* The sidebar must follow the theme toggle too, otherwise dark mode ships
       a white control panel next to a near-black canvas. Widget internals are
       restyled explicitly: recolouring only the container leaves dark text on a
       dark select, which is worse than not theming it at all. */
    [data-testid="stSidebar"] {{
        background-color: {sidebar_bg};
        border-right: 1px solid {card_border};
    }}
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3, [data-testid="stSidebar"] p {{
        color: {text_color};
    }}
    /* Selector note: Streamlit >=1.5x exposes selectboxes as
       [data-testid="stSelectbox"] with an inner [role="combobox"]; the older
       [data-baseweb="select"] hook no longer exists. Both the closed control and
       the open dropdown are themed, otherwise the popover stays light while the
       page is dark. */
    [data-testid="stSidebar"] [data-testid="stSelectbox"] > div,
    [data-testid="stSidebar"] [role="combobox"] {{
        background-color: {card_bg} !important;
        border-color: {card_border} !important;
        color: {text_color} !important;
    }}
    [data-testid="stSidebar"] [role="combobox"] * {{ color: {text_color} !important; }}
    [data-testid="stSidebar"] [data-testid="stSelectbox"] svg {{ fill: {sub_color}; }}

    [data-testid="stSelectboxVirtualDropdown"],
    [data-testid="stSelectboxVirtualDropdown"] [role="option"] {{
        background-color: {card_bg} !important;
        color: {text_color} !important;
    }}
    [data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover {{
        background-color: {accent_blue} !important;
        color: #FFFFFF !important;
    }}

    /* Streamlit's own heading styles win over the inherited body color. */
    h1, h2, h3, h4, h5, h6,
    [data-testid="stMarkdownContainer"] h1,
    [data-testid="stMarkdownContainer"] h2,
    [data-testid="stMarkdownContainer"] h3 {{ color: {text_color} !important; }}

    [data-testid="stCaptionContainer"], .stCaption {{ color: {sub_color} !important; }}

    /* Hide the hosting chrome so the dashboard reads as a product, not a demo.
       The header keeps its layout box, so it also needs the page background —
       otherwise a white band sits above the canvas in dark mode. */
    #MainMenu, footer, [data-testid="stToolbar"] {{ visibility: hidden; }}
    [data-testid="stHeader"] {{ background-color: {bg_color}; }}

    .kpi-card {{
        background: {card_bg};
        border: 1px solid {card_border};
        border-radius: 12px;
        padding: 18px 22px;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
        position: relative;
        overflow: hidden;
        height: 100%;
    }}
    .kpi-card:hover {{
        transform: translateY(-2px);
        box-shadow: 0 6px 18px rgba(59, 130, 246, 0.25);
        border-color: {accent_blue};
    }}
    .kpi-title {{
        font-size: 0.85rem;
        font-weight: 600;
        color: {sub_color};
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 6px;
    }}
    .kpi-value {{
        font-size: 1.85rem;
        font-weight: 700;
        color: {text_color};
        margin-bottom: 6px;
    }}
    .kpi-badge {{
        display: inline-block;
        font-size: 0.78rem;
        font-weight: 600;
        padding: 3px 8px;
        border-radius: 9999px;
        margin-right: 6px;
    }}
    .badge-pos {{
        background: rgba(16, 185, 129, 0.18);
        color: {emerald_green};
        border: 1px solid rgba(16, 185, 129, 0.3);
    }}
    .badge-neg {{
        background: rgba(239, 68, 68, 0.18);
        color: #EF4444;
        border: 1px solid rgba(239, 68, 68, 0.3);
    }}
    .badge-neutral {{
        background: rgba(245, 158, 11, 0.18);
        color: {amber_gold};
        border: 1px solid rgba(245, 158, 11, 0.3);
    }}
    .kpi-subtext {{ font-size: 0.78rem; color: {sub_color}; }}

    .section-header {{
        font-size: 1.25rem;
        font-weight: 700;
        margin-top: 28px;
        margin-bottom: 14px;
        border-left: 4px solid {accent_blue};
        padding-left: 12px;
        color: {text_color};
    }}
    </style>
    """,
        unsafe_allow_html=True,
    )


# Localization. Year-dependent strings carry {year}/{prev_year} placeholders so a
# label can never contradict the selected filter.
MESSAGES = {
    "es": {
        "title": "📊 Dashboard Ejecutivo de Inteligencia Comercial",
        "subtitle": "Data Storytelling y Análisis Dimensional en Esquema Estrella (equivalente Power BI DAX)",
        "synthetic_banner": "**Datos 100% sintéticos.** Generados de forma determinista (semilla fija) para demostrar modelado dimensional y cálculo de KPIs. No representan ninguna empresa ni cliente real.",
        "sidebar_header": "⚙️ Controles y Filtros",
        "theme_label": "🌙 Modo Oscuro Corporativo",
        "year_label": "📅 Año de Análisis",
        "region_label": "🌍 Región Comercial",
        "category_label": "📦 Categoría de Producto",
        "all_regions": "Todas las Regiones",
        "all_categories": "Todas las Categorías",
        "level1_title": "Nivel 1: Resumen Ejecutivo Comercial (KPIs DAX)",
        "rev_card_title": "Ingresos Totales ({year})",
        "profit_card_title": "Beneficio Bruto y Margen",
        "aov_card_title": "Pedidos y Ticket Medio (AOV)",
        "pareto_card_title": "Concentración Pareto 80/20",
        "yoy_label": "YoY",
        "vs_prev_year": "vs {prev_year}",
        "no_baseline": "Año base del histórico (ejercicio inicial)",
        "margin_label": "Margen Bruto",
        "checkouts": "pedidos",
        "lines_per_order": "líneas",
        "of_revenue": "del ingreso total",
        "level2_title": "Nivel 2: Dinámica de Ingresos y Rentabilidad por Categoría",
        "level3_title": "Nivel 3: Curva de Lorenz (Pareto 80/20), Regiones y Auditoría",
        "storytelling_title": "📖 Narrativa Analítica Comercial (Data Storytelling)",
        "story_yoy": "El análisis longitudinal {prev_year}–{year} revela una variación interanual del **{yoy}% en ingresos**, con la estacionalidad de Q4 como principal impulsor.",
        "story_yoy_na": "**{year}** es el ejercicio base (año 1 del histórico), con una facturación inicial de **${revenue:,.0f}** y sin comparativa interanual previa.",
        "story_pareto": "El **Principio de Pareto (80/20)** se confirma empíricamente: el **20% de las cuentas** concentra el **{pareto}% de la facturación** de {year}, con un **margen bruto del {margin}%** (excluye OPEX, logística y devoluciones).",
        "story_basket": "La cesta media contiene **{lines} líneas de producto** y **{units} unidades** por pedido, sobre {orders:,} pedidos y {lines_total:,} líneas. El ticket medio (AOV) es de **${aov:,.2f}** a nivel de cesta, no de línea individual.",
        "audit_tab": "📋 Auditoría Granular de Pedidos",
        "audit_note": "Muestra los pedidos del año y filtros seleccionados. La descarga respeta la selección activa.",
        "download_csv": "📥 Descargar Datos Filtrados (CSV)",
        "empty_selection": "⚠️ La combinación de filtros seleccionada no contiene pedidos. Ajusta región, categoría o año.",
        "footer": "Desarrollado por **Jean Carlos Rojas Herrera (RojasJeanDL)** — Portafolio de Data Analytics y BI",
        "col_labels": {
            "order_id": "Pedido", "date": "Fecha", "customer_name": "Cuenta", "tier": "Nivel",
            "product_name": "Producto", "category": "Categoría", "region_name": "Región",
            "quantity": "Uds.", "order_units": "Uds. Pedido", "unit_price": "Precio Unit.",
            "revenue": "Ingreso", "gross_profit": "Bº Bruto", "order_line": "Línea",
        },
    },
    "en": {
        "title": "📊 Enterprise Commercial Intelligence Dashboard",
        "subtitle": "Data Storytelling & Star Schema Dimensional Analysis (Power BI DAX equivalent)",
        "synthetic_banner": "**100% synthetic data.** Deterministically generated from a fixed seed to demonstrate dimensional modeling and KPI engineering. It represents no real company or customer.",
        "sidebar_header": "⚙️ Controls & Filters",
        "theme_label": "🌙 Corporate Dark Mode",
        "year_label": "📅 Analysis Year",
        "region_label": "🌍 Commercial Region",
        "category_label": "📦 Product Category",
        "all_regions": "All Regions",
        "all_categories": "All Categories",
        "level1_title": "Level 1: Executive Summary KPIs (DAX Equivalent)",
        "rev_card_title": "Total Revenue ({year})",
        "profit_card_title": "Gross Profit & Margin",
        "aov_card_title": "Orders & Avg. Order Value",
        "pareto_card_title": "Pareto 80/20 Concentration",
        "yoy_label": "YoY",
        "vs_prev_year": "vs {prev_year}",
        "no_baseline": "Historical baseline (first reporting period)",
        "margin_label": "Gross Margin",
        "checkouts": "orders",
        "lines_per_order": "lines",
        "of_revenue": "of total revenue",
        "level2_title": "Level 2: Revenue Dynamics & Category Unit Economics",
        "level3_title": "Level 3: Lorenz Curve (Pareto 80/20), Regions & Granular Audit",
        "storytelling_title": "📖 Executive Data Storytelling Narrative",
        "story_yoy": "Longitudinal comparison {prev_year}–{year} shows a **{yoy}% YoY change in revenue**, with Q4 seasonality as the dominant driver.",
        "story_yoy_na": "**{year}** serves as the historical baseline year (period 1), with initial revenue of **${revenue:,.0f}** and no prior-year comparison.",
        "story_pareto": "The **Pareto Principle (80/20)** holds empirically: **20% of accounts** concentrate **{pareto}% of {year} revenue**, at a **{margin}% gross margin** (excludes OPEX, logistics and returns).",
        "story_basket": "The average basket holds **{lines} product lines** and **{units} units** per order, across {orders:,} orders and {lines_total:,} lines. Average Order Value is **${aov:,.2f}** measured at basket level, not per individual line.",
        "audit_tab": "📋 Granular Order Audit Table",
        "audit_note": "Shows orders for the selected year and filters. The download respects the active selection.",
        "download_csv": "📥 Download Filtered Dataset (CSV)",
        "empty_selection": "⚠️ The selected filter combination contains no orders. Adjust region, category or year.",
        "footer": "Built by **Jean Carlos Rojas Herrera (RojasJeanDL)** — Data Analytics & BI Portfolio",
        "col_labels": {
            "order_id": "Order", "date": "Date", "customer_name": "Account", "tier": "Tier",
            "product_name": "Product", "category": "Category", "region_name": "Region",
            "quantity": "Qty", "order_units": "Order Units", "unit_price": "Unit Price",
            "revenue": "Revenue", "gross_profit": "Gross Profit", "order_line": "Line",
        },
    },
}


DATA_PATH = "data/enterprise_retail_sales.csv"

# Columns the KPI engine requires. Checked at startup so a code/data mismatch
# fails with an actionable message instead of a bare KeyError halfway down the page.
REQUIRED_FACT_COLUMNS = ("order_line_id", "order_id", "order_units", "date_key", "revenue", "gross_profit", "quantity")


def _data_fingerprint(path: str) -> Tuple[int, int]:
    """Size and mtime of the data file, used as a cache key.

    Without this, `@st.cache_data` on a zero-argument loader never invalidates:
    the CSV can change underneath a running process (a redeploy, a regeneration)
    and the app keeps serving the previously cached DataFrame indefinitely.
    """
    file = Path(path)
    if not file.exists():
        return (0, 0)
    stat = file.stat()
    return (stat.st_size, int(stat.st_mtime))


@st.cache_data(show_spinner=False)
def get_cached_fact_table(fingerprint: Tuple[int, int]) -> pd.DataFrame:  # noqa: ARG001
    """Loads the persisted fact table, re-reading whenever the file changes.

    `fingerprint` is not used in the body: it exists purely so the cache key
    tracks the underlying file.
    """
    return load_star_schema(data_path=DATA_PATH).fact_sales


@st.cache_data(show_spinner=False)
def get_available_years(fingerprint: Tuple[int, int]) -> list[int]:
    """Years actually present in the fact table, newest first."""
    fact = get_cached_fact_table(fingerprint)
    return sorted({int(k) // 10000 for k in fact["date_key"]}, reverse=True)


def build_schema(fact: pd.DataFrame) -> StarSchema:
    """Rebuilds a StarSchema around a (possibly filtered) fact table."""
    from src.data_pipeline import (
        _generate_dim_customers,
        _generate_dim_dates,
        _generate_dim_products,
        _generate_dim_regions,
    )

    return StarSchema(
        fact_sales=fact,
        dim_dates=_generate_dim_dates(),
        dim_customers=_generate_dim_customers()[0],
        dim_products=_generate_dim_products(),
        dim_regions=_generate_dim_regions(),
    )


def format_growth(value: Optional[float], positive_is_good: bool = True, lang: str = "es") -> Tuple[str, str]:
    """Renders a growth metric as (text, css_badge_class), showing Baseline year when undefined."""
    if value is None:
        return ("Año Base" if lang == "es" else "Baseline"), "badge-neutral"
    badge = ("badge-pos" if value >= 0 else "badge-neg") if positive_is_good else "badge-neutral"
    return f"{value:+.1f}%", badge


def format_yoy_badge(
    value: Optional[float],
    yoy_label: str,
    positive_is_good: bool = True,
    lang: str = "es",
) -> Tuple[str, str]:
    """Renders a YoY growth badge without redundant prefix when value is undefined (Baseline Year)."""
    if value is None:
        text = "Año Base (Sin YoY)" if lang == "es" else "Baseline (No YoY)"
        return text, "badge-neutral"
    badge = ("badge-pos" if value >= 0 else "badge-neg") if positive_is_good else "badge-neutral"
    return f"{yoy_label} {value:+.1f}%", badge


def kpi_card(title: str, value: str, badge_text: str, badge_class: str, subtext: str) -> str:
    """Renders one Level-1 executive KPI card."""
    return f"""
        <div class="kpi-card">
            <div class="kpi-title">{title}</div>
            <div class="kpi-value">{value}</div>
            <div>
                <span class="kpi-badge {badge_class}">{badge_text}</span>
                <span class="kpi-subtext">{subtext}</span>
            </div>
        </div>
    """


# ---------------------------------------------------------------- Sidebar state
_fingerprint = _data_fingerprint(DATA_PATH)
base_fact = get_cached_fact_table(_fingerprint)
available_years = get_available_years(_fingerprint)

# Fail fast and legibly if code and data are out of step — e.g. a deployment that
# synced app.py but left an older data/ or src/ behind.
_missing = [c for c in REQUIRED_FACT_COLUMNS if c not in base_fact.columns]
if _missing:
    st.error(
        f"Data/code mismatch: the fact table is missing {_missing}. "
        f"It has {list(base_fact.columns)}. "
        "This usually means a stale deployment — reboot the app so it re-syncs "
        "the repository, or delete data/ locally to force regeneration."
    )
    st.stop()

with st.sidebar:
    st.markdown("### 🌐 Language / Idioma")
    lang = "es" if st.radio("Idioma / Language", ["Español", "English"], horizontal=True, label_visibility="collapsed") == "Español" else "en"
    msg = MESSAGES[lang]

    dark_mode = st.toggle(msg["theme_label"], value=True)

    st.divider()
    st.markdown(f"### {msg['sidebar_header']}")

    selected_year = st.selectbox(msg["year_label"], available_years, index=0)

    schema_dims = build_schema(base_fact)
    region_names = list(schema_dims.dim_regions["region_name"])
    category_names = sorted(schema_dims.dim_products["category"].unique())

    # Language-independent keys keep the widget selection stable across EN/ES.
    selected_region = st.selectbox(
        msg["region_label"], [None] + region_names, index=0,
        format_func=lambda r: msg["all_regions"] if r is None else r,
    )
    selected_category = st.selectbox(
        msg["category_label"], [None] + category_names, index=0,
        format_func=lambda c: msg["all_categories"] if c is None else c,
    )

inject_custom_css(dark_mode=dark_mode)
prev_year = selected_year - 1

# ------------------------------------------------------------- Filter the facts
fact = base_fact
if selected_region is not None:
    valid_regions = set(schema_dims.dim_regions.loc[schema_dims.dim_regions["region_name"] == selected_region, "region_id"])
    fact = fact[fact["region_id"].isin(valid_regions)]
if selected_category is not None:
    valid_products = set(schema_dims.dim_products.loc[schema_dims.dim_products["category"] == selected_category, "product_id"])
    fact = fact[fact["product_id"].isin(valid_products)]
fact = fact.reset_index(drop=True)

filtered_schema = build_schema(fact)

# --------------------------------------------------------------- Compute KPIs
kpi = calculate_kpi_summary(filtered_schema, current_year=selected_year)
yoy_df = calculate_yoy_growth_series(filtered_schema, current_year=selected_year)
margin_cat_df = calculate_profit_margin_by_dimension(filtered_schema, dimension="category")
region_df = calculate_profit_margin_by_dimension(filtered_schema, dimension="region_name")
pareto_df, pareto_share = calculate_pareto_80_20(filtered_schema, year_filter=selected_year)

# --------------------------------------------------------------------- Header
st.title(msg["title"])
st.markdown(f"*{msg['subtitle']}*")
st.caption(msg["synthetic_banner"])
st.divider()

if kpi["revenue_curr"] == 0:
    st.warning(msg["empty_selection"])
    st.stop()

# --------------------------------------------- Level 1: Executive KPI cards
st.markdown(f'<div class="section-header">{msg["level1_title"]}</div>', unsafe_allow_html=True)
col1, col2, col3, col4 = st.columns(4)

yoy_rev_badge_text, yoy_rev_badge_class = format_yoy_badge(kpi["yoy_revenue_pct"], msg["yoy_label"], lang=lang)
baseline_note = msg["vs_prev_year"].format(prev_year=prev_year) if kpi["has_prior_year"] else msg["no_baseline"].format(prev_year=prev_year)

with col1:
    st.markdown(
        kpi_card(
            msg["rev_card_title"].format(year=selected_year),
            f'${kpi["revenue_curr"]:,.0f}',
            yoy_rev_badge_text,
            yoy_rev_badge_class,
            baseline_note,
        ),
        unsafe_allow_html=True,
    )

with col2:
    yoy_gp_badge_text, _ = format_yoy_badge(kpi["yoy_gross_profit_pct"], msg["yoy_label"], lang=lang)
    st.markdown(
        kpi_card(
            msg["profit_card_title"],
            f'${kpi["gross_profit_curr"]:,.0f}',
            f'{msg["margin_label"]}: {kpi["gross_margin_pct"]:.1f}%',
            "badge-pos" if kpi["gross_margin_pct"] >= 25 else "badge-neutral",
            yoy_gp_badge_text,
        ),
        unsafe_allow_html=True,
    )

with col3:
    yoy_aov_badge_text, yoy_aov_badge_class = format_yoy_badge(kpi["yoy_aov_pct"], msg["yoy_label"], lang=lang)
    st.markdown(
        kpi_card(
            msg["aov_card_title"],
            f'${kpi["aov_curr"]:,.2f}',
            yoy_aov_badge_text,
            yoy_aov_badge_class,
            f'{kpi["orders_curr"]:,} {msg["checkouts"]} · {kpi["lines_per_order_curr"]:.2f} {msg["lines_per_order"]}',
        ),
        unsafe_allow_html=True,
    )

with col4:
    st.markdown(
        kpi_card(
            msg["pareto_card_title"],
            f'{kpi["pareto_top_20_share_pct"]:.1f}%',
            "Top 20% Accounts",
            "badge-pos" if 75.0 <= kpi["pareto_top_20_share_pct"] <= 85.0 else "badge-neutral",
            msg["of_revenue"],
        ),
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

# ------------------------------------------------- Data storytelling narrative
if kpi["has_prior_year"]:
    story_1 = msg["story_yoy"].format(yoy=f'{kpi["yoy_revenue_pct"]:+.2f}', year=selected_year, prev_year=prev_year)
else:
    story_1 = msg["story_yoy_na"].format(year=selected_year, prev_year=prev_year, revenue=kpi["revenue_curr"])

story_2 = msg["story_pareto"].format(
    pareto=f'{kpi["pareto_top_20_share_pct"]:.2f}',
    margin=f'{kpi["gross_margin_pct"]:.2f}',
    year=selected_year,
)

story_3 = msg["story_basket"].format(
    lines=f'{kpi["lines_per_order_curr"]:.2f}',
    units=f'{kpi["units_per_order_curr"]:.2f}',
    orders=kpi["orders_curr"],
    lines_total=kpi["order_lines_curr"],
    aov=kpi["aov_curr"],
)

st.info(f"**{msg['storytelling_title']}**\n\n1. {story_1}\n2. {story_2}\n3. {story_3}", icon="💡")

# ------------------------------------------- Level 2: Trends & unit economics
st.markdown(f'<div class="section-header">{msg["level2_title"]}</div>', unsafe_allow_html=True)
col_chart1, col_chart2 = st.columns(2)
with col_chart1:
    st.plotly_chart(
        create_revenue_yoy_chart(yoy_df, lang=lang, dark_mode=dark_mode, current_year=selected_year),
        use_container_width=True,
    )
with col_chart2:
    st.plotly_chart(create_profit_margin_chart(margin_cat_df, lang=lang, dark_mode=dark_mode), use_container_width=True)

# ------------------------------- Level 3: Lorenz curve, regions & audit table
st.markdown(f'<div class="section-header">{msg["level3_title"]}</div>', unsafe_allow_html=True)
col_lorenz, col_regional = st.columns(2)
with col_lorenz:
    st.plotly_chart(
        create_pareto_lorenz_chart(pareto_df, top_20_share=pareto_share, lang=lang, dark_mode=dark_mode),
        use_container_width=True,
    )
with col_regional:
    st.plotly_chart(create_regional_performance_chart(region_df, lang=lang, dark_mode=dark_mode), use_container_width=True)

with st.expander(msg["audit_tab"], expanded=False):
    st.caption(msg["audit_note"])

    audit_df = fact[(fact["date_key"] // 10000) == selected_year].copy()
    audit_df = audit_df.merge(schema_dims.dim_customers[["customer_id", "customer_name", "tier"]], on="customer_id", how="left")
    audit_df = audit_df.merge(schema_dims.dim_products[["product_id", "product_name", "category"]], on="product_id", how="left")
    audit_df = audit_df.merge(schema_dims.dim_regions[["region_id", "region_name"]], on="region_id", how="left")

    display_cols = [
        "order_id", "order_line", "date", "customer_name", "tier", "product_name",
        "category", "region_name", "quantity", "unit_price", "revenue", "gross_profit",
    ]
    audit_view = audit_df[display_cols].sort_values(["date", "order_id", "order_line"], ascending=[False, True, True])

    st.dataframe(
        audit_view.rename(columns=msg["col_labels"]),
        use_container_width=True,
        hide_index=True,
    )
    st.download_button(
        label=msg["download_csv"],
        data=audit_view.to_csv(index=False).encode("utf-8"),
        file_name=f"enterprise_sales_audit_{selected_year}.csv",
        mime="text/csv",
    )

st.divider()
st.markdown(
    f'<div style="text-align: center; color: #64748B; font-size: 0.82rem; padding: 12px 0;">{msg["footer"]}</div>',
    unsafe_allow_html=True,
)
