// Live dashboard. Reads data.json (built by scripts/build_site.py) and draws four views.
// No libraries: bars are HTML, line and column charts are inline SVG.
"use strict";

const $ = (id) => document.getElementById(id);
const VIEWS = ["overview", "waste", "plan", "orders"];
const CURRENT = "Current allocation";
const PLAN = "Forecast plan";

let D;
const state = { view: "overview", period: 50, week: null, store: null, category: null };

/* ---------- formatting ---------- */
const fix = (v, digits = 0) =>
  v.toLocaleString("en-CA", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const count = (v) => fix(v);
const pct = (v) => (Number.isFinite(v) ? `${fix(v * 100, 1)}%` : "n/a");
const sign = (v) => (v < 0 ? "−" : "");
const dollars = (v) => `${sign(v)}$${fix(Math.abs(v))}`;
function money(v) {
  const a = Math.abs(v);
  if (a >= 1e6) return `${sign(v)}$${fix(a / 1e6, 2)}M`;
  if (a >= 1e4) return `${sign(v)}$${fix(a / 1e3)}K`;
  return dollars(v);
}
const change = (v, digits = 1) => `${v < 0 ? "−" : "+"}${fix(Math.abs(v), digits)}%`;
const day = (iso, options = { month: "short", day: "numeric" }) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-CA", options);
const longDay = (iso) => day(iso, { month: "short", day: "numeric", year: "numeric" });

/* ---------- DOM helpers: text always goes in as text, never as markup ---------- */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "style") node.style.cssText = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}
function svg(tag, attrs = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
}

/* ---------- tooltip ---------- */
function showTip(x, y, title, rows) {
  const tip = $("tip");
  tip.replaceChildren(
    el("p", {}, title),
    ...rows.map(([label, value, color]) =>
      el("p", {}, color ? el("i", { style: `background:${color}` }) : null, el("b", {}, value), label)),
  );
  tip.hidden = false;
  const box = tip.getBoundingClientRect();
  tip.style.left = `${Math.max(8, Math.min(x + 14, innerWidth - box.width - 8))}px`;
  tip.style.top = `${y + 14 + box.height > innerHeight ? Math.max(8, y - box.height - 14) : y + 14}px`;
}
const hideTip = () => { $("tip").hidden = true; };
function addTip(node, title, rows) {
  node.addEventListener("pointermove", (e) => showTip(e.clientX, e.clientY, title, rows));
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("focus", () => {
    if (!node.matches(":focus-visible")) return;
    const b = node.getBoundingClientRect();
    showTip(b.left + b.width / 2, b.top + b.height / 2, title, rows);
  });
  node.addEventListener("blur", hideTip);
}

/* ---------- chart parts ---------- */
function legend(series, line = false) {
  return el("ul", { class: "legend" }, ...series.map((s) =>
    el("li", {}, el("i", { class: line ? "key-line" : null, style: `background:${s.color}` }), s.name)));
}

function table(columns, rows) {
  const cls = (i) => (columns[i].text ? "text" : null);
  return el("div", { class: "scroll", tabindex: "0" }, el("table", {},
    el("thead", {}, el("tr", {}, ...columns.map((c, i) => el("th", { class: cls(i), scope: "col" }, c.name)))),
    el("tbody", {}, ...rows.map((r) => el("tr", { class: r.total ? "total" : null },
      ...r.cells.map((v, i) => el("td", { class: cls(i) }, v)))))));
}

function niceTicks(max, target = 4) {
  if (!(max > 0)) return [0, 1];
  const raw = max / target;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find((s) => s * mag >= raw) * mag;
  return Array.from({ length: Math.ceil(max / step - 1e-9) + 1 }, (_, i) => i * step);
}

/** Horizontal bars. rows: [{label, values, tip, key}]; pick makes a row clickable. */
function hbars(rows, series, format, { selected = null, name, pick } = {}) {
  const max = Math.max(...rows.flatMap((r) => r.values), 0) || 1;
  const bars = rows.map((r) => {
    const lanes = el("span", { class: series.length > 1 ? "lanes two" : "lanes" }, ...r.values.map((v, i) =>
      el("span", { class: "track" },
        el("i", { style: `width:${Math.max(0, (v / max) * 100)}%;background:${series[i].color}` }),
        el("span", {}, format(v)))));
    const bar = el(pick ? "button" : "div", {
      class: "bar", type: pick ? "button" : null, tabindex: pick ? null : "0",
      "aria-pressed": pick ? String(selected === r.key) : null,
      "data-pick": pick ? `${name}-${r.key}` : null,
      "data-dim": selected !== null && selected !== r.key,
      onclick: pick ? () => pick(selected === r.key ? null : r.key) : undefined,
    }, el("span", {}, r.label), lanes);
    addTip(bar, r.label, r.tip);
    return bar;
  });
  return el("div", {}, series.length > 1 ? legend(series) : null, el("div", { class: "bars" }, ...bars));
}

