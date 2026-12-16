"""Generate the Power BI project (PBIP) for the fresh meat dashboard.

Writes powerbi/FreshMeatDashboard.pbip with:
  * FreshMeatDashboard.SemanticModel - star schema in TMDL with DAX measures.
    Power Query loads the CSVs in data/model straight from this GitHub repo,
    so the report refreshes with no local setup.
  * FreshMeatDashboard.Report - four report pages in the PBIR format.

Usage:
    python scripts/generate_pbip.py
Then open powerbi/FreshMeatDashboard.pbip in Power BI Desktop and select Refresh.
"""

import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "powerbi"
NAME = "FreshMeatDashboard"
REPO_PATH = "Rajdeep-Sutariya/fresh-meat-powerbi-dashboard/main/data/model/"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
VC_SCHEMA = f"{SCHEMA}/item/report/definition/visualContainer/2.4.0/schema.json"
PAGE_SCHEMA = f"{SCHEMA}/item/report/definition/page/2.0.0/schema.json"

# Colours: deep navy for headers, teal for "plan", coral for waste, grey for "current".
NAVY, TEAL, CORAL, GREY, GOLD = "#1B2A41", "#0F8B8D", "#E4572E", "#8D99AE", "#F2A541"
PAGE_BG, CARD_BG = "#F3F5F8", "#FFFFFF"

