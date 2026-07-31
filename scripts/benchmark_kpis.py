"""
scripts/benchmark_kpis.py — Reproducible latency benchmark for the KPI engine.

Every performance figure published in `docs/TESTING_REPORT.md` is produced by this
script. Run it yourself to reproduce them:

    python scripts/benchmark_kpis.py                # human-readable table
    python scripts/benchmark_kpis.py --json         # machine-readable
    python scripts/benchmark_kpis.py --repeats 50   # tighter statistics

Numbers are hardware-dependent. The committed report states the machine they were
measured on; treat them as an order of magnitude, not a guarantee.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402

from src.data_pipeline import generate_enterprise_retail_data, load_star_schema  # noqa: E402
from src.kpi_metrics import (  # noqa: E402
    calculate_kpi_summary,
    calculate_pareto_80_20,
    calculate_profit_margin_by_dimension,
    calculate_yoy_growth_series,
)
from src.visualization_utils import (  # noqa: E402
    create_pareto_lorenz_chart,
    create_profit_margin_chart,
    create_regional_performance_chart,
    create_revenue_yoy_chart,
)


def timeit(fn: Callable[[], object], repeats: int) -> Dict[str, float]:
    """Runs `fn` `repeats` times after one warm-up, returning ms statistics."""
    fn()  # warm-up: exclude import/JIT/first-touch page faults
    samples: List[float] = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000.0)
    samples.sort()
    return {
        "median_ms": round(statistics.median(samples), 2),
        "p95_ms": round(samples[min(len(samples) - 1, int(len(samples) * 0.95))], 2),
        "min_ms": round(samples[0], 2),
        "max_ms": round(samples[-1], 2),
    }


def run(repeats: int, n_orders: int) -> Dict[str, object]:
    schema = load_star_schema()
    year = int((schema.fact_sales["date_key"] // 10000).max())

    yoy_df = calculate_yoy_growth_series(schema, current_year=year)
    margins = calculate_profit_margin_by_dimension(schema, dimension="category")
    regions = calculate_profit_margin_by_dimension(schema, dimension="region_name")
    pareto_df, share = calculate_pareto_80_20(schema, year_filter=year)

    def full_refresh() -> None:
        """What one UI filter change actually costs: all KPIs + all 4 figures."""
        calculate_kpi_summary(schema, current_year=year)
        y = calculate_yoy_growth_series(schema, current_year=year)
        m = calculate_profit_margin_by_dimension(schema, dimension="category")
        r = calculate_profit_margin_by_dimension(schema, dimension="region_name")
        p, s = calculate_pareto_80_20(schema, year_filter=year)
        create_revenue_yoy_chart(y, lang="en", dark_mode=True, current_year=year).to_dict()
        create_profit_margin_chart(m, lang="en", dark_mode=True).to_dict()
        create_pareto_lorenz_chart(p, top_20_share=s, lang="en", dark_mode=True).to_dict()
        create_regional_performance_chart(r, lang="en", dark_mode=True).to_dict()

    benchmarks = {
        "Dataset generation (in-memory, no I/O)": lambda: generate_enterprise_retail_data(n_orders=n_orders, output_path=None),
        "Star schema load from CSV (cold, no cache)": lambda: load_star_schema(),
        "KPI summary (YoY, MoM, gross margin, AOV, Pareto)": lambda: calculate_kpi_summary(schema, current_year=year),
        "Monthly YoY growth series": lambda: calculate_yoy_growth_series(schema, current_year=year),
        "Gross margin by category": lambda: calculate_profit_margin_by_dimension(schema, dimension="category"),
        "Pareto 80/20 Lorenz curve": lambda: calculate_pareto_80_20(schema, year_filter=year),
        "Plotly figure build + serialize (4 charts)": lambda: [
            create_revenue_yoy_chart(yoy_df, lang="en", dark_mode=True, current_year=year).to_dict(),
            create_profit_margin_chart(margins, lang="en", dark_mode=True).to_dict(),
            create_pareto_lorenz_chart(pareto_df, top_20_share=share, lang="en", dark_mode=True).to_dict(),
            create_regional_performance_chart(regions, lang="en", dark_mode=True).to_dict(),
        ],
        "TOTAL interactive refresh (all KPIs + all charts)": full_refresh,
    }

    # System load matters: on a contended machine the median inflates while the
    # minimum stays close to uncontended execution. Recording it lets a reader
    # judge whether the medians below are trustworthy.
    try:
        load1, load5, load15 = os.getloadavg()
    except (OSError, AttributeError):  # pragma: no cover - platform dependent
        load1 = load5 = load15 = float("nan")

    return {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or "n/a",
            "pandas": pd.__version__,
            "cpu_count": os.cpu_count(),
            "load_avg_1m": round(load1, 2),
            "load_avg_5m": round(load5, 2),
            "load_avg_15m": round(load15, 2),
        },
        "fact_rows": int(len(schema.fact_sales)),
        "repeats": repeats,
        "results": {name: timeit(fn, repeats) for name, fn in benchmarks.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=25, help="timed iterations per benchmark (default: 25)")
    parser.add_argument("--n-orders", type=int, default=25000, help="orders for the generation benchmark")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    args = parser.parse_args()

    report = run(repeats=args.repeats, n_orders=args.n_orders)

    if args.json:
        print(json.dumps(report, indent=2))
        return

    env = report["environment"]
    print(f"\nKPI ENGINE BENCHMARK — {report['fact_rows']:,} fact rows, {report['repeats']} repeats")
    print(f"Python {env['python']} | pandas {env['pandas']} | {env['platform']}")
    print(f"CPUs {env['cpu_count']} | load avg {env['load_avg_1m']} / {env['load_avg_5m']} / {env['load_avg_15m']} (1m/5m/15m)")
    if env["load_avg_1m"] > env["cpu_count"] * 0.7:
        print("WARNING: machine is contended — read `min` as the representative figure, not `median`.")
    print()
    print(f"{'Operation':<52}{'median':>10}{'p95':>10}{'min':>10}{'max':>10}")
    print("-" * 92)
    for name, stats in report["results"].items():
        print(f"{name:<52}{stats['median_ms']:>9.2f}m{stats['p95_ms']:>9.2f}m{stats['min_ms']:>9.2f}m{stats['max_ms']:>9.2f}m")
    print()


if __name__ == "__main__":
    main()