/** Shared SVG frame: calls draw(root, width) now and again whenever the width changes. */
function responsive(height, label, draw) {
  const root = svg("svg", { height, role: "group", "aria-label": label });
  let last = 0;
  new ResizeObserver(() => {
    const width = Math.round(root.clientWidth);
    if (!width || width === last) return;
    last = width;
    root.replaceChildren();
    draw(root, width);
  }).observe(root);
  return root;
}
function yAxis(root, ticks, y, left, right, format) {
  for (const t of ticks) {
    root.append(svg("line", { class: "grid", x1: left, x2: right, y1: y(t), y2: y(t) }));
    root.append(svg("text", { x: left - 8, y: y(t) + 4, "text-anchor": "end" }, format(t)));
  }
}

/** Grouped columns. cats: labels; series: [{name, color, values, colors?}] */
function columns(label, cats, series, format, axis = format, height = 260) {
  const max = Math.max(...series.flatMap((s) => s.values), 0);
  const chart = responsive(height, label, (root, width) => {
    const [top, bottom, left] = [18, 28, 52];
    const ticks = niceTicks(max);
    const y = (v) => top + (height - top - bottom) * (1 - v / ticks.at(-1));
    yAxis(root, ticks, y, left, width, axis);
    const band = (width - left) / cats.length;
    const w = Math.min(series.length > 1 ? 24 : 40, (band * 0.72) / series.length);
    cats.forEach((cat, i) => {
      const mid = left + band * (i + 0.5);
      series.forEach((s, j) => {
        const v = s.values[i];
        const x = mid + (j - series.length / 2) * (w + 2) + 1;
        const h = y(0) - y(v);
        const r = Math.min(4, h, w / 2);
        if (h > 0) {
          root.append(svg("path", {
            d: `M${x},${y(0)}v${-(h - r)}q0,${-r} ${r},${-r}h${w - 2 * r}q${r},0 ${r},${r}v${h - r}z`,
            style: `fill:${s.colors ? s.colors[i] : s.color}`,
          }));
        }
        if (series.length === 1 || w >= 24 && band > 110) {
          root.append(svg("text", { class: "value", x: x + w / 2, y: y(v) - 5, "text-anchor": "middle" }, format(v)));
        }
      });
      root.append(svg("text", { x: mid, y: height - 8, "text-anchor": "middle" }, cat));
      const hit = svg("rect", { class: "hit", x: left + band * i, y: top, width: band, height: height - top, tabindex: 0,
        role: "img", "aria-label": `${cat}: ${series.map((s) => `${s.name} ${format(s.values[i])}`).join(", ")}` });
      addTip(hit, cat, series.map((s) => [s.name, format(s.values[i]), s.colors ? s.colors[i] : s.color]));
      root.append(hit);
    });
  });
  return el("div", {}, series.length > 1 ? legend(series) : null, chart);
}