# ---------------------------------------------------------------------------
# Semantic model
# ---------------------------------------------------------------------------
# Each table: (name, csv file, description, [(column, source column, type, extra)])
# type: string | int64 | double | dateTime | boolean ; extra: dict of TMDL properties
T = "text"
TABLES = [
    ("Date", "dim_date.csv", "Calendar after the 14-day warm-up: one row per day.", [
        ("Date", "date", "dateTime", {"isKey": True, "formatString": "yyyy-mm-dd"}),
        ("Day Type", "day_type", "string", {}),
        ("Holiday", "holiday", "string", {}),
        ("Weekday", "weekday", "string", {"sortByColumn": "Weekday Number"}),
        ("Weekday Number", "weekday_number", "int64", {"isHidden": True}),
        ("Week Start", "week_start", "dateTime", {"formatString": "mmm d"}),
        ("Month", "month", "string", {"sortByColumn": "Month Number"}),
        ("Month Number", "month_number", "int64", {"isHidden": True}),
        ("Delivery Day", "delivery_day", "boolean", {}),
    ]),
    ("Store", "dim_store.csv", "One row per store.", [
        ("Store ID", "store_id", "string", {"isHidden": True}),
        ("Store", "store", "string", {}),
        ("City", "city", "string", {"dataCategory": "City"}),
        ("Province", "province", "string", {"dataCategory": "StateOrProvince"}),
        ("Size Factor", "size_factor", "double", {"isHidden": True}),
    ]),
    ("Product", "dim_product.csv", "One row per fresh meat product (SKU).", [
        ("SKU", "sku", "string", {}),
        ("Product", "product_name", "string", {}),
        ("Category", "category", "string", {}),
        ("Cut Type", "cut_type", "string", {}),
        ("Pack", "pack_description", "string", {}),
        ("Shelf Life Days", "shelf_life_days", "int64", {}),
        ("Regular Price", "regular_price", "double", {"formatString": "$#,0.00"}),
        ("Unit Cost", "unit_cost", "double", {"formatString": "$#,0.00", "isHidden": True}),
        ("Case Pack", "case_pack", "int64", {"isHidden": True}),
    ]),
    ("Sales", "fact_sales.csv.gz", "Daily sales by store and product. CVP = clearance (markdown) price.", [
        ("Date", "date", "dateTime", {"isHidden": True}),
        ("Store ID", "store_id", "string", {"isHidden": True}),
        ("SKU", "sku", "string", {"isHidden": True}),
        ("Units Sold Qty", "units_sold", "int64", {"isHidden": True}),
        ("Units Sold CVP", "units_sold_cvp", "int64", {"isHidden": True}),
        ("Net Sales Amount", "net_sales", "double", {"isHidden": True}),
        ("Markdown Amount", "markdown_amount", "double", {"isHidden": True}),
        ("COGS", "cogs", "double", {"isHidden": True}),
    ]),
    ("Inventory", "fact_inventory.csv.gz", "Daily stock position by store and product.", [
        ("Date", "date", "dateTime", {"isHidden": True}),
        ("Store ID", "store_id", "string", {"isHidden": True}),
        ("SKU", "sku", "string", {"isHidden": True}),
        ("Stock Units Received", "units_received", "int64", {"isHidden": True}),
        ("Units Shrunk", "units_shrunk", "int64", {"isHidden": True}),
        ("Closing On Hand", "closing_on_hand", "int64", {"isHidden": True}),
        ("Stockout Flag", "stockout_flag", "int64", {"isHidden": True}),
    ]),
    ("Shrink", "fact_shrink.csv", "Packs written off unsold at expiry, valued at cost and retail.", [
        ("Date", "date", "dateTime", {"isHidden": True}),
        ("Store ID", "store_id", "string", {"isHidden": True}),
        ("SKU", "sku", "string", {"isHidden": True}),
        ("Units Shrunk", "units_shrunk", "int64", {"isHidden": True}),
        ("Shrink Cost Amount", "shrink_cost", "double", {"isHidden": True}),
        ("Shrink Retail Amount", "shrink_retail", "double", {"isHidden": True}),
    ]),
    ("Deliveries", "fact_deliveries.csv.gz", "One row per delivered lot, with what happened to its packs.", [
        ("Received Date", "received_date", "dateTime", {"isHidden": True}),
        ("Store ID", "store_id", "string", {"isHidden": True}),
        ("SKU", "sku", "string", {"isHidden": True}),
        ("Truck Day", "truck_day", "string", {"sortByColumn": "Truck Day Number"}),
        ("Truck Day Number", "truck_day_number", "int64", {"isHidden": True}),
        ("Lot Units Received", "units_received", "int64", {"isHidden": True}),
        ("Units Sold Regular", "units_sold_regular", "int64", {"isHidden": True}),
        ("Lot Units Sold CVP", "units_sold_cvp", "int64", {"isHidden": True}),
        ("Lot Units Shrunk", "units_shrunk", "int64", {"isHidden": True}),
        ("Purchase Cost Amount", "purchase_cost", "double", {"isHidden": True}),
    ]),
    ("Delivery Plan", "delivery_plan.csv", "Forecast-driven delivery plan for the next 5 weeks.", [
        ("Plan Date", "date", "dateTime", {"formatString": "ddd mmm d"}),
        ("Store ID", "store_id", "string", {"isHidden": True}),
        ("SKU", "sku", "string", {"isHidden": True}),
        ("Plan Day Type", "day_type", "string", {}),
        ("Forecast Units Amount", "forecast_units", "double", {"isHidden": True}),
        ("Planned Units Amount", "planned_delivery_units", "int64", {"isHidden": True}),
        ("Planned Cases Amount", "planned_cases", "int64", {"isHidden": True}),
    ]),
    ("Scenario Summary", "scenario_summary.csv", "13-week hold-out test: totals per replenishment scenario.", [
        ("Scenario", "scenario", "string", {"sortByColumn": "Scenario Order"}),
        ("Scenario Order", "scenario_order", "int64", {"isHidden": True}),
        ("Net Sales Value", "net_sales", "double", {"isHidden": True}),
        ("Gross Profit Value", "gross_profit", "double", {"isHidden": True}),
        ("Shrink Cost Value", "shrink_cost", "double", {"isHidden": True}),
        ("Markdown Value", "markdown_amount", "double", {"isHidden": True}),
        ("Purchase Cost Value", "purchase_cost", "double", {"isHidden": True}),
        ("Lost Sales Value", "lost_sales_value", "double", {"isHidden": True}),
        ("Stockout Rate Pct", "stockout_rate_pct", "double", {"isHidden": True}),
        ("Fill Rate Pct", "fill_rate_pct", "double", {"isHidden": True}),
    ]),
    ("Scenario by Store", "scenario_by_store.csv", "13-week hold-out test results per store.", [
        ("Scenario", "scenario", "string", {"sortByColumn": "Scenario Order"}),
        ("Scenario Order", "scenario_order", "int64", {"isHidden": True}),
        ("Store ID", "store_id", "string", {"isHidden": True}),
        ("Store Gross Profit Value", "gross_profit", "double", {"isHidden": True}),
        ("Store Shrink Cost Value", "shrink_cost", "double", {"isHidden": True}),
        ("Store Net Sales Value", "net_sales", "double", {"isHidden": True}),
    ]),
    ("Scenario by Truck Day", "scenario_by_truck_day.csv", "13-week hold-out test results per delivery weekday.", [
        ("Scenario", "scenario", "string", {"sortByColumn": "Scenario Order"}),
        ("Scenario Order", "scenario_order", "int64", {"isHidden": True}),
        ("Truck Day", "truck_day", "string", {"sortByColumn": "Truck Day Number"}),
        ("Truck Day Number", "truck_day_number", "int64", {"isHidden": True}),
        ("Truck Units Received", "units_received", "int64", {"isHidden": True}),
        ("Truck Units Shrunk", "units_shrunk", "int64", {"isHidden": True}),
        ("Truck Units Sold CVP", "units_sold_cvp", "int64", {"isHidden": True}),
    ]),
]

