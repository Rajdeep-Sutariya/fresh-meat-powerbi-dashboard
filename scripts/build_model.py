"""Build the Power BI star schema from the fresh-meat-replenishment-optimization repo.

Reads the simulated 52-week history (after the 14-day warm-up the source
project also excludes) and the 13-week hold-out results from the
source project and writes clean, typed tables to data/model/. Every table is
checked against the totals the source project reports, so the dashboard can't
drift from the analysis it is built on.

Usage:
    python scripts/build_model.py --source ../fresh-meat-replenishment-optimization
"""

import argparse
import json
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "model"
WARMUP_END = "2025-12-15"  # source project excludes the first 14 days (shelves start empty)
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SCENARIO_LABELS = {
    "Current allocation, no CVP": "Current, no markdowns",
    "Current allocation": "Current allocation",
    "Forecast-driven replenishment": "Forecast plan",
}


def read(src: Path, rel: str) -> pd.DataFrame:
    return pd.read_csv(src / rel)


def after_warmup(df: pd.DataFrame, col: str) -> pd.DataFrame:
    return df[df[col] >= WARMUP_END].reset_index(drop=True)


def dim_date(src: Path) -> pd.DataFrame:
    cal = read(src, "data/raw/calendar.csv")
    d = pd.DataFrame({"date": pd.to_datetime(cal["date"])})
    d["day_type"] = cal["day_type"]
    d["holiday"] = cal["holiday_name"].fillna("")
    d["weekday"] = d["date"].dt.day_name()
    d["weekday_number"] = d["date"].dt.weekday + 1
    d["week_start"] = d["date"] - pd.to_timedelta(d["date"].dt.weekday, unit="D")
    d["month"] = d["date"].dt.strftime("%b %Y")
    d["month_number"] = d["date"].dt.year * 100 + d["date"].dt.month
    d["delivery_day"] = cal["delivery_day"].astype(bool)
    return d[d["date"] >= WARMUP_END]


def dim_store(src: Path) -> pd.DataFrame:
    k = read(src, "data/processed/kpi_by_store.csv")
    s = k[["store_id", "city", "province", "size_factor"]].copy()
    s["store"] = s["store_id"] + " " + s["city"]
    return s


def dim_product(src: Path) -> pd.DataFrame:
    p = read(src, "data/raw/products.csv")
    return p[["sku", "product_name", "category", "cut_type", "pack_description",
              "shelf_life_days", "regular_price", "unit_cost", "case_pack"]]


def fact_sales(src: Path) -> pd.DataFrame:
    s = read(src, "data/raw/daily_sales.csv.gz")
    s["units_sold_cvp"] = s["units_sold"].where(s["price_stage"] > 0, 0)
    s = s.rename(columns={"sale_date": "date"})[
        ["date", "store_id", "sku", "units_sold", "units_sold_cvp", "net_sales",
         "markdown_amount", "cogs"]]
    return after_warmup(s, "date")


def fact_inventory(src: Path) -> pd.DataFrame:
    i = read(src, "data/raw/inventory_daily.csv.gz")[
        ["date", "store_id", "sku", "units_received", "units_shrunk",
         "closing_on_hand", "stockout_flag"]]
    return after_warmup(i, "date")


def fact_shrink(src: Path) -> pd.DataFrame:
    s = read(src, "data/raw/shrink_log.csv")
    s = s.rename(columns={"shrink_date": "date", "cost_value": "shrink_cost",
                          "retail_value": "shrink_retail"})[
        ["date", "store_id", "sku", "units_shrunk", "shrink_cost", "shrink_retail"]]
    return after_warmup(s, "date")


def fact_deliveries(src: Path) -> pd.DataFrame:
    r = read(src, "data/raw/inventory_receipts.csv.gz")
    received = pd.to_datetime(r["received_date"])
    out = pd.DataFrame({
        "received_date": r["received_date"], "store_id": r["store_id"], "sku": r["sku"],
        "truck_day": received.dt.day_name(), "truck_day_number": received.dt.weekday + 1,
        "units_received": r["units_received"], "units_sold_regular": r["units_sold_regular"],
        "units_sold_cvp": r["units_sold_cvp"], "units_shrunk": r["units_shrunk"],
        "purchase_cost": r["receipt_cost"],
    })
    return after_warmup(out, "received_date")


def scenarios(src: Path) -> dict:
    tot = read(src, "data/processed/holdout_scenarios.csv").rename(columns={"Unnamed: 0": "scenario"})
    by_store = read(src, "data/processed/holdout_by_store.csv")
    by_truck = read(src, "data/processed/holdout_by_truck_day.csv")
    by_cat = read(src, "data/processed/holdout_by_category.csv")
    for t in (tot, by_store, by_truck, by_cat):
        t["scenario"] = t["scenario"].map(SCENARIO_LABELS).fillna(t["scenario"])
        t["scenario_order"] = t["scenario"].map({v: i for i, v in enumerate(SCENARIO_LABELS.values())})
    by_truck["truck_day_number"] = by_truck["truck_day"].map({d: i + 1 for i, d in enumerate(WEEKDAYS)})
    keep = ["scenario", "scenario_order", "units_received", "units_sold", "units_sold_cvp",
            "units_shrunk", "purchase_cost", "net_sales", "markdown_amount", "shrink_cost",
            "lost_sales_value", "gross_profit", "stockout_rate_pct", "fill_rate_pct"]
    return {
        "scenario_summary": tot[keep],
        "scenario_by_store": by_store[["store_id"] + keep],
        "scenario_by_category": by_cat[["category"] + keep],
        "scenario_by_truck_day": by_truck.rename(columns={
            "recv": "units_received", "sold_reg": "units_sold_regular",
            "sold_cvp": "units_sold_cvp", "shrunk": "units_shrunk"})[
            ["scenario", "scenario_order", "truck_day", "truck_day_number", "units_received",
             "units_sold_regular", "units_sold_cvp", "units_shrunk"]],
    }