/** Lines on one axis, with a crosshair that snaps to the nearest date. */
function lines(label, dates, series, format, { axis = format, zero = true, height = 220, prefix = "" } = {}) {
  const all = series.flatMap((s) => s.values);
  let low = 0;
  let ticks = niceTicks(Math.max(...all));
  if (!zero) {
    const spread = niceTicks(Math.max(...all) - Math.min(...all));
    const step = spread[1] - spread[0] || 1;
    low = Math.floor(Math.min(...all) / step) * step;
    ticks = [];
    for (let t = low; t < Math.max(...all) + step; t += step) ticks.push(t);
  }
  const chart = responsive(height, label, (root, width) => {
    const [top, bottom, left, right] = [12, 28, 52, 12];
    const x = (i) => left + (dates.length > 1 ? i / (dates.length - 1) : 0.5) * (width - left - right);
    const y = (v) => top + (height - top - bottom) * (1 - (v - low) / (ticks.at(-1) - low));
    yAxis(root, ticks, y, left, width - right, axis);
    const every = Math.max(1, Math.ceil(dates.length / Math.max(2, Math.floor((width - left) / 80))));
    dates.forEach((d, i) => {
      if (i % every === 0) root.append(svg("text", { x: x(i), y: height - 8, "text-anchor": "middle" }, day(d)));
    });
    for (const s of series) {
      root.append(svg("polyline", { points: s.values.map((v, i) => `${x(i)},${y(v)}`).join(" "),
        style: `fill:none;stroke:${s.color};stroke-width:2;stroke-linejoin:round;stroke-linecap:round` }));
    }
    const cross = svg("g", { visibility: "hidden" });
    const rule = svg("line", { class: "grid", y1: top, y2: height - bottom, style: "stroke:var(--muted)" });
    const dots = series.map((s) => svg("circle", { r: 4.5, style: `fill:${s.color};stroke:var(--card);stroke-width:2` }));
    cross.append(rule, ...dots);
    const hit = svg("rect", { class: "hit", x: left, y: 0, width: width - left, height, tabindex: 0, role: "img",
      "aria-label": `${label}. Use the left and right arrow keys to read each point.` });
    let at = dates.length - 1;
    const move = (i, cx, cy) => {
      at = Math.max(0, Math.min(dates.length - 1, i));
      cross.setAttribute("visibility", "visible");
      rule.setAttribute("x1", x(at));
      rule.setAttribute("x2", x(at));
      dots.forEach((dot, j) => { dot.setAttribute("cx", x(at)); dot.setAttribute("cy", y(series[j].values[at])); });
      const box = root.getBoundingClientRect();
      showTip(cx ?? box.left + x(at), cy ?? box.top + top, prefix + longDay(dates[at]),
        series.map((s) => [s.name, format(s.values[at]), s.color]));
    };
    const leave = () => { cross.setAttribute("visibility", "hidden"); hideTip(); };
    hit.addEventListener("pointermove", (e) => {
      const px = e.clientX - root.getBoundingClientRect().left;
      move(Math.round(((px - left) / (width - left - right)) * (dates.length - 1)), e.clientX, e.clientY);
    });
    hit.addEventListener("pointerleave", leave);
    hit.addEventListener("focus", () => { if (hit.matches(":focus-visible")) move(at); });
    hit.addEventListener("blur", leave);
    hit.addEventListener("keydown", (e) => {
      const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (step) { e.preventDefault(); move(at + step); }
    });
    root.append(cross, hit);
  });
  return el("div", {}, series.length > 1 ? legend(series, true) : null, chart);
}

/** A card with a chart and, behind a button, the same numbers as a table. */
function card(title, size, chart, data, hint) {
  const body = el("div", { class: "body" }, chart);
  const tableView = data ? table(...data) : null;
  const toggle = data && el("button", { type: "button", "aria-pressed": "false", "aria-label": `Show table: ${title}`,
    onclick: () => {
      const on = toggle.getAttribute("aria-pressed") !== "true";
      toggle.setAttribute("aria-pressed", String(on));
      toggle.textContent = on ? "Chart" : "Table";
      toggle.setAttribute("aria-label", `Show ${on ? "chart" : "table"}: ${title}`);
      body.replaceChildren(on ? tableView : chart);
    } }, "Table");
  return el("section", { class: `card ${size}` },
    el("div", { class: "card-head" },
      el("div", {}, el("h3", {}, title), hint ? el("p", { class: "hint" }, hint) : null), toggle), body);
}

function show(headline, note, kpis, cards) {
  $("headline").textContent = headline;
  $("note").textContent = note;
  $("kpis").replaceChildren(...kpis.map(([label, value, sub]) =>
    el("div", {}, el("dt", {}, label), el("dd", {}, value), sub ? el("dd", { class: "sub" }, sub) : null)));
  $("cards").replaceChildren(...cards);
}

/* ---------- slicing the data ---------- */
const range = (n) => Array.from({ length: n }, (_, i) => i);
const chosen = (value, n) => (value === null ? range(n) : [value]);
const productsIn = (category) =>
  range(D.products.length).filter((p) => category === null || D.products[p].category === category);

