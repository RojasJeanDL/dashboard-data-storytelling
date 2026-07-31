"""
src/visualization_utils.py — Corporate Plotly Visualization & Theme Engine.

Provides institutional executive styling (sRGB hex palette), and interactive
charts for the 3-Level BI Hierarchy Dashboard.

All profit series rendered here are GROSS profit (revenue - COGS). Labels say so
explicitly; do not present them as net profitability.
"""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Offline-safe system font stack (no external font CDN request).
FONT_STACK = "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"


# Executive Dark/Light Palette Colors
PALETTE = {
    "primary": "#3B82F6",       # Vibrant Blue
    "primary_light": "#60A5FA",
    "secondary": "#10B981",     # Emerald Green
    "accent": "#F59E0B",        # Amber Gold
    "danger": "#EF4444",        # Crimson Red
    "purple": "#8B5CF6",        # Amethyst Purple
    "dark_bg": "#0B0F19",       # Deep Institutional Navy/Black
    "dark_paper": "#111827",
    "dark_grid": "#1F2937",
    "dark_text": "#F9FAFB",
    "light_bg": "#F9FAFB",
    "light_paper": "#FFFFFF",
    "light_grid": "#E5E7EB",
    "light_text": "#111827",
}


def apply_corporate_theme(fig: go.Figure, dark_mode: bool = True) -> go.Figure:
    """Applies institutional executive styling to any Plotly figure."""
    bg_color = PALETTE["dark_bg"] if dark_mode else PALETTE["light_bg"]
    paper_color = PALETTE["dark_paper"] if dark_mode else PALETTE["light_paper"]
    grid_color = PALETTE["dark_grid"] if dark_mode else PALETTE["light_grid"]
    text_color = PALETTE["dark_text"] if dark_mode else PALETTE["light_text"]

    # Title and axis fonts are set explicitly: a `title.font` created upstream
    # (for size/weight) does not inherit `layout.font.color`, which silently
    # leaves near-invisible titles when the theme flips.
    fig.update_layout(
        plot_bgcolor=paper_color,
        paper_bgcolor=paper_color,
        font=dict(family=FONT_STACK, color=text_color, size=13),
        title_font_color=text_color,
        legend_font_color=text_color,
        margin=dict(l=35, r=25, t=55, b=75),
        hoverlabel=dict(
            bgcolor=bg_color,
            font_size=13,
            font_family=FONT_STACK,
            bordercolor=grid_color,
        ),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.22,
            xanchor="center",
            x=0.5,
            bgcolor="rgba(0,0,0,0)",
        ),
    )

    axis_style = dict(
        showgrid=True,
        gridcolor=grid_color,
        zerolinecolor=grid_color,
        showline=True,
        linecolor=grid_color,
        title_font_color=text_color,
        tickfont_color=text_color,
    )
    fig.update_xaxes(**axis_style)
    fig.update_yaxes(**axis_style)
    return fig


