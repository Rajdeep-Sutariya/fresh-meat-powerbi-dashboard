"""Render PNG previews of the four dashboard pages for the README.

The numbers come from the same data/model tables and the same measure logic as
the Power BI report, so a reader can see the story without installing Power BI.
They are previews, not screenshots of Power BI.

Usage:
    python scripts/render_previews.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from matplotlib.ticker import FuncFormatter, PercentFormatter  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
M = ROOT / "data" / "model"
IMG = ROOT / "docs" / "img"
NAVY, TEAL, CORAL, GREY, GOLD = "#1B2A41", "#0F8B8D", "#E4572E", "#8D99AE", "#F2A541"
BG, CARD, MUTED = "#F3F5F8", "#FFFFFF", "#5C6B7E"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#D5DAE1",
                     "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold",
                     "axes.titlesize": 10.5, "axes.titlecolor": NAVY, "axes.titlelocation": "left"})

money = FuncFormatter(lambda v, _: f"${v / 1e6:.1f}M" if abs(v) >= 1e6 else f"${v / 1e3:.0f}K")


def load():
    t = {p.name.split(".")[0]: pd.read_csv(p) for p in M.glob("*.csv*")}
    for name in ("fact_sales", "fact_shrink", "fact_deliveries", "dim_date"):
        col = "received_date" if name == "fact_deliveries" else "date"
        t[name][col] = pd.to_datetime(t[name][col])
    t["dim_date"]["week_start"] = pd.to_datetime(t["dim_date"]["week_start"])
    t["delivery_plan"]["date"] = pd.to_datetime(t["delivery_plan"]["date"])
    return t


def page(title, subtitle):
    fig = plt.figure(figsize=(12.8, 7.2), dpi=150, facecolor=BG)
    hdr = fig.add_axes([0, 0.883, 1, 0.117])
    hdr.set_facecolor(NAVY)
    hdr.set_xticks([]), hdr.set_yticks([])
    for s in hdr.spines.values():
        s.set_visible(False)
    hdr.text(0.019, 0.62, title, color="white", fontsize=17, fontweight="bold", va="center")
    hdr.text(0.019, 0.24, subtitle, color="#C9D3E0", fontsize=10, va="center")
    fig.text(0.985, 0.012, "Preview rendered with Python from the Power BI model tables",
             ha="right", color=MUTED, fontsize=7)
    return fig


def box(fig, x, y, w, h):
    """Card background in pixel coordinates of a 1280x720 page (origin top-left)."""
    fx, fy, fw, fh = x / 1280, 1 - (y + h) / 720, w / 1280, h / 720
    fig.patches.append(FancyBboxPatch((fx, fy), fw, fh, boxstyle="round,pad=0,rounding_size=0.008",
                                      transform=fig.transFigure, facecolor=CARD, edgecolor="#E1E5EB",
                                      zorder=-1))
    return fx, fy, fw, fh


def chart(fig, x, y, w, h, title, right=0.04):
    fx, fy, fw, fh = box(fig, x, y, w, h)
    ax = fig.add_axes([fx + fw * 0.08, fy + fh * 0.14, fw * (0.92 - right), fh * 0.70])
    ax.set_facecolor(CARD)
    fig.text(fx + 0.008, fy + fh - 0.035, title, color=NAVY, fontsize=10.5, fontweight="bold")
    return ax


def kpis(fig, y, items, h=110):
    fx, fy, fw, fh = box(fig, 24, y, 1232, h)
    n = len(items)
    for i, (label, value, note) in enumerate(items):
        cx = fx + fw * (i + 0.5) / n
        fig.text(cx, fy + fh * 0.58, value, ha="center", va="center", fontsize=21, fontweight="bold",
                 color=NAVY)
        fig.text(cx, fy + fh * 0.26, label, ha="center", va="center", fontsize=9.5, color=MUTED)
        if note:
            fig.text(cx, fy + fh * 0.1, note, ha="center", va="center", fontsize=7.5, color=MUTED)


def bar_labels(ax, bars, fmt):
    for b in bars:
        v = b.get_height() if b.get_width() < 1.5 or ax.name != "rectilinear" else b.get_height()
        ax.annotate(fmt(v), (b.get_x() + b.get_width() / 2, v), ha="center", va="bottom", fontsize=8,
                    xytext=(0, 2), textcoords="offset points")


def overview(t, k):
    s, sh, dl = t["fact_sales"], t["fact_shrink"], t["fact_deliveries"]
    h = k["history"]
    fig = page("Fresh Meat Performance: 8 stores, 60 products, 50 weeks",
               "Where the money goes in a grocery meat department. Simulated sales, real Canadian shelf prices.")
    kpis(fig, 100, [("Net Sales", f"${h['net_sales'] / 1e6:.2f}M", ""),
                    ("Gross Profit", f"${h['gross_profit'] / 1e6:.2f}M", ""),
                    ("Gross Margin %", f"{h['gross_margin_pct']}%", ""),
                    ("Shrink Cost", f"${h['shrink_cost'] / 1e3:.0f}K", ""),
                    ("Shrink % of Sales", f"{h['shrink_pct_of_sales']}%", ""),
                    ("Markdown $", f"${h['markdown_amount'] / 1e3:.0f}K", "")])
    d = t["dim_date"][["date", "week_start"]]
    w = s.merge(d, on="date").groupby("week_start").net_sales.sum()
    ws = sh.merge(d, on="date").groupby("week_start").shrink_cost.sum()
    ax = chart(fig, 24, 226, 800, 240, "Weekly net sales and shrink % of sales", right=0.1)
    ax.plot(w.index, w.values, color=NAVY, lw=2, label="Net Sales")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.yaxis.set_major_formatter(money)
    ax2 = ax.twinx()
    ax2.plot(ws.index, (ws / w).values, color=CORAL, lw=1.6, label="Shrink % of Sales")
    ax2.yaxis.set_major_formatter(PercentFormatter(1, 0))
    ax2.spines["right"].set_visible(True)
    ax.legend(handles=ax.lines + ax2.lines, loc="upper left", frameon=False, ncol=2, fontsize=8)
    st = t["dim_store"].set_index("store_id")["store"]
    by_store = (sh.groupby("store_id").shrink_cost.sum() / s.groupby("store_id").net_sales.sum()).rename(st)
    by_store = by_store.sort_values()
    ax = chart(fig, 840, 226, 416, 240, "Shrink % of sales by store")
    ax.set_position([ax.get_position().x0 + 0.045, ax.get_position().y0, ax.get_position().width - 0.06,
                     ax.get_position().height])
    bars = ax.barh(by_store.index, by_store.values, color=CORAL)
    ax.xaxis.set_major_formatter(PercentFormatter(1, 0))
    for b in bars:
        ax.text(b.get_width(), b.get_y() + b.get_height() / 2, f" {b.get_width():.1%}", va="center", fontsize=8)
    p = t["dim_product"][["sku", "category"]]
    cat_sales = s.merge(p, on="sku").groupby("category").net_sales.sum()
    cat_cost = dl.merge(p, on="sku").groupby("category").purchase_cost.sum()
    cat = pd.DataFrame({"Net Sales": cat_sales, "Gross Profit": cat_sales - cat_cost}).sort_values(
        "Net Sales", ascending=False)
    ax = chart(fig, 24, 482, 600, 222, "Net sales and gross profit by category")
    xs = range(len(cat))
    ax.bar([i - 0.2 for i in xs], cat["Net Sales"], 0.4, color=NAVY, label="Net Sales")
    ax.bar([i + 0.2 for i in xs], cat["Gross Profit"], 0.4, color=TEAL, label="Gross Profit")
    ax.set_xticks(list(xs), cat.index)
    ax.yaxis.set_major_formatter(money)
    ax.legend(frameon=False, fontsize=8)
    dt = s.merge(t["dim_date"][["date", "day_type"]], on="date")
    avg = (dt.groupby("day_type").units_sold.sum()
           / (dt.groupby("day_type").date.nunique() * dt.store_id.nunique())).sort_values(ascending=False)
    ax = chart(fig, 640, 482, 616, 222, "Average packs sold per store per day, by day type")
    bars = ax.bar(avg.index, avg.values, color=GOLD, width=0.55)
    bar_labels(ax, bars, lambda v: f"{v:,.0f}")
    return fig


def waste(t, k):
    dl, sh, s = t["fact_deliveries"], t["fact_shrink"], t["fact_sales"]
    h = k["history"]
    lo, hi = h["weekday_shrink_pct_of_received_range"]
    fig = page("Where the waste comes from",
               f"One truck day drives most of the shrink: {h['saturday_shrink_pct_of_received']}% of "
               f"Saturday-delivered packs are thrown out, against {lo}-{hi}% on other days.")
    g = dl.groupby("truck_day")[["units_received", "units_shrunk", "units_sold_cvp"]].sum().reindex(DAYS).dropna()
    ax = chart(fig, 24, 100, 616, 290, "Share of delivered packs written off, by truck day")
    bars = ax.bar(g.index.str[:3], g.units_shrunk / g.units_received,
                  color=[CORAL if d == "Saturday" else "#F1A58D" for d in g.index], width=0.6)
    ax.yaxis.set_major_formatter(PercentFormatter(1, 0))
    bar_labels(ax, bars, lambda v: f"{v:.1%}")
    ax = chart(fig, 656, 100, 600, 290, "Share of delivered packs sold at clearance (CVP) price")
    bars = ax.bar(g.index.str[:3], g.units_sold_cvp / g.units_received, color=GOLD, width=0.6)
    ax.yaxis.set_major_formatter(PercentFormatter(1, 0))
    bar_labels(ax, bars, lambda v: f"{v:.1%}")
    p = t["dim_product"].set_index("sku")
    top = pd.DataFrame({"shrink": sh.groupby("sku").shrink_cost.sum(), "sales": s.groupby("sku").net_sales.sum(),
                        "cvp": s.groupby("sku").units_sold_cvp.sum() / s.groupby("sku").units_sold.sum()})
    top = top.join(p[["product_name", "category", "shelf_life_days"]]).sort_values("shrink", ascending=False).head(8)
    fx, fy, fw, fh = box(fig, 24, 406, 800, 298)
    fig.text(fx + 0.008, fy + fh - 0.035, "Products ranked by shrink cost (top 8)", color=NAVY, fontsize=10.5,
             fontweight="bold")
    cols = ["Product", "Category", "Shelf life", "Shrink Cost", "Shrink %", "CVP %"]
    xs = [0.012, 0.47, 0.565, 0.665, 0.775, 0.885]
    y0 = fy + fh - 0.085
    fig.patches.append(FancyBboxPatch((fx + 0.004, y0 - 0.012), fw - 0.008, 0.036, boxstyle="square,pad=0",
                                      transform=fig.transFigure, facecolor=NAVY, edgecolor="none"))
    for c, x in zip(cols, xs, strict=True):
        fig.text(fx + x * fw, y0 + 0.006, c, color="white", fontsize=8, fontweight="bold", va="center")
    for i, (_, r) in enumerate(top.iterrows()):
        yy = y0 - 0.038 * (i + 1)
        name = r.product_name if len(r.product_name) <= 52 else r.product_name[:50] + "..."
        vals = [name, r.category, f"{r.shelf_life_days} days", f"${r.shrink:,.0f}",
                f"{r.shrink / r.sales:.1%}", f"{r.cvp:.1%}"]
        for v, x in zip(vals, xs, strict=True):
            fig.text(fx + x * fw, yy, v, color=NAVY, fontsize=8, va="center")
    cat = sh.merge(t["dim_product"][["sku", "category"]], on="sku").groupby("category").shrink_cost.sum().sort_values()
    ax = chart(fig, 840, 406, 416, 298, "Shrink cost by category")
    bars = ax.barh(cat.index, cat.values, color=CORAL)
    ax.xaxis.set_major_formatter(money)
    for b in bars:
        ax.text(b.get_width(), b.get_y() + b.get_height() / 2, f" ${b.get_width() / 1e3:.0f}K", va="center",
                fontsize=8)
    return fig


def plan(t, k):
    ho = k["holdout_13_weeks"]
    sc = t["scenario_summary"].sort_values("scenario_order").set_index("scenario")
    fig = page("Forecast plan vs current allocation: 13-week hold-out test",
               "Same stores, same weeks, same demand. Only the delivery quantities change.")
    kpis(fig, 100, [("Shrink Change", f"{ho['shrink_cost_change_pct']:+.1f}%", "plan vs current"),
                    ("Markdown Change", f"{ho['markdown_change_pct']:+.1f}%", "plan vs current"),
                    ("Gross Profit Change", f"{ho['gross_profit_change_pct']:+.1f}%", "plan vs current"),
                    ("Net Sales Change", f"{ho['net_sales_change_pct']:+.1f}%", "plan vs current"),
                    ("Current Stockout Rate", f"{ho['stockout_rate_pct'][0]:.1f}%", "store-product-days"),
                    ("Plan Stockout Rate", f"{ho['stockout_rate_pct'][1]:.1f}%", "the trade-off")])
    ax = chart(fig, 24, 226, 600, 270, "Shrink and markdown dollars by scenario")
    xs = range(len(sc))
    b1 = ax.bar([i - 0.2 for i in xs], sc.shrink_cost, 0.4, color=CORAL, label="Shrink Cost")
    b2 = ax.bar([i + 0.2 for i in xs], sc.markdown_amount, 0.4, color=GOLD, label="Markdown $")
    ax.set_xticks(list(xs), sc.index)
    ax.yaxis.set_major_formatter(money)
    ax.legend(frameon=False, fontsize=8)
    bar_labels(ax, list(b1) + list(b2), lambda v: f"${v / 1e3:.0f}K")
    ax = chart(fig, 640, 226, 616, 270, "Gross profit by scenario")
    bars = ax.bar(sc.index, sc.gross_profit, color=[GREY, GREY, TEAL], width=0.55)
    ax.yaxis.set_major_formatter(money)
    bar_labels(ax, bars, lambda v: f"${v / 1e3:.0f}K")
    tr = t["scenario_by_truck_day"]
    tr = tr.assign(pct=tr.units_shrunk / tr.units_received).pivot(index="truck_day", columns="scenario",
                                                                   values="pct").reindex(DAYS).dropna()
    ax = chart(fig, 24, 512, 600, 192, "Packs written off by truck day: current vs plan")
    xs = range(len(tr))
    ax.bar([i - 0.2 for i in xs], tr["Current allocation"], 0.4, color=GREY, label="Current allocation")
    ax.bar([i + 0.2 for i in xs], tr["Forecast plan"], 0.4, color=TEAL, label="Forecast plan")
    ax.set_xticks(list(xs), tr.index.str[:3])
    ax.yaxis.set_major_formatter(PercentFormatter(1, 0))
    ax.legend(frameon=False, fontsize=8)
    bs = t["scenario_by_store"].merge(t["dim_store"][["store_id", "store"]], on="store_id")
    bs = bs[bs.scenario.isin(["Current allocation", "Forecast plan"])].pivot(index="store", columns="scenario",
                                                                             values="gross_profit")
    bs = bs.sort_values("Forecast plan")
    ax = chart(fig, 640, 512, 616, 192, "Gross profit by store: current vs plan")
    ax.set_position([ax.get_position().x0 + 0.05, ax.get_position().y0, ax.get_position().width - 0.05,
                     ax.get_position().height])
    ys = range(len(bs))
    ax.barh([i - 0.2 for i in ys], bs["Current allocation"], 0.4, color=GREY, label="Current allocation")
    ax.barh([i + 0.2 for i in ys], bs["Forecast plan"], 0.4, color=TEAL, label="Forecast plan")
    ax.set_yticks(list(ys), bs.index, fontsize=7.5)
    ax.xaxis.set_major_formatter(money)
    ax.legend(frameon=False, fontsize=7.5, loc="lower right")
    return fig


def next_weeks(t, k):
    dp = t["delivery_plan"]
    fig = page("Delivery plan for the next 5 weeks",
               "What each store should receive, truck by truck, from the day-type demand forecast.")
    kpis(fig, 100, [("Forecast Units", f"{dp.forecast_units.sum():,.0f}", ""),
                    ("Planned Units", f"{dp.planned_delivery_units.sum():,.0f}", ""),
                    ("Planned Cases", f"{dp.planned_cases.sum():,.0f}", "")], h=100)
    daily = dp.groupby("date")[["forecast_units", "planned_delivery_units"]].sum()
    ax = chart(fig, 24, 216, 1232, 250, "Forecast demand vs planned deliveries by day")
    ax.plot(daily.index, daily.forecast_units, color=NAVY, lw=2, label="Forecast Units")
    ax.plot(daily.index, daily.planned_delivery_units, color=TEAL, lw=1.6, label="Planned Units")
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.legend(frameon=False, fontsize=8, loc="upper left", ncol=2)
    m = dp.merge(t["dim_store"][["store_id", "store"]], on="store_id").merge(
        t["dim_product"][["sku", "category"]], on="sku").pivot_table(
        index="store", columns="category", values="planned_cases", aggfunc="sum")
    fx, fy, fw, fh = box(fig, 24, 482, 1232, 222)
    fig.text(fx + 0.008, fy + fh - 0.035, "Cases to order by store and category", color=NAVY, fontsize=10.5,
             fontweight="bold")
    cols = ["Store"] + list(m.columns) + ["Total"]
    xs = [0.01 + i * (0.97 / len(cols)) for i in range(len(cols))]
    y0 = fy + fh - 0.075
    fig.patches.append(FancyBboxPatch((fx + 0.004, y0 - 0.011), fw - 0.008, 0.03, boxstyle="square,pad=0",
                                      transform=fig.transFigure, facecolor=NAVY, edgecolor="none"))
    for c, x in zip(cols, xs, strict=True):
        fig.text(fx + x * fw, y0 + 0.004, c, color="white", fontsize=8.5, fontweight="bold", va="center")
    for i, (store, r) in enumerate(m.iterrows()):
        yy = y0 - 0.026 * (i + 1)
        for v, x in zip([store] + [f"{int(x):,}" for x in r.values] + [f"{int(r.sum()):,}"], xs, strict=True):
            fig.text(fx + x * fw, yy, v, color=NAVY, fontsize=8, va="center")
    return fig


def linkedin_card(t, k):
    """One-image summary for social posts: finding, results and how it is built."""
    h, ho = k["history"], k["holdout_13_weeks"]
    fig = plt.figure(figsize=(12, 10.16), dpi=150, facecolor=BG)
    hdr = fig.add_axes([0, 0.84, 1, 0.16])
    hdr.set_facecolor(NAVY)
    hdr.set_xticks([]), hdr.set_yticks([])
    for sp in hdr.spines.values():
        sp.set_visible(False)
    hdr.text(0.04, 0.64, "One truck was causing most of the meat waste", color="white", fontsize=27,
             fontweight="bold", va="center")
    hdr.text(0.04, 0.27, f"Power BI analysis  \u00b7  {h['stores']} stores  \u00b7  {h['products']} products  "
             f"\u00b7  {h['days'] // 7} weeks of sales", color="#C9D3E0", fontsize=14, va="center")

    def panel(x, y, w, hh):
        fig.patches.append(FancyBboxPatch((x, y), w, hh, boxstyle="round,pad=0,rounding_size=0.012",
                                          transform=fig.transFigure, facecolor=CARD, edgecolor="#E1E5EB",
                                          zorder=-1))

    # Finding: shrink by truck day
    panel(0.04, 0.35, 0.44, 0.46)
    fig.text(0.06, 0.775, "Packs written off, by delivery day", color=NAVY, fontsize=14, fontweight="bold")
    g = t["fact_deliveries"].groupby("truck_day")[["units_shrunk", "units_received"]].sum().reindex(DAYS).dropna()
    pct = g.units_shrunk / g.units_received
    ax = fig.add_axes([0.08, 0.415, 0.38, 0.315])
    bars = ax.bar(pct.index.str[:3], pct.values, width=0.62,
                  color=[CORAL if d == "Saturday" else "#F3B9A6" for d in pct.index])
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="x", labelsize=12, length=0)
    for b, v in zip(bars, pct.values, strict=True):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.004, f"{v:.1%}", ha="center", fontsize=12,
                fontweight="bold" if v > 0.1 else "normal", color=NAVY)
    ax.set_ylim(0, pct.max() * 1.18)
    sat_recv = g.loc["Saturday", "units_received"] / g.units_received.sum()
    sat_waste = g.loc["Saturday", "units_shrunk"] / g.units_shrunk.sum()
    fig.text(0.26, 0.375, f"Saturday truck: {sat_recv:.0%} of packs delivered, {sat_waste:.0%} of packs thrown out",
             ha="center", fontsize=10.5, color=MUTED)

    # Results: 13-week hold-out
    panel(0.52, 0.35, 0.44, 0.46)
    fig.text(0.54, 0.775, "Forecast plan vs current, 13-week test", color=NAVY, fontsize=14, fontweight="bold")
    tiles = [("Shrink", ho["shrink_cost_change_pct"], TEAL), ("Markdowns", ho["markdown_change_pct"], TEAL),
             ("Gross profit", ho["gross_profit_change_pct"], TEAL), ("Sales", ho["net_sales_change_pct"], GREY)]
    for i, (label, v, col) in enumerate(tiles):
        cx, cy = 0.54 + (i % 2) * 0.205, 0.585 - (i // 2) * 0.165
        fig.patches.append(FancyBboxPatch((cx, cy), 0.19, 0.145, boxstyle="round,pad=0,rounding_size=0.01",
                                          transform=fig.transFigure, facecolor="#EEF6F6" if col == TEAL
                                          else "#F1F3F6", edgecolor="none"))
        fig.text(cx + 0.095, cy + 0.085, f"{v:+.1f}%", ha="center", va="center", fontsize=26,
                 fontweight="bold", color=col if col == TEAL else NAVY)
        fig.text(cx + 0.095, cy + 0.03, label, ha="center", va="center", fontsize=12, color=MUTED)
    so = ho["stockout_rate_pct"]
    fig.text(0.74, 0.375, f"Trade-off shown on the report: empty-shelf days {so[0]:.1f}% \u2192 {so[1]:.1f}%",
             ha="center", fontsize=10.5, color=MUTED)

    # How it is built: pipeline diagram
    panel(0.04, 0.085, 0.92, 0.235)
    fig.text(0.06, 0.29, "How it is built", color=NAVY, fontsize=14, fontweight="bold")
    steps = [("Raw data", "sales, deliveries,\nshrink, 13-week test"),
             ("Star schema", "11 tables,\ntotals checked"),
             ("DAX", "31 documented\nmeasures"),
             ("Power BI report", "4 pages for\ndecision-makers")]
    w, gap, x0, y0 = 0.19, 0.04, 0.06, 0.135
    for i, (title, sub) in enumerate(steps):
        x = x0 + i * (w + gap)
        fig.patches.append(FancyBboxPatch((x, y0), w, 0.12, boxstyle="round,pad=0,rounding_size=0.01",
                                          transform=fig.transFigure,
                                          facecolor=NAVY if i == 3 else "#E8EDF3", edgecolor="none"))
        fig.text(x + w / 2, y0 + 0.08, title, ha="center", va="center", fontsize=14, fontweight="bold",
                 color="white" if i == 3 else NAVY)
        fig.text(x + w / 2, y0 + 0.035, sub, ha="center", va="center", fontsize=10.5,
                 color="#C9D3E0" if i == 3 else MUTED, linespacing=1.3)
        if i < 3:
            fig.text(x + w + gap / 2, y0 + 0.06, "\u2192", ha="center", va="center", fontsize=24, color=TEAL)
    fig.text(0.5, 0.105, "Rebuilt and validated by GitHub Actions on every change", ha="center", fontsize=10.5,
             color=TEAL, fontweight="bold")

    fig.text(0.04, 0.04, "Rajdeepkumar Sutariya  \u00b7  Data & Business Analyst", fontsize=12, color=NAVY,
             fontweight="bold")
    fig.text(0.96, 0.04, "Simulated sales, real Canadian shelf prices  \u00b7  github.com/Rajdeep-Sutariya",
             ha="right", fontsize=10.5, color=MUTED)
    return fig


def main() -> None:
    t = load()
    k = json.loads((ROOT / "docs" / "kpis.json").read_text())
    IMG.mkdir(parents=True, exist_ok=True)
    for i, fn in enumerate([overview, waste, plan, next_weeks], start=1):
        fig = fn(t, k)
        path = IMG / f"page{i}-{fn.__name__.replace('_', '-')}.png"
        fig.savefig(path, facecolor=BG)
        plt.close(fig)
        print("wrote", path.relative_to(ROOT))
    fig = linkedin_card(t, k)
    fig.savefig(IMG / "summary-card.png", facecolor=BG)
    plt.close(fig)
    print("wrote", (IMG / "summary-card.png").relative_to(ROOT))


if __name__ == "__main__":
    main()