/** Sales measures for a set of weeks, stores and products, in dollars and packs. */
function measure(weeks, stores, products) {
  const t = { sales: 0, markdown: 0, shrink: 0, purchases: 0, units: 0, clearance: 0 };
  const names = Object.keys(t);
  for (const w of weeks) for (const s of stores) {
    const base = (w * D.stores.length + s) * D.products.length;
    for (const p of products) for (const n of names) t[n] += D.items[n][base + p];
  }
  for (const n of ["sales", "markdown", "shrink", "purchases"]) t[n] /= 100;
  t.profit = t.sales - t.purchases;
  t.shrinkRate = t.shrink / t.sales;
  return t;
}

function scopeName() {
  const parts = [];
  if (state.store !== null) parts.push(D.stores[state.store]);
  if (state.category !== null) parts.push(D.categories[state.category]);
  return parts.join(", ") || "All stores and categories";
}
function periodNote(weeks) {
  const from = longDay(D.weeks[weeks[0]]);
  return `${scopeName()}, ${from} to ${longDay(D.last_date)}.`;
}

/* ---------- views ---------- */
function overview() {
  const nW = D.weeks.length;
  const weeks = range(nW).slice(-state.period);
  const stores = chosen(state.store, D.stores.length);
  const products = productsIn(state.category);
  const now = measure(weeks, stores, products);
  const hasPrior = state.period * 2 <= nW;
  const prior = hasPrior ? measure(weeks.map((w) => w - state.period), stores, products) : null;
  const versus = (k) => prior && `${change((now[k] / prior[k] - 1) * 100)} vs previous ${state.period} weeks`;
  const points = (a, b) => prior && `${a < b ? "−" : "+"}${fix(Math.abs(a - b) * 100, 1)} pts vs previous ${state.period} weeks`;

  const byStore = D.stores.map((name, s) => ({ name, key: s, ...measure(weeks, [s], products) }))
    .sort((a, b) => b.shrinkRate - a.shrinkRate);
  const byCategory = D.categories.map((name, c) => ({ name, key: c, ...measure(weeks, stores, productsIn(c)) }));
  const byWeek = weeks.map((w) => measure([w], stores, products));
  const dates = weeks.map((w) => D.weeks[w]);

  let headline;
  if (state.store === null) {
    headline = `${byStore[0].name} loses the largest share of its sales to waste: ${pct(byStore[0].shrinkRate)}`;
  } else {
    const all = measure(weeks, range(D.stores.length), products);
    headline = `${D.stores[state.store]} throws out ${pct(now.shrinkRate)} of its sales, against ${pct(all.shrinkRate)} across all stores`;
  }

  const nT = D.day_types.length;
  const dayAverage = D.day_types.map((_, t) => {
    let units = 0;
    let days = 0;
    for (const w of weeks) {
      days += D.day_counts[w * nT + t];
      for (const s of stores) for (const c of chosen(state.category, D.categories.length)) {
        units += D.day_units[((w * D.stores.length + s) * D.categories.length + c) * nT + t];
      }
    }
    return days ? units / (days * stores.length) : null;
  });
  const seen = range(nT).filter((t) => dayAverage[t] !== null);

  const detail = (r) => [["shrink % of sales", pct(r.shrinkRate)], ["shrink cost", dollars(r.shrink)], ["net sales", dollars(r.sales)]];
  const wide = [{ name: "Net sales" }, { name: "Gross profit" }, { name: "Shrink cost" }, { name: "Shrink % of sales" }];
  const cells = (r) => [dollars(r.sales), dollars(r.profit), dollars(r.shrink), pct(r.shrinkRate)];

  show(headline, periodNote(weeks), [
    ["Net sales", money(now.sales), versus("sales")],
    ["Gross profit", money(now.profit), versus("profit")],
    ["Gross margin", pct(now.profit / now.sales), prior && points(now.profit / now.sales, prior.profit / prior.sales)],
    ["Shrink cost", money(now.shrink), versus("shrink")],
    ["Shrink % of sales", pct(now.shrinkRate), prior && points(now.shrinkRate, prior.shrinkRate)],
    ["Markdowns", money(now.markdown), versus("markdown")],
  ], [
    card("Shrink % of sales by week", "wide",
      lines("Shrink % of sales by week", dates, [{ name: "Shrink % of sales", color: "var(--shrink)", values: byWeek.map((r) => r.shrinkRate) }],
        pct, { axis: (v) => `${fix(v * 100)}%`, height: 300, prefix: "Week of " }),
      [[{ name: "Week of", text: true }, ...wide], byWeek.map((r, i) => ({ cells: [longDay(dates[i]), ...cells(r)] }))]),
    card("Shrink % of sales by store", "narrow",
      hbars(byStore.map((r) => ({ label: r.name, key: r.key, values: [r.shrinkRate], tip: detail(r) })),
        [{ name: "Shrink % of sales", color: "var(--shrink)" }], pct, { selected: state.store, name: "store", pick: (k) => setFilter("store", k) }),
      [[{ name: "Store", text: true }, ...wide], byStore.map((r) => ({ cells: [r.name, ...cells(r)] }))],
      "Select a store to filter the page."),
    card("Net sales by week", "full",
      lines("Net sales by week", dates, [{ name: "Net sales", color: "var(--sales)", values: byWeek.map((r) => r.sales) }],
        dollars, { axis: money, zero: false, prefix: "Week of " }),
      [[{ name: "Week of", text: true }, ...wide], byWeek.map((r, i) => ({ cells: [longDay(dates[i]), ...cells(r)] }))],
      "The axis does not start at zero, so weekly swings are visible."),
    card("Net sales and gross profit by category", "wide",
      hbars(byCategory.map((r) => ({ label: r.name, key: r.key, values: [r.sales, r.profit],
        tip: [["net sales", dollars(r.sales), "var(--sales)"], ["gross profit", dollars(r.profit), "var(--profit)"], ["gross margin", pct(r.profit / r.sales)]] })),
      [{ name: "Net sales", color: "var(--sales)" }, { name: "Gross profit", color: "var(--profit)" }], money,
      { selected: state.category, name: "category", pick: (k) => setFilter("category", k) }),
      [[{ name: "Category", text: true }, ...wide], byCategory.map((r) => ({ cells: [r.name, ...cells(r)] }))],
      "Select a category to filter the page."),
    card("Average packs sold per store per day", "narrow",
      columns("Average packs sold per store per day", seen.map((t) => D.day_types[t]),
        [{ name: "Packs per store per day", color: "var(--sales)", values: seen.map((t) => dayAverage[t]) }], count),
      [[{ name: "Day type", text: true }, { name: "Packs per store per day" }], seen.map((t) => ({ cells: [D.day_types[t], count(dayAverage[t])] }))]),
  ]);
}

