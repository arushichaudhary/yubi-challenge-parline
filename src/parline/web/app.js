"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const f = (x, d = 4) => Number(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const NS = "http://www.w3.org/2000/svg";
const C = { powder: "#B0E0E6", dusty: "#6C8EAD", deep: "#4D6F8F", night: "#3B5873", sage: "#9CAF88", sageDeep: "#61774F", ink: "#263544", soft: "#52667A", line: "#E3E9E6", paper: "#F7F5EF" };

let samples = null;

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

function showError(msg) {
  const el = $("error");
  el.hidden = !msg;
  el.textContent = msg ? "Check the term sheet: " + msg : "";
}

const lines = (id) => $(id).value.split("\n").map((l) => l.trim()).filter(Boolean);
function pairs(id, k1, k2) {
  return lines(id).map((l) => {
    const [a, b] = l.split(",").map((s) => s.trim());
    if (!a || b === undefined || b === "") throw new Error(`"${l}" needs two comma-separated values`);
    return { [k1]: a, [k2]: Number(b) };
  });
}

function readForm() {
  const num = (id) => Number($(id).value);
  const freq = Number($("frequency").value);
  return {
    bond: {
      id: $("id").value.trim() || "BOND",
      issue_date: $("issue_date").value,
      maturity: $("maturity").value,
      coupon: freq === 0 ? 0 : num("coupon"),
      frequency: freq,
      day_count: $("day_count").value,
      bdc: $("bdc").value,
      eom: $("eom").checked,
      redemption: num("redemption") || 100,
      step_ups: pairs("step_ups", "date", "rate"),
      amortization: pairs("amortization", "date", "fraction"),
      calls: pairs("calls", "date", "price"),
      holidays: lines("holidays"),
    },
    settle: $("settle").value,
    mode: $("mode").value,
    value: num("value"),
  };
}

function fillForm(item, settle) {
  const b = item.bond;
  $("id").value = b.id;
  $("issue_date").value = b.issue_date;
  $("maturity").value = b.maturity;
  $("coupon").value = b.coupon;
  $("frequency").value = b.frequency;
  $("coupon").disabled = b.frequency === 0;
  $("day_count").value = b.day_count || "30/360";
  $("bdc").value = b.bdc || "modified_following";
  $("eom").checked = b.eom !== false;
  $("redemption").value = b.redemption || 100;
  $("step_ups").value = (b.step_ups || []).map((s) => `${s.date}, ${s.rate}`).join("\n");
  $("amortization").value = (b.amortization || []).map((s) => `${s.date}, ${s.fraction}`).join("\n");
  $("calls").value = (b.calls || []).map((s) => `${s.date}, ${s.price}`).join("\n");
  $("holidays").value = (b.holidays || []).join("\n");
  $("settle").value = settle;
  $("mode").value = item.mode;
  $("value").value = item.value;
}

/* ---------- chart helpers ---------- */
function el(name, attrs, parent) {
  const n = document.createElementNS(NS, name);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(n);
  return n;
}
function ticks(lo, hi, n = 5) {
  const raw = (hi - lo) / n || 1;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(v);
  return out;
}
function gradient(svg, id, top, bottom) {
  const defs = el("defs", {}, svg);
  const g = el("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
  el("stop", { offset: "0%", "stop-color": top[0], "stop-opacity": top[1] }, g);
  el("stop", { offset: "100%", "stop-color": bottom[0], "stop-opacity": bottom[1] }, g);
}
function frame(svg, W, H, xr, yr, xlabel, ylabel = (t) => f(t, t % 1 ? 1 : 0)) {
  svg.innerHTML = "";
  const m = { l: 50, r: 16, t: 12, b: 30 };
  const X = (v) => m.l + ((v - xr[0]) / (xr[1] - xr[0] || 1)) * (W - m.l - m.r);
  const Y = (v) => H - m.b - ((v - yr[0]) / (yr[1] - yr[0] || 1)) * (H - m.t - m.b);
  for (const t of ticks(yr[0], yr[1], 4)) {
    el("line", { x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t), stroke: C.line, "stroke-width": 1 }, svg);
    const tx = el("text", { x: m.l - 8, y: Y(t) + 4, "text-anchor": "end" }, svg);
    tx.textContent = ylabel(t);
  }
  if (xlabel) {
    for (const t of ticks(xr[0], xr[1], 6)) {
      const tx = el("text", { x: X(t), y: H - 10, "text-anchor": "middle" }, svg);
      tx.textContent = xlabel(t);
    }
  }
  return { X, Y, m };
}
const linePath = (pts, X, Y) => pts.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("");