M_TYPES = {"string": "type text", "int64": "Int64.Type", "double": "type number",
           "dateTime": "type date", "boolean": "type logical"}

# (table, name, DAX, format, description, folder)
MEASURES = [
    ("Sales", "Net Sales", "SUM ( Sales[Net Sales Amount] )", "$#,0", "Revenue after markdowns.", "Sales"),
    ("Sales", "Units Sold", "SUM ( Sales[Units Sold Qty] )", "#,0", "Packs sold at any price.", "Sales"),
    ("Sales", "Markdown $", "SUM ( Sales[Markdown Amount] )", "$#,0", "Revenue given up by selling packs at clearance (CVP) prices.", "Sales"),
    ("Sales", "Markdown % of Sales", "DIVIDE ( [Markdown $], [Net Sales] )", "0.0%", "Markdown dollars as a share of net sales.", "Sales"),
    ("Sales", "CVP % of Units", "DIVIDE ( SUM ( Sales[Units Sold CVP] ), [Units Sold] )", "0.0%", "Share of packs sold at a clearance price.", "Sales"),
    ("Sales", "Avg Daily Units per Store",
     "DIVIDE ( [Units Sold], DISTINCTCOUNT ( Sales[Date] ) * DISTINCTCOUNT ( Sales[Store ID] ) )",
     "#,0", "Average packs sold per store per trading day.", "Sales"),
    ("Deliveries", "Purchase Cost", "SUM ( Deliveries[Purchase Cost Amount] )", "$#,0", "Cost of all delivered packs.", "Profit"),
    ("Deliveries", "Gross Profit", "[Net Sales] - [Purchase Cost]", "$#,0", "Net sales minus the cost of everything delivered (shrink included).", "Profit"),
    ("Deliveries", "Gross Margin %", "DIVIDE ( [Gross Profit], [Net Sales] )", "0.0%", "Gross profit as a share of net sales.", "Profit"),
    ("Deliveries", "Units Received", "SUM ( Deliveries[Lot Units Received] )", "#,0", "Packs delivered to stores.", "Supply"),
    ("Deliveries", "Lot Shrink % of Received",
     "DIVIDE ( SUM ( Deliveries[Lot Units Shrunk] ), [Units Received] )", "0.0%",
     "Share of delivered packs written off unsold, by the day the truck arrived.", "Supply"),
    ("Deliveries", "Lot CVP % of Received",
     "DIVIDE ( SUM ( Deliveries[Lot Units Sold CVP] ), [Units Received] )", "0.0%",
     "Share of delivered packs that needed a clearance price to sell.", "Supply"),
    ("Shrink", "Shrink Cost", "SUM ( Shrink[Shrink Cost Amount] )", "$#,0", "Cost of packs written off at expiry.", "Shrink"),
    ("Shrink", "Shrink Units", "SUM ( Shrink[Units Shrunk] )", "#,0", "Packs written off at expiry.", "Shrink"),
    ("Shrink", "Shrink % of Sales", "DIVIDE ( [Shrink Cost], [Net Sales] )", "0.0%", "Shrink cost as a share of net sales.", "Shrink"),
    ("Inventory", "Stockout Rate", "AVERAGE ( Inventory[Stockout Flag] )", "0.0%", "Share of store-product-days that ended with an empty shelf.", "Supply"),
    ("Delivery Plan", "Planned Units", "SUM ( 'Delivery Plan'[Planned Units Amount] )", "#,0", "Packs the plan sends to stores.", "Plan"),
    ("Delivery Plan", "Forecast Units", "SUM ( 'Delivery Plan'[Forecast Units Amount] )", "#,0", "Forecast demand in packs.", "Plan"),
    ("Delivery Plan", "Planned Cases", "SUM ( 'Delivery Plan'[Planned Cases Amount] )", "#,0", "Cases to order.", "Plan"),
    ("Scenario Summary", "Scenario Shrink Cost", "SUM ( 'Scenario Summary'[Shrink Cost Value] )", "$#,0", "Hold-out shrink cost.", "Hold-out"),
    ("Scenario Summary", "Scenario Markdown $", "SUM ( 'Scenario Summary'[Markdown Value] )", "$#,0", "Hold-out markdown dollars.", "Hold-out"),
    ("Scenario Summary", "Scenario Gross Profit", "SUM ( 'Scenario Summary'[Gross Profit Value] )", "$#,0", "Hold-out gross profit.", "Hold-out"),
    ("Scenario Summary", "Scenario Net Sales", "SUM ( 'Scenario Summary'[Net Sales Value] )", "$#,0", "Hold-out net sales.", "Hold-out"),
]