function waste() {
  const weeks = range(D.weeks.length).slice(-state.period);
  const stores = chosen(state.store, D.stores.length);
  const cats = chosen(state.category, D.categories.length);
  const nT = D.truck_days.length;
  const trucks = D.truck_days.map((name, t) => {
    const r = { name, received: 0, shrunk: 0, clearance: 0 };
    for (const w of weeks) for (const s of stores) for (const c of cats) {
      const i = ((w * D.stores.length + s) * D.categories.length + c) * nT + t;
      r.received += D.trucks.received[i];
      r.shrunk += D.trucks.shrunk[i];
      r.clearance += D.trucks.clearance[i];
    }
    return { ...r, rate: r.shrunk / r.received, clearanceRate: r.clearance / r.received };
  }).filter((r) => r.received > 0);
  const [worst, ...others] = [...trucks].sort((a, b) => b.rate - a.rate);
  const total = (k) => trucks.reduce((sum, r) => sum + r[k], 0);

  const items = productsIn(state.category).map((p) => ({ ...D.products[p], ...measure(weeks, stores, [p]) }))
    .filter((r) => r.shrink > 0).sort((a, b) => b.shrink - a.shrink);
  const byCategory = D.categories.map((name, c) => ({ name, key: c, ...measure(weeks, stores, productsIn(c)) }))
    .sort((a, b) => b.shrink - a.shrink);
  const byStore = D.stores.map((name, s) => ({ name, key: s, ...measure(weeks, [s], productsIn(state.category)) }))
    .sort((a, b) => b.shrink - a.shrink);
  const costBars = (name, rows) => hbars(rows.map((r) => ({ label: r.name, key: r.key, values: [r.shrink],
    tip: [["shrink cost", dollars(r.shrink)], ["shrink % of sales", pct(r.shrinkRate)]] })),
  [{ name: "Shrink cost", color: "var(--shrink)" }], money, { selected: state[name], name, pick: (k) => setFilter(name, k) });
  const costTable = (label, rows) => [[{ name: label, text: true }, { name: "Shrink cost" }, { name: "% of sales" }],
    rows.map((r) => ({ cells: [r.name, dollars(r.shrink), pct(r.shrinkRate)] }))];
  const short = trucks.map((r) => r.name.slice(0, 3));
  const truckTable = [[{ name: "Truck day", text: true }, { name: "Packs delivered" }, { name: "Thrown out" }, { name: "Thrown out %" }, { name: "Clearance %" }],
    trucks.map((r) => ({ cells: [r.name, count(r.received), count(r.shrunk), pct(r.rate), pct(r.clearanceRate)] }))];

  const rest = others.length ? `, against ${fix(others.at(-1).rate * 100, 1)}–${pct(others[0].rate)} on other days` : "";
  show(
    `${pct(worst.rate)} of packs from the ${worst.name} truck are thrown out${rest}`,
    periodNote(weeks),
    [
      [`${worst.name} share of deliveries`, pct(worst.received / total("received")), "of all packs"],
      [`${worst.name} share of waste`, pct(worst.shrunk / total("shrunk")), "of all packs thrown out"],
      ["Packs delivered", count(total("received"))],
      ["Packs thrown out", count(total("shrunk")), `${pct(total("shrunk") / total("received"))} of deliveries`],
    ],
    [
      card("Packs thrown out, by truck day", "",
        columns("Share of delivered packs thrown out, by truck day", short, [{ name: "Thrown out", color: "var(--shrink)", values: trucks.map((r) => r.rate),
          colors: trucks.map((r) => (r === worst ? "var(--shrink)" : "var(--context)")) }], pct, (v) => `${fix(v * 100)}%`), truckTable, "Share of delivered packs"),
      card("Packs sold at a clearance price, by truck day", "",
        columns("Share of delivered packs sold at clearance, by truck day", short, [{ name: "Sold at clearance", color: "var(--markdown)", values: trucks.map((r) => r.clearanceRate) }],
          pct, (v) => `${fix(v * 100)}%`), truckTable, "Share of delivered packs"),
      card("Products by shrink cost", "wide",
        table([{ name: "Product", text: true }, { name: "Shrink cost" }, { name: "% of sales" }, { name: "Clearance %" }, { name: "Shelf life" }],
          items.map((r) => ({ cells: [`${r.name}, ${r.pack}`, dollars(r.shrink), pct(r.shrinkRate), pct(r.clearance / r.units), `${r.life} days`] }))),
        null, `${items.length} products, highest cost first`),
      el("div", { class: "stack" },
        card("Shrink cost by category", "", costBars("category", byCategory), costTable("Category", byCategory), "Select a category to filter the page."),
        card("Shrink cost by store", "", costBars("store", byStore), costTable("Store", byStore), "Select a store to filter the page.")),
    ]);
}