def create_revenue_yoy_chart(
    yoy_df: pd.DataFrame,
    lang: str = "es",
    dark_mode: bool = True,
    current_year: int = 2025,
) -> go.Figure:
    """Creates a comparison line chart for YoY Revenue Growth (Level 2 Trend Analysis).

    Series labels are derived from `current_year` so they can never contradict the
    year selected in the UI.
    """
    prev_year = current_year - 1
    labels = {
        "es": {
            "title": f"Evolución de Ingresos y Crecimiento Interanual ({prev_year} vs {current_year})",
            "prev": f"{prev_year} (Año Anterior)",
            "curr": f"{current_year} (Año Seleccionado)",
            "yoy": "% Crecimiento YoY",
            "xaxis": "Mes",
            "yaxis": "Ingresos ($ USD)",
        },
        "en": {
            "title": f"Revenue Trajectory & YoY Growth Rate ({prev_year} vs {current_year})",
            "prev": f"{prev_year} (Prior Year)",
            "curr": f"{current_year} (Selected Year)",
            "yoy": "YoY Growth %",
            "xaxis": "Month",
            "yaxis": "Revenue ($ USD)",
        },
    }[lang]

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Previous Year Area
    fig.add_trace(
        go.Scatter(
            x=yoy_df["month_name"],
            y=yoy_df["revenue_prev"],
            name=labels["prev"],
            mode="lines",
            line=dict(color="#64748B", width=2, dash="dot"),
            fill="tozeroy",
            fillcolor="rgba(100, 116, 139, 0.1)",
        ),
        secondary_y=False,
    )

    # Current Year Area
    fig.add_trace(
        go.Scatter(
            x=yoy_df["month_name"],
            y=yoy_df["revenue_curr"],
            name=labels["curr"],
            mode="lines+markers",
            line=dict(color=PALETTE["primary"], width=3),
            marker=dict(size=7, color=PALETTE["primary"]),
            fill="tozeroy",
            fillcolor="rgba(59, 130, 246, 0.18)",
        ),
        secondary_y=False,
    )

    # YoY Growth Rate %
    fig.add_trace(
        go.Scatter(
            x=yoy_df["month_name"],
            y=yoy_df["yoy_growth_pct"],
            name=labels["yoy"],
            mode="lines+markers",
            line=dict(color=PALETTE["accent"], width=2),
            marker=dict(size=6, color=PALETTE["accent"]),
        ),
        secondary_y=True,
    )

    fig.update_layout(title=dict(text=labels["title"], font=dict(size=14, weight="bold")))
    fig.update_xaxes(title_text=labels["xaxis"], tickangle=0)
    fig.update_yaxes(title_text=labels["yaxis"], secondary_y=False)
    fig.update_yaxes(title_text=labels["yoy"], secondary_y=True, showgrid=False)

    return apply_corporate_theme(fig, dark_mode=dark_mode)


def create_profit_margin_chart(margin_df: pd.DataFrame, lang: str = "es", dark_mode: bool = True) -> go.Figure:
    """Creates a horizontal bar chart showing Category Profit Margin % vs Revenue."""
    labels = {
        "es": {
            "title": "Ingresos y Margen Bruto por Categoría (%)",
            "revenue": "Ingreso Total ($)",
            "margin": "Margen Bruto (%)",
            "xaxis": "Ingresos ($ USD)",
        },
        "en": {
            "title": "Revenue & Gross Margin by Category (%)",
            "revenue": "Total Revenue ($)",
            "margin": "Gross Margin (%)",
            "xaxis": "Revenue ($ USD)",
        },
    }[lang]

    category_col = "category" if "category" in margin_df.columns else margin_df.columns[0]
    df_sorted = margin_df.sort_values("revenue", ascending=True)

    colors = [
        PALETTE["purple"] if m >= 70 else PALETTE["secondary"] if m >= 40 else PALETTE["primary"]
        for m in df_sorted["gross_margin_pct"]
    ]

    fig = go.Figure(
        go.Bar(
            y=df_sorted[category_col],
            x=df_sorted["revenue"],
            orientation="h",
            marker=dict(color=colors, opacity=0.9),
            text=[f"{r:,.0f} USD ({m:.1f}%)" for r, m in zip(df_sorted["revenue"], df_sorted["gross_margin_pct"])],
            # "auto" pushes the label outside when a bar is too short to hold it;
            # "inside" squeezes and clips it on low-revenue categories.
            textposition="auto",
            insidetextanchor="middle",
            cliponaxis=False,
        )
    )

    fig.update_layout(
        title=dict(text=labels["title"], font=dict(size=14, weight="bold")),
        xaxis=dict(title=labels["xaxis"]),
        showlegend=False,
    )

    return apply_corporate_theme(fig, dark_mode=dark_mode)