def change(measure_col: str) -> str:
    return (
        "VAR _current = CALCULATE ( SUM ( 'Scenario Summary'[" + measure_col + "] ), "
        "'Scenario Summary'[Scenario] = \"Current allocation\" )\n"
        "VAR _plan = CALCULATE ( SUM ( 'Scenario Summary'[" + measure_col + "] ), "
        "'Scenario Summary'[Scenario] = \"Forecast plan\" )\n"
        "RETURN DIVIDE ( _plan - _current, _current )"
    )


MEASURES += [
    ("Scenario Summary", "Shrink Change", change("Shrink Cost Value"), "+0.0%;-0.0%;0.0%",
     "Forecast plan vs current allocation, 13-week hold-out.", "Hold-out"),
    ("Scenario Summary", "Markdown Change", change("Markdown Value"), "+0.0%;-0.0%;0.0%",
     "Forecast plan vs current allocation, 13-week hold-out.", "Hold-out"),
    ("Scenario Summary", "Gross Profit Change", change("Gross Profit Value"), "+0.0%;-0.0%;0.0%",
     "Forecast plan vs current allocation, 13-week hold-out.", "Hold-out"),
    ("Scenario Summary", "Net Sales Change", change("Net Sales Value"), "+0.0%;-0.0%;0.0%",
     "Forecast plan vs current allocation, 13-week hold-out.", "Hold-out"),
    ("Scenario Summary", "Current Stockout Rate",
     "DIVIDE ( CALCULATE ( SUM ( 'Scenario Summary'[Stockout Rate Pct] ), "
     "'Scenario Summary'[Scenario] = \"Current allocation\" ), 100 )", "0.0%",
     "Store-product-days with an empty shelf under the current allocation.", "Hold-out"),
    ("Scenario Summary", "Plan Stockout Rate",
     "DIVIDE ( CALCULATE ( SUM ( 'Scenario Summary'[Stockout Rate Pct] ), "
     "'Scenario Summary'[Scenario] = \"Forecast plan\" ), 100 )", "0.0%",
     "Store-product-days with an empty shelf under the forecast plan.", "Hold-out"),
    ("Scenario by Store", "Store Gross Profit", "SUM ( 'Scenario by Store'[Store Gross Profit Value] )", "$#,0",
     "Hold-out gross profit per store.", "Hold-out"),
    ("Scenario by Truck Day", "Truck Shrink % of Received",
     "DIVIDE ( SUM ( 'Scenario by Truck Day'[Truck Units Shrunk] ), SUM ( 'Scenario by Truck Day'[Truck Units Received] ) )",
     "0.0%", "Hold-out share of delivered packs written off, by truck day.", "Hold-out"),
]

RELATIONSHIPS = [
    ("Sales", "Date", "Date", "Date"), ("Sales", "Store ID", "Store", "Store ID"), ("Sales", "SKU", "Product", "SKU"),
    ("Inventory", "Date", "Date", "Date"), ("Inventory", "Store ID", "Store", "Store ID"), ("Inventory", "SKU", "Product", "SKU"),
    ("Shrink", "Date", "Date", "Date"), ("Shrink", "Store ID", "Store", "Store ID"), ("Shrink", "SKU", "Product", "SKU"),
    ("Deliveries", "Received Date", "Date", "Date"), ("Deliveries", "Store ID", "Store", "Store ID"),
    ("Deliveries", "SKU", "Product", "SKU"),
    ("Delivery Plan", "Store ID", "Store", "Store ID"), ("Delivery Plan", "SKU", "Product", "SKU"),
    ("Scenario by Store", "Store ID", "Store", "Store ID"),
]


def q(name: str) -> str:
    """Quote a TMDL object name when needed."""
    if name.replace("_", "").isalnum() and not name[0].isdigit():
        return name
    return "'" + name.replace("'", "''") + "'"


def m_query(file: str, cols) -> str:
    content = f'Web.Contents(DataRoot, [RelativePath = "{REPO_PATH}{file}"])'
    if file.endswith(".gz"):
        content = f"Binary.Decompress({content}, Compression.GZip)"
    types = ", ".join(f'{{"{src}", {M_TYPES[t]}}}' for _, src, t, _ in cols)
    renames = ", ".join(f'{{"{src}", "{name}"}}' for name, src, _, _ in cols)
    keep = ", ".join(f'"{src}"' for _, src, _, _ in cols)
    lines = [
        "let",
        f"    Source = Csv.Document({content}, [Delimiter = \",\", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),",
        "    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f"    Kept = Table.SelectColumns(Headers, {{{keep}}}),",
        f'    Typed = Table.TransformColumnTypes(Kept, {{{types}}}, "en-US"),',
        f"    Renamed = Table.RenameColumns(Typed, {{{renames}}})",
        "in",
        "    Renamed",
    ]
    return "\n".join("\t\t\t\t" + ln for ln in lines)