function plan() {
  const t = D.kpis.holdout_13_weeks;
  const { summary, by_store: byStore, by_truck_day: byTruck } = D.scenarios;
  const pair = [{ name: CURRENT, color: "var(--context)" }, { name: PLAN, color: "var(--profit)" }];
  const stores = D.stores.map((name) => {
    const get = (scenario) => byStore.find((r) => r.store === name && r.scenario === scenario).gross_profit;
    return { name, values: [get(CURRENT), get(PLAN)] };
  }).sort((a, b) => b.values[1] - a.values[1]);
  const truckRate = (scenario) => D.truck_days.map((d) => {
    const r = byTruck.find((x) => x.scenario === scenario && x.truck_day === d);
    return r ? r.units_shrunk / r.units_received : 0;
  });
  const rates = [truckRate(CURRENT), truckRate(PLAN)];
  const names = summary.map((r) => r.scenario);
  const [before, after] = t.stockout_rate_pct;
  const summaryTable = [[{ name: "Scenario", text: true }, { name: "Shrink cost" }, { name: "Markdowns" }, { name: "Gross profit" }, { name: "Net sales" }, { name: "Empty-shelf days" }],
    summary.map((r) => ({ cells: [r.scenario, dollars(r.shrink_cost), dollars(r.markdown_amount), dollars(r.gross_profit), dollars(r.net_sales), pct(r.stockout_rate_pct / 100)] }))];

  show(
    `The forecast plan cuts shrink by ${fix(Math.abs(t.shrink_cost_change_pct), 1)}% and lifts gross profit by ${fix(t.gross_profit_change_pct, 1)}%`,
    "13-week test on weeks the forecast had not seen, all stores and categories. Demand is the same in both cases; only the delivery quantities change.",
    [
      ["Shrink cost", change(t.shrink_cost_change_pct), "plan vs current"],
      ["Markdowns", change(t.markdown_change_pct), "plan vs current"],
      ["Gross profit", change(t.gross_profit_change_pct), "plan vs current"],
      ["Net sales", change(t.net_sales_change_pct), "plan vs current"],
      ["Empty-shelf days", `${fix(before, 1)}% → ${fix(after, 1)}%`, "the trade-off: slightly more"],
    ],
    [
      card("Shrink and markdowns by scenario", "",
        hbars(summary.map((r) => ({ label: r.scenario, values: [r.shrink_cost, r.markdown_amount],
          tip: [["shrink cost", dollars(r.shrink_cost), "var(--shrink)"], ["markdowns", dollars(r.markdown_amount), "var(--markdown)"]] })),
        [{ name: "Shrink cost", color: "var(--shrink)" }, { name: "Markdowns", color: "var(--markdown)" }], money), summaryTable),
      card("Gross profit by scenario", "",
        hbars(names.map((name, i) => ({ label: name, values: [summary[i].gross_profit], tip: [["gross profit", dollars(summary[i].gross_profit)]] })),
          [{ name: "Gross profit", color: "var(--profit)" }], money), summaryTable),
      card("Packs thrown out by truck day", "",
        columns("Packs thrown out by truck day, current vs plan", D.truck_days.map((d) => d.slice(0, 3)),
          pair.map((s, i) => ({ ...s, values: rates[i] })), pct, (v) => `${fix(v * 100)}%`, 320),
        [[{ name: "Truck day", text: true }, { name: CURRENT }, { name: PLAN }], D.truck_days.map((d, i) => ({ cells: [d, pct(rates[0][i]), pct(rates[1][i])] }))],
        "Share of delivered packs"),
      card("Gross profit by store", "",
        hbars(stores.map((r) => ({ label: r.name, values: r.values,
          tip: [...pair.map((s, i) => [s.name, dollars(r.values[i]), s.color]), ["change", change((r.values[1] / r.values[0] - 1) * 100)]] })), pair, money),
        [[{ name: "Store", text: true }, { name: CURRENT }, { name: PLAN }, { name: "Change" }],
          stores.map((r) => ({ cells: [r.name, ...r.values.map(dollars), change((r.values[1] / r.values[0] - 1) * 100)] }))]),
    ]);
}

