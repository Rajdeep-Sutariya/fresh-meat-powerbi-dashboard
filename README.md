# Fresh Meat Power BI Dashboard

[![Build dashboard](https://github.com/Rajdeep-Sutariya/fresh-meat-powerbi-dashboard/actions/workflows/build.yml/badge.svg)](https://github.com/Rajdeep-Sutariya/fresh-meat-powerbi-dashboard/actions/workflows/build.yml)

**[Open the live dashboard](https://rajdeep-sutariya.github.io/fresh-meat-powerbi-dashboard/)**: filter by store, category and period in your browser. No sign-in or Power BI needed.

A four-page Power BI report that shows a grocery meat manager where money is lost to waste and markdowns, and what a forecast-driven delivery plan changes. Built on my [fresh meat replenishment project](https://github.com/Rajdeep-Sutariya/fresh-meat-replenishment-optimization).

> **Key insights (for non-technical readers)**
> - **The question:** Across 8 stores and 60 fresh meat products, where does the department lose money, and can better delivery quantities fix it?
> - **The answer:** Most waste comes from one delivery: **18.3% of packs from the Saturday truck are thrown out**, against 2.5–3.3% on other days. In a 13-week test, the forecast plan cut **shrink by 42.7%** and **markdowns by 23.0%**, and raised **gross profit by 38.8%** with sales held steady (+0.4%).
> - **The trade-off:** Empty-shelf days rose slightly, from 5.9% to 6.7% of store-product-days. The dashboard shows this next to the gains.
> - **Data:** Simulated sales for 50 weeks (after a 14-day warm-up), with real Canadian shelf prices and pack sizes. No employer data is used.

## The live dashboard

[![Live web dashboard: shrink by week and by store, with store, category and period filters](docs/img/live-dashboard.png)](https://rajdeep-sutariya.github.io/fresh-meat-powerbi-dashboard/)

The web version covers the same four topics as the Power BI report and adds an order list for each store and truck day. It is plain HTML, CSS and JavaScript on GitHub Pages, with no libraries. Its data file is built from the same model tables, and the build stops if the totals differ from the report's.

## The dashboard

**1. Overview:** sales, profit, shrink and markdowns at a glance, by week, store, category and day type.

![Overview page](docs/img/page1-overview.png)

**2. Where waste comes from:** the Saturday truck and the products that cost the most.

![Where waste comes from page](docs/img/page2-waste.png)

**3. Forecast plan vs current allocation:** the 13-week hold-out test, including the stockout trade-off.

![Forecast plan vs current page](docs/img/page3-plan.png)

**4. Next 5 weeks plan:** what each store should order, by day and category.

![Next 5 weeks plan page](docs/img/page4-next-weeks.png)

*These images are rendered with Python from the same model tables and measure logic as the report, so they read without Power BI installed. For an interactive version, use the [live dashboard](https://rajdeep-sutariya.github.io/fresh-meat-powerbi-dashboard/) or open the project in Power BI Desktop.*

## What this shows I can do

| Skill | Where to see it |
|---|---|
| Star-schema data modeling | 3 dimensions (Date, Store, Product), 4 fact tables, 4 scenario tables: [`powerbi/.../definition/tables`](powerbi/FreshMeatDashboard.SemanticModel/definition/tables) |
| DAX | 31 documented measures, including scenario comparisons with `CALCULATE` and `DIVIDE` |
| Power Query (M) | Each table loads straight from this repo, typed and renamed, so the report refreshes with no local files |
| Dashboard design for decision-makers | One headline per page, KPI cards first, waste in coral, the plan in teal |
| Data validation | The build stops if model totals don't match the source project's own figures |
| Web dashboard | Interactive page with filters, tooltips and table views in plain JavaScript: [`docs/app.js`](docs/app.js) |
| Automation and CI | One GitHub Actions run rebuilds the data, the Power BI project and the previews, lints the code and validates every report file against Microsoft's schemas |

## How it's built

```
fresh-meat-replenishment-optimization (source repo)
        │  raw sales, inventory, deliveries, shrink + 13-week hold-out results
        ▼
scripts/build_model.py      → data/model/*.csv   star schema, totals checked against the source
scripts/generate_pbip.py    → powerbi/           Power BI project: TMDL model + PBIR report pages
scripts/validate_report.py  → checks every report file against Microsoft's published schemas
scripts/render_previews.py  → docs/img/*.png     page previews for this README
scripts/build_site.py       → docs/data.json     data for the live dashboard (docs/index.html)
```

The [Build dashboard](.github/workflows/build.yml) workflow runs all five steps and commits the results. It runs when the scripts change or when started by hand from the Actions tab. It does not run on a schedule.

## Open it in Power BI Desktop

1. Clone or download this repo.
2. Open `powerbi/FreshMeatDashboard.pbip` in Power BI Desktop (Windows, a recent version).
3. Select **Refresh**. If Power BI asks how to connect to `raw.githubusercontent.com`, choose **Anonymous**.

The model reads its CSV files from this GitHub repo through the `DataRoot` parameter. To use local files instead, change the parameter in **Transform data > Manage parameters**.

## Data model

| Table | Grain | Rows |
|---|---|---|
| Date | one row per day | 350 |
| Store | one row per store | 8 |
| Product | one row per SKU | 60 |
| Sales | store × product × day | 209,927 |
| Inventory | store × product × day | 167,520 |
| Deliveries | one row per delivered lot | 114,671 |
| Shrink | one row per write-off | 19,186 |
| Delivery Plan | store × product × day, next 5 weeks | 16,800 |
| Scenario Summary / by Store / by Truck Day | hold-out results per scenario | 3 / 16 / 12 |

## Run it yourself

```bash
git clone https://github.com/Rajdeep-Sutariya/fresh-meat-powerbi-dashboard.git
git clone https://github.com/Rajdeep-Sutariya/fresh-meat-replenishment-optimization.git
cd fresh-meat-powerbi-dashboard
pip install -r requirements.txt
python scripts/build_model.py --source ../fresh-meat-replenishment-optimization
python scripts/generate_pbip.py
python scripts/render_previews.py
python scripts/build_site.py
python -m http.server --directory docs   # live dashboard at http://localhost:8000
```

## Contact

[LinkedIn](https://www.linkedin.com/in/rajdeepkumarsutariya) · [rajdeep.sr73@gmail.com](mailto:rajdeep.sr73@gmail.com)