def table_tmdl(name, file, desc, cols) -> str:
    out = [f"/// {desc}", f"table {q(name)}"]
    if name == "Date":
        out.append("\tdataCategory: Time")
    out.append("")
    for tname, mname, dax, fmt, mdesc, folder in MEASURES:
        if tname != name:
            continue
        out.append(f"\t/// {mdesc}")
        if "\n" in dax:
            out.append(f"\tmeasure {q(mname)} =")
            out += ["\t\t\t" + ln for ln in dax.split("\n")]
            out.append("")
        else:
            out.append(f"\tmeasure {q(mname)} = {dax}")
        out.append(f"\t\tformatString: {fmt}")
        out.append(f"\t\tdisplayFolder: {folder}")
        out.append("")
    for cname, _src, typ, extra in cols:
        out.append(f"\tcolumn {q(cname)}")
        out.append(f"\t\tdataType: {typ}")
        if extra.get("isKey"):
            out.append("\t\tisKey")
        if extra.get("isHidden"):
            out.append("\t\tisHidden")
        if "formatString" in extra:
            out.append(f"\t\tformatString: {extra['formatString']}")
        elif typ == "int64":
            out.append("\t\tformatString: 0")
        if "dataCategory" in extra:
            out.append(f"\t\tdataCategory: {extra['dataCategory']}")
        out.append("\t\tsummarizeBy: none")
        out.append(f"\t\tsourceColumn: {cname}")
        if "sortByColumn" in extra:
            out.append(f"\t\tsortByColumn: {q(extra['sortByColumn'])}")
        out.append("")
    out.append(f"\tpartition {q(name)} = m")
    out.append("\t\tmode: import")
    out.append("\t\tsource =")
    out.append(m_query(file, cols))
    out.append("")
    return "\n".join(out)


def write_model(base: Path) -> None:
    d = base / "definition"
    (d / "tables").mkdir(parents=True)
    write_json(base / "definition.pbism", {
        "$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {"qnaEnabled": False}})
    (d / "database.tmdl").write_text("database FreshMeatDashboard\n\tcompatibilityLevel: 1600\n")
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tdiscourageImplicitMeasures", ""]
    model += [f"ref table {q(t[0])}" for t in TABLES]
    (d / "model.tmdl").write_text("\n".join(model) + "\n")
    (d / "expressions.tmdl").write_text(
        "/// Base URL that every table loads its CSV from (this GitHub repo).\n"
        'expression DataRoot = "https://raw.githubusercontent.com/" '
        'meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]\n')
    for t in TABLES:
        (d / "tables" / f"{t[0]}.tmdl").write_text(table_tmdl(*t))
    rels = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rid = hashlib.md5(f"{ft}.{fc}-{tt}.{tc}".encode()).hexdigest()
        rels += [f"relationship {rid}", f"\tfromColumn: {q(ft)}.{q(fc)}", f"\ttoColumn: {q(tt)}.{q(tc)}", ""]
    (d / "relationships.tmdl").write_text("\n".join(rels))


# ---------------------------------------------------------------------------
# Report (PBIR)
# ---------------------------------------------------------------------------
def lit(v):
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": f"'{v}'"}}}


def color(hex_):
    return {"solid": {"color": lit(hex_)}}


def measure(table, name):
    return {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
            "queryRef": f"{table}.{name}", "nativeQueryRef": name}


def column(table, name, active=False):
    p = {"field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
         "queryRef": f"{table}.{name}", "nativeQueryRef": name}
    if active:
        p["active"] = True
    return p


def container(title=None, background=CARD_BG):
    vco = {
        "background": [{"properties": {"show": lit(True), "color": color(background), "transparency": lit(0)}}],
        "border": [{"properties": {"show": lit(True), "color": color("#E1E5EB"), "radius": lit(10)}}],
        "dropShadow": [{"properties": {"show": lit(False)}}],
    }
    if title:
        vco["title"] = [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(NAVY),
                                        "fontSize": lit(12), "bold": lit(True)}}]
    else:
        vco["title"] = [{"properties": {"show": lit(False)}}]
    return vco