function orders() {
  const P = D.plan;
  const days = state.week === null ? range(P.dates.length) : range(7).map((i) => state.week * 7 + i).filter((d) => d < P.dates.length);
  const stores = chosen(state.store, D.stores.length);
  const products = productsIn(state.category);
  const sum = (key, ds, ss, ps) => {
    let total = 0;
    for (const d of ds) for (const s of ss) for (const p of ps) total += P[key][(d * D.stores.length + s) * D.products.length + p];
    return key === "forecast" ? total / 100 : total;
  };
  const dates = days.map((d) => P.dates[d]);
  const forecast = days.map((d) => sum("forecast", [d], stores, products));
  const units = days.map((d) => sum("units", [d], stores, products));
  const cases = sum("cases", days, stores, products);
  const byDay = days.map((d) => sum("cases", [d], stores, products));
  const peak = byDay.indexOf(Math.max(...byDay));

  const matrix = D.stores.map((name, s) => ({ name, s, cells: D.categories.map((_, c) => sum("cases", days, [s], productsIn(c))) }))
    .filter((r) => state.store === null || r.s === state.store);
  const cats = chosen(state.category, D.categories.length);

  // Order list: one column per truck day (or per week when all five are shown).
  const groups = state.week === null
    ? range(Math.ceil(P.dates.length / 7)).map((w) => ({ name: day(P.dates[w * 7]), days: range(7).map((i) => w * 7 + i).filter((d) => d < P.dates.length) }))
    : days.map((d) => ({ name: day(P.dates[d], { weekday: "short", day: "numeric" }), days: [d] }));
  const list = products.map((p) => ({ product: D.products[p], cells: groups.map((g) => sum("cases", g.days, stores, [p])), total: sum("cases", days, stores, [p]) }))
    .filter((r) => r.total > 0).sort((a, b) => b.total - a.total);

  show(
    `${count(cases)} cases to order, with the biggest delivery on ${day(dates[peak], { weekday: "long", month: "short", day: "numeric" })}`,
    `${scopeName()}, ${longDay(dates[0])} to ${longDay(dates.at(-1))}. The plan covers the 5 weeks after the simulated history ends.`,
    [
      ["Forecast demand", count(forecast.reduce((a, b) => a + b, 0)), "packs"],
      ["Planned deliveries", count(units.reduce((a, b) => a + b, 0)), "packs"],
      ["Cases to order", count(cases)],
    ],
    [
      card("Forecast demand and planned deliveries by day", "full",
        lines("Forecast demand and planned deliveries by day", dates, [
          { name: "Forecast demand", color: "var(--sales)", values: forecast },
          { name: "Planned deliveries", color: "var(--profit)", values: units }], count, { height: 280 }),
        [[{ name: "Date", text: true }, { name: "Forecast packs" }, { name: "Planned packs" }], dates.map((d, i) => ({ cells: [longDay(d), count(forecast[i]), count(units[i])] }))],
        "Packs. Planned deliveries are zero on days with no truck, such as Sundays and holidays."),
      card("Order list by product", "full",
        table([{ name: "Product", text: true }, ...groups.map((g) => ({ name: g.name })), { name: "Total" }],
          list.map((r) => ({ cells: [`${r.product.name}, ${r.product.pack}`, ...r.cells.map(count), count(r.total)] }))),
        null, state.week === null ? "Cases per week. Choose a plan week to see each truck day." : "Cases per truck day"),
      card("Cases by store and category", "full",
        table([{ name: "Store", text: true }, ...cats.map((c) => ({ name: D.categories[c] })), { name: "Total" }],
          matrix.map((r) => ({ cells: [r.name, ...cats.map((c) => count(r.cells[c])), count(cats.reduce((a, c) => a + r.cells[c], 0))] }))), null),
    ]);
}

