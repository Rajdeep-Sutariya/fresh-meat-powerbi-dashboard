"""Build the data file behind the live web dashboard (docs/data.json).

Aggregates the same data/model tables the Power BI report uses to the smallest
grain the page needs, so the browser can filter by store, category and period.
Money is stored as whole cents and the totals are checked against docs/kpis.json,
so the web page can't drift from the report.

Arrays are dense: each value's position gives its week, store and product, in
the order of the "weeks", "stores" and "products" lists.

Usage:
    python scripts/build_site.py
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
M = ROOT / "data" / "model"
DOCS = ROOT / "docs"
TRUCK_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
DAY_TYPES = ["Weekday", "Weekend", "Long weekend"]


def dense(df: pd.DataFrame, keys: dict, values: dict) -> dict:
    """Sum values over every combination of keys; missing combinations become 0.

    values maps output name -> (column, scale), e.g. ("net_sales", 100) for cents.
    """
    index = pd.MultiIndex.from_product(keys.values(), names=keys.keys())
    g = df.groupby(list(keys))[[c for c, _ in values.values()]].sum()
    unknown = g.index.difference(index)
    if len(unknown):
        raise SystemExit(f"Unexpected keys in the model tables: {list(unknown[:3])}")
    g = g.reindex(index, fill_value=0)
    return {out: (g[col] * scale).round().astype(int).tolist() for out, (col, scale) in values.items()}


def check(name: str, got: float, expected: float, tolerance: float) -> None:
    if abs(got - expected) > tolerance:
        raise SystemExit(f"Check failed for {name}: site {got:,.2f} vs kpis.json {expected:,.2f}")


def main() -> None:
    t = {p.name.split(".")[0]: pd.read_csv(p, keep_default_na=False) for p in M.glob("*.csv*")}
    kpis = json.loads((DOCS / "kpis.json").read_text())
    dates, stores, products = t["dim_date"], t["dim_store"], t["dim_product"]
    weeks = sorted(dates["week_start"].unique())
    store_ids, skus = stores["store_id"].tolist(), products["sku"].tolist()
    sales_by_cat = t["fact_sales"].merge(products, on="sku").groupby("category")["net_sales"].sum()
    categories = sales_by_cat.sort_values(ascending=False).index.tolist()

    cal = dates[["date", "week_start", "day_type"]]
    cat = products[["sku", "category"]]
    sales = t["fact_sales"].merge(cal, on="date").merge(cat, on="sku")
    shrink = t["fact_shrink"].merge(cal, on="date")
    lots = t["fact_deliveries"].merge(cal, left_on="received_date", right_on="date").merge(cat, on="sku")

    by_sku = {"week_start": weeks, "store_id": store_ids, "sku": skus}
    by_cat = {"week_start": weeks, "store_id": store_ids, "category": categories}
    items = {
        **dense(sales, by_sku, {"sales": ("net_sales", 100), "markdown": ("markdown_amount", 100),
                                "units": ("units_sold", 1), "clearance": ("units_sold_cvp", 1)}),
        **dense(shrink, by_sku, {"shrink": ("shrink_cost", 100)}),
        **dense(lots, by_sku, {"purchases": ("purchase_cost", 100)}),
    }
    trucks = dense(lots, {**by_cat, "truck_day": TRUCK_DAYS},
                   {"received": ("units_received", 1), "shrunk": ("units_shrunk", 1),
                    "clearance": ("units_sold_cvp", 1)})
    day_units = dense(sales, {**by_cat, "day_type": DAY_TYPES}, {"units": ("units_sold", 1)})["units"]
    # Days with sales only, like the report's DISTINCTCOUNT, so closed holidays don't lower the average.
    trading = cal[cal["date"].isin(sales["date"])]
    day_counts = dense(trading.assign(n=1), {"week_start": weeks, "day_type": DAY_TYPES}, {"n": ("n", 1)})["n"]

    plan = t["delivery_plan"]
    plan_dates = sorted(plan["date"].unique())
    order = dense(plan, {"date": plan_dates, "store_id": store_ids, "sku": skus},
                  {"forecast": ("forecast_units", 100), "units": ("planned_delivery_units", 1),
                   "cases": ("planned_cases", 1)})

    h = kpis["history"]
    check("net_sales", sum(items["sales"]) / 100, h["net_sales"], 1)
    check("markdown_amount", sum(items["markdown"]) / 100, h["markdown_amount"], 1)
    check("shrink_cost", sum(items["shrink"]) / 100, h["shrink_cost"], 1)
    check("gross_profit", (sum(items["sales"]) - sum(items["purchases"])) / 100, h["gross_profit"], 1)
    check("units_sold", sum(day_units), int(t["fact_sales"]["units_sold"].sum()), 0)
    sat = slice(TRUCK_DAYS.index("Saturday"), None, len(TRUCK_DAYS))
    check("saturday_shrink", 100 * sum(trucks["shrunk"][sat]) / sum(trucks["received"][sat]),
          h["saturday_shrink_pct_of_received"], 0.051)
    check("planned_cases", sum(order["cases"]), int(plan["planned_cases"].sum()), 0)

    scenario_cols = ["scenario", "shrink_cost", "markdown_amount", "gross_profit", "net_sales",
                     "stockout_rate_pct"]
    site = {
        "kpis": kpis,
        "last_date": dates["date"].max(),
        "weeks": weeks,
        "stores": stores["store"].tolist(),
        "categories": categories,
        "products": [
            {"name": p.product_name, "pack": p.pack_description, "category": categories.index(p.category),
             "life": p.shelf_life_days} for p in products.itertuples()],
        "truck_days": TRUCK_DAYS,
        "day_types": DAY_TYPES,
        "items": items,
        "trucks": trucks,
        "day_units": day_units,
        "day_counts": day_counts,
        "plan": {"dates": plan_dates, **order},
        "scenarios": {
            "summary": t["scenario_summary"].sort_values("scenario_order")[scenario_cols].to_dict("records"),
            "by_store": t["scenario_by_store"].merge(stores[["store_id", "store"]], on="store_id")[
                ["store", *scenario_cols]].to_dict("records"),
            "by_truck_day": t["scenario_by_truck_day"][
                ["scenario", "truck_day", "units_received", "units_shrunk"]].to_dict("records"),
        },
    }
    out = DOCS / "data.json"
    out.write_text(json.dumps(site, separators=(",", ":")) + "\n")
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB), totals match kpis.json")


if __name__ == "__main__":
    main()