class Page:
    def __init__(self, key, display):
        self.key, self.display, self.visuals = key, display, []

    def add(self, visual_type, x, y, w, h, query=None, title=None, objects=None, sort=None, vco=None):
        n = len(self.visuals)
        name = hashlib.md5(f"{self.key}-{n}".encode()).hexdigest()[:20]
        v = {"visualType": visual_type}
        if query:
            v["query"] = {"queryState": query}
            if sort:
                v["query"]["sortDefinition"] = {"sort": sort, "isDefaultSort": True}
        if objects:
            v["objects"] = objects
        v["visualContainerObjects"] = vco if vco is not None else container(title)
        if visual_type not in ("textbox", "slicer"):
            v["drillFilterOtherVisuals"] = True
        self.visuals.append({"$schema": VC_SCHEMA, "name": name,
                             "position": {"x": x, "y": y, "z": n * 1000, "height": h, "width": w,
                                          "tabOrder": n * 1000},
                             "visual": v})

    def text(self, x, y, w, h, runs, align="left"):
        paragraphs = []
        for run in runs:
            text, size, col, bold = run
            paragraphs.append({"textRuns": [{"value": text, "textStyle": {
                "fontFamily": "Segoe UI Semibold" if bold else "Segoe UI",
                "fontSize": f"{size}px", "color": col}}], "horizontalTextAlignment": align})
        vco = {"background": [{"properties": {"show": lit(False)}}],
               "border": [{"properties": {"show": lit(False)}}],
               "title": [{"properties": {"show": lit(False)}}]}
        self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paragraphs}}]}, vco=vco)

    def header(self, title, subtitle):
        paragraphs = [
            {"textRuns": [{"value": title, "textStyle": {"fontFamily": "Segoe UI Semibold", "fontSize": "24px",
                                                         "color": "#FFFFFF"}}], "horizontalTextAlignment": "left"},
            {"textRuns": [{"value": subtitle, "textStyle": {"fontFamily": "Segoe UI", "fontSize": "13px",
                                                            "color": "#C9D3E0"}}], "horizontalTextAlignment": "left"}]
        vco = {"background": [{"properties": {"show": lit(True), "color": color(NAVY), "transparency": lit(0)}}],
               "border": [{"properties": {"show": lit(False)}}], "title": [{"properties": {"show": lit(False)}}],
               "padding": [{"properties": {"top": lit(12), "left": lit(24), "right": lit(24), "bottom": lit(8)}}]}
        self.add("textbox", 0, 0, 1280, 84, objects={"general": [{"properties": {"paragraphs": paragraphs}}]},
                 vco=vco)

    def cards(self, x, y, w, h, table_measures, title=None):
        self.add("cardVisual", x, y, w, h,
                 query={"Data": {"projections": [measure(t, m) for t, m in table_measures]}},
                 objects={"value": [{"properties": {"fontSize": lit(26), "fontColor": color(NAVY)},
                                     "selector": {"id": "default"}}],
                          "label": [{"properties": {"fontSize": lit(11), "fontColor": color("#5C6B7E")},
                                     "selector": {"id": "default"}}]},
                 title=title)

    def slicer(self, x, y, w, h, table, col, title):
        self.add("slicer", x, y, w, h, query={"Values": {"projections": [column(table, col, True)]}},
                 objects={"data": [{"properties": {"mode": lit("Dropdown")}}],
                          "header": [{"properties": {"show": lit(True), "fontColor": color(NAVY)}}]},
                 vco=container())

    def chart(self, kind, x, y, w, h, title, category, values, series=None, sort=None, colors=None, y2=None,
              labels=True):
        qs = {"Category": {"projections": [category]}, "Y": {"projections": values}}
        if series:
            qs["Series"] = {"projections": [series]}
        if y2:
            qs["Y2"] = {"projections": y2}
        objects = {"labels": [{"properties": {"show": lit(labels), "fontSize": lit(9)}}],
                   "legend": [{"properties": {"show": lit(bool(series) or len(values) > 1 or bool(y2)),
                                              "position": lit("Top")}}],
                   "categoryAxis": [{"properties": {"showAxisTitle": lit(False)}}],
                   "valueAxis": [{"properties": {"showAxisTitle": lit(False), "gridlineShow": lit(False)}}]}
        if colors and not series:
            objects["dataPoint"] = [{"properties": {"fill": color(c)}, "selector": {"metadata": v["queryRef"]}}
                                    for v, c in zip(values + (y2 or []), colors, strict=False)]
        elif colors and series:
            objects["dataPoint"] = [{"properties": {"fill": color(c)},
                                     "selector": {"data": [{"scopeId": {"Comparison": {
                                         "ComparisonKind": 0,
                                         "Left": {"Column": {"Expression": {"SourceRef": {
                                             "Entity": series["field"]["Column"]["Expression"]["SourceRef"]["Entity"]}},
                                             "Property": series["field"]["Column"]["Property"]}},
                                         "Right": {"Literal": {"Value": f"'{val}'"}}}}}]}}
                                    for val, c in colors.items()]
        self.add(kind, x, y, w, h, query=qs, title=title, objects=objects, sort=sort)

    def table(self, x, y, w, h, title, cols, sort=None):
        self.add("tableEx", x, y, w, h, query={"Values": {"projections": cols}}, title=title, sort=sort,
                 objects={"grid": [{"properties": {"textSize": lit(10)}}],
                          "columnHeaders": [{"properties": {"fontColor": color("#FFFFFF"),
                                                            "backColor": color(NAVY), "fontSize": lit(10)}}]})