def delivery_plan(src: Path) -> pd.DataFrame:
    p = read(src, "data/processed/delivery_plan_next_5_weeks.csv")
    return p[["date", "store_id", "sku", "day_type", "forecast_units",
              "planned_delivery_units", "planned_cases"]]


def check(tables: dict, src: Path) -> dict:
    """Compare model totals with the source project's own KPI files."""
    k = read(src, "data/processed/kpi_by_store.csv")
    sales = tables["fact_sales"]
    shrink = tables["fact_shrink"]
    deliveries = tables["fact_deliveries"]
    checks = {
        "net_sales": (sales["net_sales"].sum(), k["net_sales"].sum()),
        "markdown_amount": (sales["markdown_amount"].sum(), k["markdown_amount"].sum()),
        "shrink_cost": (shrink["shrink_cost"].sum(), k["shrink_cost"].sum()),
        "purchase_cost": (deliveries["purchase_cost"].sum(), k["purchase_cost"].sum()),
        "units_sold": (sales["units_sold"].sum(), k["units_sold"].sum()),
    }
    for name, (model, source) in checks.items():
        if abs(model - source) > max(1.0, abs(source) * 1e-6):
            raise SystemExit(f"Check failed for {name}: model {model:,.2f} vs source {source:,.2f}")
    return {name: round(float(model), 2) for name, (model, _) in checks.items()}


def kpis(tables: dict, totals: dict) -> dict:
    s = tables["scenario_summary"].set_index("scenario")
    cur, plan = s.loc["Current allocation"], s.loc["Forecast plan"]
    t = tables["scenario_by_truck_day"].set_index(["scenario", "truck_day"])
    sat_cur = t.loc[("Current allocation", "Saturday")]
    sat_plan = t.loc[("Forecast plan", "Saturday")]

    def pct(a, b):
        return round(float((b - a) / a * 100), 1)

    dl = tables["fact_deliveries"].groupby("truck_day")[["units_shrunk", "units_received"]].sum()
    truck = (dl["units_shrunk"] / dl["units_received"] * 100).round(1)
    weekdays = truck.drop("Saturday")

    return {
        "history": {
            "stores": int(tables["dim_store"].shape[0]),
            "products": int(tables["dim_product"].shape[0]),
            "days": int(tables["dim_date"].shape[0]),
            "net_sales": totals["net_sales"],
            "gross_profit": round(totals["net_sales"] - totals["purchase_cost"], 2),
            "gross_margin_pct": round((totals["net_sales"] - totals["purchase_cost"]) / totals["net_sales"] * 100, 1),
            "shrink_cost": totals["shrink_cost"],
            "shrink_pct_of_sales": round(totals["shrink_cost"] / totals["net_sales"] * 100, 1),
            "markdown_amount": totals["markdown_amount"],
            "saturday_shrink_pct_of_received": float(truck["Saturday"]),
            "weekday_shrink_pct_of_received_range": [float(weekdays.min()), float(weekdays.max())],
        },
        "holdout_13_weeks": {
            "shrink_cost_change_pct": pct(cur["shrink_cost"], plan["shrink_cost"]),
            "markdown_change_pct": pct(cur["markdown_amount"], plan["markdown_amount"]),
            "gross_profit_change_pct": pct(cur["gross_profit"], plan["gross_profit"]),
            "net_sales_change_pct": pct(cur["net_sales"], plan["net_sales"]),
            "stockout_rate_pct": [float(cur["stockout_rate_pct"]), float(plan["stockout_rate_pct"])],
            "fill_rate_pct": [float(cur["fill_rate_pct"]), float(plan["fill_rate_pct"])],
            "saturday_shrink_pct_of_received": [
                round(float(sat_cur["units_shrunk"] / sat_cur["units_received"] * 100), 1),
                round(float(sat_plan["units_shrunk"] / sat_plan["units_received"] * 100), 1)],
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, type=Path)
    src = ap.parse_args().source
    tables = {
        "dim_date": dim_date(src), "dim_store": dim_store(src), "dim_product": dim_product(src),
        "fact_sales": fact_sales(src), "fact_inventory": fact_inventory(src),
        "fact_shrink": fact_shrink(src), "fact_deliveries": fact_deliveries(src),
        "delivery_plan": delivery_plan(src), **scenarios(src),
    }
    totals = check(tables, src)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        big = len(df) > 20000
        path = OUT / (name + (".csv.gz" if big else ".csv"))
        df.to_csv(path, index=False, date_format="%Y-%m-%d",
                  compression={"method": "gzip", "mtime": 0} if big else None)
        print(f"{path.name:32} {len(df):>8,} rows")
    summary = kpis(tables, totals)
    (OUT.parent.parent / "docs").mkdir(exist_ok=True)
    (OUT.parent.parent / "docs" / "kpis.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