def create_pareto_lorenz_chart(
    pareto_df: pd.DataFrame,
    top_20_share: float,
    lang: str = "es",
    dark_mode: bool = True,
) -> go.Figure:
    """Creates an authentic Pareto 80/20 Lorenz Curve chart."""
    labels = {
        "es": {
            "title": f"Análisis Pareto 80/20: Top 20% de Clientes Genera {top_20_share:.1f}% de Ingresos",
            "cum_share": "% Acumulado de Ingresos",
            "equality": "Línea de Igualdad Teórica",
            "top20_box": f"Top 20% Clientes = {top_20_share:.1f}% Revenue",
            "xaxis": "% de Clientes (Ordenados por Mayor Gasto)",
            "yaxis": "% Acumulado del Ingreso Total",
        },
        "en": {
            "title": f"Pareto 80/20 Analysis: Top 20% Customers Drive {top_20_share:.1f}% Revenue",
            "cum_share": "Cumulative Revenue %",
            "equality": "Theoretical Equality Line",
            "top20_box": f"Top 20% Customers = {top_20_share:.1f}% Revenue",
            "xaxis": "% of Customers (Ranked by Total Spend)",
            "yaxis": "Cumulative Revenue %",
        },
    }[lang]

    fig = go.Figure()

    # Theoretical equality line (0% to 100%)
    fig.add_trace(
        go.Scatter(
            x=[0, 100],
            y=[0, 100],
            name=labels["equality"],
            mode="lines",
            line=dict(color="#64748B", width=2, dash="dash"),
        )
    )

    # Empirical Lorenz Curve
    fig.add_trace(
        go.Scatter(
            x=pareto_df["customer_rank_pct"],
            y=pareto_df["cum_revenue_share_pct"],
            name=labels["cum_share"],
            mode="lines",
            line=dict(color=PALETTE["accent"], width=3.5),
            fill="tozeroy",
            fillcolor="rgba(245, 158, 11, 0.12)",
        )
    )

    # Vertical line at 20% customer rank
    fig.add_shape(
        type="line",
        x0=20,
        x1=20,
        y0=0,
        y1=top_20_share,
        line=dict(color=PALETTE["secondary"], width=2, dash="dot"),
    )
    # Horizontal line at top_20_share
    fig.add_shape(
        type="line",
        x0=0,
        x1=20,
        y0=top_20_share,
        y1=top_20_share,
        line=dict(color=PALETTE["secondary"], width=2, dash="dot"),
    )

    # Annotation box for 80/20 highlight
    fig.add_annotation(
        x=20,
        y=top_20_share,
        text=labels["top20_box"],
        showarrow=True,
        arrowhead=2,
        ax=45,
        ay=35,
        font=dict(size=12, color=PALETTE["secondary"], weight="bold"),
        bgcolor="rgba(16, 185, 129, 0.15)",
        bordercolor=PALETTE["secondary"],
        borderwidth=1.5,
        borderpad=6,
    )

    fig.update_layout(
        title=dict(text=labels["title"], font=dict(size=14, weight="bold")),
        xaxis=dict(title=labels["xaxis"], range=[0, 100]),
        yaxis=dict(title=labels["yaxis"], range=[0, 105]),
    )

    return apply_corporate_theme(fig, dark_mode=dark_mode)


def create_regional_performance_chart(region_df: pd.DataFrame, lang: str = "es", dark_mode: bool = True) -> go.Figure:
    """Creates a bar chart comparing Revenue and Profit across geographical regions."""
    labels = {
        "es": {
            "title": "Ingresos y Beneficio Bruto por Región",
            "revenue": "Ingresos USD ($)",
            "profit": "Beneficio Bruto ($)",
            "xaxis": "Región",
            "yaxis": "USD ($)",
        },
        "en": {
            "title": "Revenue & Gross Profit by Region",
            "revenue": "Revenue USD ($)",
            "profit": "Gross Profit ($)",
            "xaxis": "Region",
            "yaxis": "USD ($)",
        },
    }[lang]

    fig = go.Figure()

    region_col = "region_name" if "region_name" in region_df.columns else region_df.columns[0]

    fig.add_trace(
        go.Bar(
            name=labels["revenue"],
            x=region_df[region_col],
            y=region_df["revenue"],
            marker_color=PALETTE["primary"],
        )
    )

    fig.add_trace(
        go.Bar(
            name=labels["profit"],
            x=region_df[region_col],
            y=region_df["gross_profit"],
            marker_color=PALETTE["secondary"],
        )
    )

    fig.update_layout(
        title=dict(text=labels["title"], font=dict(size=14, weight="bold")),
        barmode="group",
        xaxis=dict(title=labels["xaxis"]),
        yaxis=dict(title=labels["yaxis"]),
    )

    return apply_corporate_theme(fig, dark_mode=dark_mode)