/* ---------- state ---------- */
const DRAW = { overview, waste, plan, orders };

function render() {
  hideTip();
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === `#${state.view}`) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  $("filters").hidden = state.view === "plan"; // the test results are only published for the whole business
  $("period-field").hidden = state.view === "orders";
  $("week-field").hidden = state.view !== "orders";
  DRAW[state.view]();
}
function setFilter(name, value) {
  state[name] = value;
  $(name).value = value ?? "";
  const pick = document.activeElement?.dataset.pick;
  render();
  // Redrawing replaces the bar that was pressed, so put keyboard focus back on it.
  if (pick) document.querySelector(`[data-pick="${pick}"]`)?.focus({ preventScroll: true });
}
function route() {
  const view = location.hash.slice(1);
  state.view = VIEWS.includes(view) ? view : "overview";
  render();
}

async function start() {
  const response = await fetch("data.json");
  if (!response.ok) throw new Error(`data.json returned ${response.status}`);
  D = await response.json();
  D.stores.forEach((s, i) => $("store").append(new Option(s, i)));
  D.categories.forEach((c, i) => $("category").append(new Option(c, i)));
  for (let d = 0; d < D.plan.dates.length; d += 7) $("week").append(new Option(`Week of ${day(D.plan.dates[d])}`, d / 7));
  $("through").textContent = `History runs to ${longDay(D.last_date)}.`;
  // Browsers can restore old select values on reload; start from the defaults instead.
  $("filters").reset();
  for (const name of ["store", "category", "week"]) {
    $(name).addEventListener("change", (e) => setFilter(name, e.target.value === "" ? null : Number(e.target.value)));
  }
  $("period").addEventListener("change", (e) => { state.period = Number(e.target.value); render(); });
  $("filters").addEventListener("submit", (e) => e.preventDefault());
  $("filters").addEventListener("reset", () => {
    Object.assign(state, { period: D.weeks.length, week: null, store: null, category: null });
    setTimeout(render);
  });
  addEventListener("hashchange", route);
  addEventListener("scroll", hideTip, { passive: true });
  route();
}

start().catch((error) => {
  console.error(error);
  $("headline").textContent = "The dashboard data could not be loaded. Please refresh the page to try again.";
});