/* ---------- price against yield, with hover read-out ---------- */
function drawPriceYield(r) {
  const svg = $("pychart"), W = 640, H = 290;
  const pts = r.price_yield.map((p) => [p.y * 100, p.clean]);
  const xr = [pts[0][0], pts[pts.length - 1][0]];
  const ys = pts.map((p) => p[1]).concat([r.clean]);
  const pad = (Math.max(...ys) - Math.min(...ys)) * 0.07;
  const yr = [Math.min(...ys) - pad, Math.max(...ys) + pad];
  const { X, Y, m } = frame(svg, W, H, xr, yr, (t) => f(t, 1) + "%");
  gradient(svg, "pyfill", [C.powder, 0.85], [C.powder, 0.04]);
  const base = H - m.b;
  el("path", { d: linePath(pts, X, Y) + `L${X(xr[1])} ${base}L${X(xr[0])} ${base}Z`, fill: "url(#pyfill)", class: "area-in" }, svg);
  if (100 > yr[0] && 100 < yr[1]) {
    el("line", { x1: m.l, x2: W - m.r, y1: Y(100), y2: Y(100), stroke: C.sage, "stroke-width": 3, "stroke-linecap": "round" }, svg);
    const t = el("text", { x: W - m.r - 4, y: Y(100) - 7, "text-anchor": "end" }, svg);
    t.textContent = "par";
    t.style.fill = C.sageDeep;
    t.style.fontWeight = 700;
  }
  const x0 = r.yield_pct, slope = (-r.modified_duration * r.dirty) / 100;
  el("line", { x1: X(xr[0]), y1: Y(r.clean + slope * (xr[0] - x0)), x2: X(xr[1]), y2: Y(r.clean + slope * (xr[1] - x0)), stroke: C.dusty, "stroke-width": 2, "stroke-dasharray": "6 5" }, svg);
  el("path", { d: linePath(pts, X, Y), fill: "none", stroke: C.deep, "stroke-width": 3.6, "stroke-linejoin": "round", "stroke-linecap": "round", pathLength: 1, class: "draw" }, svg);
  el("circle", { cx: X(x0), cy: Y(r.clean), r: 11, fill: C.deep, opacity: 0.16 }, svg);
  el("circle", { cx: X(x0), cy: Y(r.clean), r: 6.5, fill: C.paper, stroke: C.deep, "stroke-width": 3 }, svg);
  const lab = el("text", { x: X(x0) + 12, y: Y(r.clean) - 12 }, svg);
  lab.textContent = `${f(x0, 2)}%`;
  lab.style.fill = C.night;
  lab.style.fontWeight = 700;

  // hover read-out
  const hv = el("g", { visibility: "hidden", "pointer-events": "none" }, svg);
  el("line", { y1: m.t, y2: base, stroke: C.deep, "stroke-width": 1, "stroke-dasharray": "3 4" }, hv);
  const dot = el("circle", { r: 5, fill: C.deep, stroke: "#fff", "stroke-width": 2 }, hv);
  const box = el("rect", { rx: 7, height: 38, width: 112, fill: C.night }, hv);
  const t1 = el("text", { fill: C.paper }, hv), t2 = el("text", { fill: C.powder }, hv);
  t1.style.fill = C.paper; t1.style.fontWeight = 700; t1.style.fontSize = "12.5px";
  t2.style.fill = C.powder;
  const vline = hv.firstChild;
  const catcher = el("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: base - m.t, fill: "transparent" }, svg);
  catcher.addEventListener("mousemove", (ev) => {
    const rect = svg.getBoundingClientRect();
    const px = ((ev.clientX - rect.left) / rect.width) * W;
    const yv = xr[0] + ((px - m.l) / (W - m.l - m.r)) * (xr[1] - xr[0]);
    let i = 0;
    while (i < pts.length - 2 && pts[i + 1][0] < yv) i++;
    const [xa, pa] = pts[i], [xb, pb] = pts[i + 1];
    const price = pa + ((pb - pa) * (yv - xa)) / (xb - xa);
    const cx = X(yv), cy = Y(price);
    vline.setAttribute("x1", cx); vline.setAttribute("x2", cx);
    dot.setAttribute("cx", cx); dot.setAttribute("cy", cy);
    const bx = cx > W - 140 ? cx - 122 : cx + 12, by = Math.max(m.t + 2, cy - 48);
    box.setAttribute("x", bx); box.setAttribute("y", by);
    t1.setAttribute("x", bx + 10); t1.setAttribute("y", by + 16);
    t2.setAttribute("x", bx + 10); t2.setAttribute("y", by + 31);
    t1.textContent = `Price ${f(price, 3)}`;
    t2.textContent = `Yield ${f(yv, 3)}%`;
    hv.setAttribute("visibility", "visible");
  });
  catcher.addEventListener("mouseleave", () => hv.setAttribute("visibility", "hidden"));
}

/* ---------- cash-flow timeline ---------- */
function drawCashflows(rows) {
  const svg = $("cfchart"), W = 960, H = 190;
  const mx = Math.max(...rows.map((r) => r.total));
  const { X, Y, m } = frame(svg, W, H, [0, rows.length], [0, mx * 1.08], null, (t) => f(t, 0));
  const slot = (W - m.l - m.r) / rows.length;
  const bw = Math.max(1.5, Math.min(26, slot * 0.7));
  rows.forEach((r, i) => {
    const cx = X(i + 0.5);
    const hc = Y(0) - Y(r.coupon), hp = Y(0) - Y(r.principal);
    el("rect", { x: cx - bw / 2, y: Y(r.coupon + r.principal), width: bw, height: Math.max(hp, 0), fill: C.sage }, svg);
    el("rect", { x: cx - bw / 2, y: Y(r.coupon), width: bw, height: Math.max(hc, 0), fill: C.dusty }, svg);
  });
  const idx = [0, Math.floor(rows.length / 2), rows.length - 1];
  [...new Set(idx)].forEach((i) => {
    const t = el("text", { x: X(i + 0.5), y: H - 10, "text-anchor": i === 0 ? "start" : i === rows.length - 1 ? "end" : "middle" }, svg);
    t.textContent = rows[i].pay_date;
  });
}

/* ---------- rate shocks ---------- */
function drawShock(rows) {
  const svg = $("shockchart"), W = 960, H = 230;
  const vals = rows.flatMap((r) => [r.pnl, r.pnl_duration, 0]);
  const yr = [Math.min(...vals) * 1.18, Math.max(...vals) * 1.18];
  const { X, Y } = frame(svg, W, H, [0, rows.length], yr, null);
  const bw = (X(1) - X(0)) * 0.52;
  el("line", { x1: 50, x2: W - 16, y1: Y(0), y2: Y(0), stroke: C.soft, "stroke-width": 1.2 }, svg);
  rows.forEach((r, i) => {
    const cx = X(i + 0.5), top = Math.min(Y(r.pnl), Y(0)), h = Math.abs(Y(r.pnl) - Y(0));
    el("rect", { x: cx - bw / 2, y: top, width: bw, height: Math.max(h, 1), rx: 4, fill: r.pnl >= 0 ? C.sage : C.dusty }, svg);
    el("circle", { cx, cy: Y(r.pnl_duration), r: 5, fill: C.ink, stroke: "#fff", "stroke-width": 2 }, svg);
    const t = el("text", { x: cx, y: H - 10, "text-anchor": "middle" }, svg);
    t.textContent = (r.shift_bp > 0 ? "+" : "") + r.shift_bp;
  });
}

function drawDemand(curve, clearing) {
  const svg = $("demandchart");
  if (!svg) return;
  const W = 520, H = 240;
  const pts = curve.map((r) => [r.demand / 1e6, r.price]);
  const xr = [0, Math.max(...pts.map((p) => p[0])) * 1.05];
  const ps = pts.map((p) => p[1]);
  const pad = (Math.max(...ps) - Math.min(...ps)) * 0.18 || 0.5;
  const yr = [Math.min(...ps) - pad, Math.max(...ps) + pad];
  const { X, Y, m } = frame(svg, W, H, xr, yr, (t) => f(t, 0) + "m");
  gradient(svg, "dmfill", [C.powder, 0.8], [C.powder, 0.03]);
  el("path", { d: linePath(pts, X, Y) + `L${X(pts[pts.length - 1][0])} ${H - m.b}L${X(pts[0][0])} ${H - m.b}Z`, fill: "url(#dmfill)" }, svg);
  el("path", { d: linePath(pts, X, Y), fill: "none", stroke: C.deep, "stroke-width": 3.2, "stroke-linejoin": "round", pathLength: 1, class: "draw" }, svg);
  pts.forEach((p) => el("circle", { cx: X(p[0]), cy: Y(p[1]), r: 4.2, fill: C.paper, stroke: C.deep, "stroke-width": 2 }, svg));
  if (clearing) {
    const cx = X(clearing.size), cy = Y(clearing.price);
    el("line", { x1: m.l, x2: cx, y1: cy, y2: cy, stroke: C.sage, "stroke-width": 2.5, "stroke-dasharray": "5 4" }, svg);
    el("line", { x1: cx, x2: cx, y1: cy, y2: H - m.b, stroke: C.sage, "stroke-width": 2.5, "stroke-dasharray": "5 4" }, svg);
    el("circle", { cx, cy, r: 8, fill: C.sage, stroke: "#fff", "stroke-width": 3 }, svg);
    const t = el("text", { x: cx + 12, y: cy - 10 }, svg);
    t.textContent = "clears here";
    t.style.fill = C.sageDeep; t.style.fontWeight = 700;
  }
}

/* ---------- rendering ---------- */
const CHECK = '<svg viewBox="0 0 16 16"><path d="M3 8.5l3.2 3.2L13 4.8" fill="none" stroke="#263544" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';

function render(r) {
  $("empty").hidden = true;
  $("result").hidden = false;
  $("bondname").textContent = r.id + "  ·  settles " + r.settle;
  $("clean").textContent = f(r.clean, 4);
  const rows = [["Accrued interest", f(r.accrued, 4)], ["Dirty price", f(r.dirty, 4)], ["Yield", f(r.yield_pct, 4) + "%"]];
  if (r.ytw) rows.push(["Yield to worst", `${f(r.ytw.worst.yield_pct, 4)}%`]);
  $("sub").innerHTML = rows.map(([k, v]) => `<div><span>${k}</span><b class="num">${v}</b></div>`).join("");
  const m = [
    ["Modified duration", f(r.modified_duration, 3)],
    ["Macaulay duration", f(r.macaulay_duration, 3)],
    ["Convexity", f(r.convexity, 2)],
    ["DV01 per 100", f(r.dv01, 4)],
    ["Current yield", r.current_yield_pct == null ? "n/a" : f(r.current_yield_pct, 3) + "%"],
  ];
  $("metrics").innerHTML = m.map(([k, v]) => `<div class="metric"><span>${k}</span><strong class="num">${v}</strong></div>`).join("");
  $("trust").innerHTML = `<span class="chip">${CHECK}Reconciled</span><span>Float64 and 50-digit Decimal yields differ by ${r.float_vs_decimal_yield_gap.toExponential(1)}</span>` +
    `<span>Quote ${esc(r.quote.price_4dp)} at ${esc(r.quote.yield_pct_6dp)}%</span><span>Audit hash <span class="num">${esc(r.audit_hash)}</span></span>`;
  drawPriceYield(r);
  drawCashflows(r.cashflows);

  const maxPv = Math.max(...r.cashflows.map((c) => c.pv));
  $("cftable").innerHTML = "<thead><tr><th>Pay date</th><th>Period end</th><th>Coupon</th><th>Principal</th><th>Total</th><th>Periods away</th><th>Present value</th></tr></thead><tbody>" +
    r.cashflows.map((c) => `<tr class="num"><td>${c.pay_date}</td><td>${c.period_end}</td><td>${f(c.coupon, 4)}</td><td>${f(c.principal, 4)}</td><td>${f(c.total, 4)}</td><td>${f(c.periods, 4)}</td><td class="pv"><div class="pvbar"><i style="width:${Math.round(Math.sqrt(c.pv / maxPv) * 70)}px"></i>${f(c.pv, 4)}</div></td></tr>`).join("") + "</tbody>";
  $("shocktable").innerHTML = "<thead><tr><th>Shift (bp)</th><th>Price</th><th>Change</th><th>Duration only</th><th>Duration + convexity</th><th>Still missed</th></tr></thead><tbody>" +
    r.ladder.map((l) => `<tr class="num"><td>${l.shift_bp > 0 ? "+" : ""}${l.shift_bp}</td><td>${f(l.price, 4)}</td><td class="${l.pnl >= 0 ? "gain" : "loss"}">${f(l.pnl, 4)}</td><td>${f(l.pnl_duration, 4)}</td><td>${f(l.pnl_duration_convexity, 4)}</td><td>${f(l.residual, 4)}</td></tr>`).join("") + "</tbody>";
  drawShock(r.ladder);
}

async function price() {
  try {
    showError("");
    render(await api("/api/analyze", readForm()));
  } catch (e) {
    showError(e.message);
  }
}

async function runBook() {
  const out = $("bookout");
  try {
    showError("");
    const orders = lines("orders").map((l) => {
      const [y, s] = l.split(",").map((v) => Number(v.trim()));
      if (!isFinite(y) || !isFinite(s)) throw new Error(`order "${l}" needs a yield and a size`);
      return { yield: y, size: s };
    });
    const p = readForm();
    const res = await api("/api/book", { bond: { ...p.bond, issue_date: p.settle }, settle: p.settle, issue_size: Number($("issue_size").value), orders });
    let head;
    if (res.cleared) {
      const stats = [["Clearing yield", f(res.clearing_yield_pct, 3) + "%"], ["Price", f(res.clearing_price, 4)], ["Coverage", f(res.coverage, 2) + "x"], ["Proceeds", f(res.proceeds, 0)]];
      if (res.concession_bp != null) stats.push(["Last concession", f(res.concession_bp, 1) + " bp"], ["Marginal elasticity", f(res.marginal_elasticity, 1)]);
      head = `<p class="verdict">The issue clears at ${f(res.clearing_yield_pct, 3)}%.</p><div class="stats">${stats.map(([k, v]) => `<div class="stat">${k}<b class="num">${v}</b></div>`).join("")}</div>` +
        (res.concession_bp != null ? `<p class="note">The last step gave up ${f(res.concession_bp, 1)} bp of yield. A 1% lower price bought about ${f(Math.abs(res.marginal_elasticity), 0)}% more demand there.</p>` : "");
    } else {
      head = `<p class="verdict">The book does not cover the issue: ${f(res.coverage, 2)}x.</p><p class="note">Offer a higher yield or reduce the issue size.</p>`;
    }
    const fit = res.fit ? `<p class="note">Across the whole book, demand moves ${f(Math.abs(res.fit.elasticity), 1)}% for each 1% in price (fit R&sup2; ${f(res.fit.r2, 3)}).</p>` : "";
    out.innerHTML = head + fit + '<div class="card"><p class="hint" style="margin:0 0 4px">Price against cumulative demand, millions</p><svg id="demandchart" viewBox="0 0 520 240" width="100%" role="img" aria-label="Demand curve"></svg></div>' +
      '<div class="card"><div class="scroll"><table><thead><tr><th>Yield %</th><th>Price</th><th>Demand</th><th>Elasticity</th></tr></thead><tbody>' +
      res.curve.map((r) => `<tr class="num"><td>${f(r.yield_pct, 3)}</td><td>${f(r.price, 4)}</td><td>${f(r.demand, 0)}</td><td>${r.elasticity == null ? "n/a" : f(r.elasticity, 1)}</td></tr>`).join("") + "</tbody></table></div></div>";
    drawDemand(res.curve, res.cleared ? { size: res.issue_size / 1e6, price: res.clearing_price } : null);
  } catch (e) {
    showError(e.message);
  }
}

async function runAudit() {
  const out = $("auditout");
  out.textContent = "Running";
  try {
    const v = await api("/api/verify", { n: 200 });
    out.innerHTML = `<div class="card"><p class="verdict">${v.all_pass ? "All checks passed" : "A check failed"} across ${v.bonds_checked} generated bonds.</p><table><thead><tr><th>Check</th><th>Largest error</th><th>Limit</th><th>Result</th></tr></thead><tbody>` +
      v.checks.map((c) => `<tr class="num"><td>${esc(c.name)}</td><td>${c.max_abs_error.toExponential(2)}</td><td>${c.limit.toExponential(0)}</td><td>${c.pass ? '<span class="audit-ok">Passed</span>' : "Failed"}</td></tr>`).join("") + "</tbody></table></div>";
  } catch (e) {
    out.textContent = "";
    showError(e.message);
  }
}

function initTabs() {
  document.querySelectorAll(".tabs button").forEach((b) =>
    b.addEventListener("click", () => {
      document.querySelectorAll(".tabs button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
      ["cf", "shock", "book", "audit"].forEach((t) => ($("tab-" + t).hidden = t !== b.dataset.tab));
    })
  );
}

async function init() {
  initTabs();
  $("form").addEventListener("submit", (e) => { e.preventDefault(); price(); });
  $("runbook").addEventListener("click", runBook);
  $("runaudit").addEventListener("click", runAudit);
  $("frequency").addEventListener("change", () => { $("coupon").disabled = $("frequency").value === "0"; });
  samples = await api("/api/sample");
  $("preset").innerHTML = samples.bonds.map((s, i) => `<option value="${i}">${esc(s.label)}</option>`).join("");
  $("orders").value = samples.order_book.orders.map((o) => `${o.yield}, ${o.size}`).join("\n");
  $("issue_size").value = samples.order_book.issue_size;
  $("preset").addEventListener("change", () => { fillForm(samples.bonds[$("preset").value], samples.settle); price(); });
  fillForm(samples.bonds[0], samples.settle);
  price();
}
init().catch((e) => showError(e.message));