def sort_by(field_json, direction="Descending"):
    return [{"field": field_json["field"], "direction": direction}]


def build_pages(k: dict):
    h = k["history"]
    pages = []

    # 1. Overview -----------------------------------------------------------
    p = Page("overview", "Overview")
    p.header("Fresh Meat Performance: 8 stores, 60 products, 50 weeks",
             "Where the money goes in a grocery meat department. Simulated sales, real Canadian shelf prices.")
    p.slicer(940, 14, 150, 56, "Store", "Store", "Store")
    p.slicer(1104, 14, 150, 56, "Product", "Category", "Category")
    p.cards(24, 100, 1232, 110, [("Sales", "Net Sales"), ("Deliveries", "Gross Profit"),
                                 ("Deliveries", "Gross Margin %"), ("Shrink", "Shrink Cost"),
                                 ("Shrink", "Shrink % of Sales"), ("Sales", "Markdown $")])
    p.chart("lineChart", 24, 226, 800, 240, "Weekly net sales and shrink % of sales",
            column("Date", "Week Start", True), [measure("Sales", "Net Sales")],
            y2=[measure("Shrink", "Shrink % of Sales")], colors=[NAVY, CORAL], labels=False)
    p.chart("clusteredBarChart", 840, 226, 416, 240, "Shrink % of sales by store",
            column("Store", "Store", True), [measure("Shrink", "Shrink % of Sales")],
            sort=sort_by(measure("Shrink", "Shrink % of Sales")), colors=[CORAL])
    p.chart("clusteredColumnChart", 24, 482, 600, 222, "Net sales and gross profit by category",
            column("Product", "Category", True), [measure("Sales", "Net Sales"), measure("Deliveries", "Gross Profit")],
            sort=sort_by(measure("Sales", "Net Sales")), colors=[NAVY, TEAL])
    p.chart("clusteredColumnChart", 640, 482, 616, 222, "Average packs sold per store per day, by day type",
            column("Date", "Day Type", True), [measure("Sales", "Avg Daily Units per Store")],
            sort=sort_by(measure("Sales", "Avg Daily Units per Store")), colors=[GOLD])
    pages.append(p)

    # 2. Where waste comes from ---------------------------------------------
    p = Page("waste", "Where waste comes from")
    p.header("Where the waste comes from",
             f"One truck day drives most of the shrink: {h['saturday_shrink_pct_of_received']}% of "
             f"Saturday-delivered packs are thrown out, against {h['weekday_shrink_pct_of_received_range'][0]}-"
             f"{h['weekday_shrink_pct_of_received_range'][1]}% on other days.")
    p.slicer(1104, 14, 150, 56, "Store", "Store", "Store")
    p.chart("clusteredColumnChart", 24, 100, 616, 290, "Share of delivered packs written off, by truck day",
            column("Deliveries", "Truck Day", True), [measure("Deliveries", "Lot Shrink % of Received")],
            sort=sort_by(column("Deliveries", "Truck Day"), "Ascending"), colors=[CORAL])
    p.chart("clusteredColumnChart", 656, 100, 600, 290, "Share of delivered packs sold at clearance (CVP) price",
            column("Deliveries", "Truck Day", True), [measure("Deliveries", "Lot CVP % of Received")],
            sort=sort_by(column("Deliveries", "Truck Day"), "Ascending"), colors=[GOLD])
    p.table(24, 406, 800, 298, "Products ranked by shrink cost",
            [column("Product", "Product"), column("Product", "Category"), column("Product", "Shelf Life Days"),
             measure("Shrink", "Shrink Cost"), measure("Shrink", "Shrink % of Sales"),
             measure("Sales", "CVP % of Units")],
            sort=sort_by(measure("Shrink", "Shrink Cost")))
    p.chart("clusteredBarChart", 840, 406, 416, 298, "Shrink cost by category",
            column("Product", "Category", True), [measure("Shrink", "Shrink Cost")],
            sort=sort_by(measure("Shrink", "Shrink Cost")), colors=[CORAL])
    pages.append(p)

    # 3. Forecast plan vs current -------------------------------------------
    p = Page("plan", "Forecast plan vs current")
    p.header("Forecast plan vs current allocation: 13-week hold-out test",
             "Same stores, same weeks, same demand. Only the delivery quantities change.")
    p.cards(24, 100, 1232, 110, [("Scenario Summary", "Shrink Change"), ("Scenario Summary", "Markdown Change"),
                                 ("Scenario Summary", "Gross Profit Change"), ("Scenario Summary", "Net Sales Change"),
                                 ("Scenario Summary", "Current Stockout Rate"),
                                 ("Scenario Summary", "Plan Stockout Rate")])
    p.chart("clusteredColumnChart", 24, 226, 600, 270, "Shrink and markdown dollars by scenario",
            column("Scenario Summary", "Scenario", True),
            [measure("Scenario Summary", "Scenario Shrink Cost"), measure("Scenario Summary", "Scenario Markdown $")],
            sort=sort_by(column("Scenario Summary", "Scenario"), "Ascending"), colors=[CORAL, GOLD])
    p.chart("clusteredColumnChart", 640, 226, 616, 270, "Gross profit by scenario",
            column("Scenario Summary", "Scenario", True), [measure("Scenario Summary", "Scenario Gross Profit")],
            sort=sort_by(column("Scenario Summary", "Scenario"), "Ascending"), colors=[TEAL])
    p.chart("clusteredColumnChart", 24, 512, 600, 192, "Packs written off by truck day: current vs plan",
            column("Scenario by Truck Day", "Truck Day", True),
            [measure("Scenario by Truck Day", "Truck Shrink % of Received")],
            series=column("Scenario by Truck Day", "Scenario"),
            sort=sort_by(column("Scenario by Truck Day", "Truck Day"), "Ascending"),
            colors={"Current allocation": GREY, "Forecast plan": TEAL})
    p.chart("clusteredBarChart", 640, 512, 616, 192, "Gross profit by store: current vs plan",
            column("Store", "Store", True), [measure("Scenario by Store", "Store Gross Profit")],
            series=column("Scenario by Store", "Scenario"),
            colors={"Current allocation": GREY, "Forecast plan": TEAL}, labels=False)
    pages.append(p)

    # 4. Next 5 weeks plan ----------------------------------------------------
    p = Page("deliveryplan", "Next 5 weeks plan")
    p.header("Delivery plan for the next 5 weeks",
             "What each store should receive, truck by truck, from the day-type demand forecast.")
    p.slicer(940, 14, 150, 56, "Store", "Store", "Store")
    p.slicer(1104, 14, 150, 56, "Product", "Category", "Category")
    p.cards(24, 100, 1232, 100, [("Delivery Plan", "Forecast Units"), ("Delivery Plan", "Planned Units"),
                                 ("Delivery Plan", "Planned Cases")])
    p.chart("lineChart", 24, 216, 1232, 250, "Forecast demand vs planned deliveries by day",
            column("Delivery Plan", "Plan Date", True),
            [measure("Delivery Plan", "Forecast Units"), measure("Delivery Plan", "Planned Units")],
            colors=[NAVY, TEAL], labels=False)
    p.add("pivotTable", 24, 482, 1232, 222,
          query={"Rows": {"projections": [column("Store", "Store")]},
                 "Columns": {"projections": [column("Product", "Category")]},
                 "Values": {"projections": [measure("Delivery Plan", "Planned Cases")]}},
          title="Cases to order by store and category",
          objects={"columnHeaders": [{"properties": {"fontColor": color("#FFFFFF"), "backColor": color(NAVY)}}],
                   "rowHeaders": [{"properties": {"fontColor": color(NAVY)}}]})
    pages.append(p)
    return pages


def write_report(base: Path, pages) -> None:
    d = base / "definition"
    write_json(base / "definition.pbir", {
        "$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(d / "version.json", {
        "$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write_json(d / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/3.0.0/schema.json", "themeCollection": {}})
    write_json(d / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p.key for p in pages], "activePageName": pages[0].key})
    for p in pages:
        pd_ = d / "pages" / p.key
        write_json(pd_ / "page.json", {
            "$schema": PAGE_SCHEMA, "name": p.key, "displayName": p.display, "displayOption": "FitToPage",
            "height": 720, "width": 1280,
            "objects": {"background": [{"properties": {"color": color(PAGE_BG), "transparency": lit(0)}}],
                        "outspace": [{"properties": {"color": color(PAGE_BG)}}]}})
        for v in p.visuals:
            write_json(pd_ / "visuals" / v["name"] / "visual.json", v)


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    kpis = json.loads((ROOT / "docs" / "kpis.json").read_text())
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    write_json(OUT / f"{NAME}.pbip", {
        "$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
    (OUT / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    write_model(OUT / f"{NAME}.SemanticModel")
    pages = build_pages(kpis)
    write_report(OUT / f"{NAME}.Report", pages)
    n = sum(len(p.visuals) for p in pages)
    print(f"Wrote {OUT / (NAME + '.pbip')}: {len(TABLES)} tables, {len(MEASURES)} measures, "
          f"{len(pages)} pages, {n} visuals")


if __name__ == "__main__":
    main()
