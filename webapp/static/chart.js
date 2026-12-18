// Rating-history line chart with a crosshair tooltip and a time-range filter.
// Data: [{d: "YYYY-MM-DD", r: rating, s: season}] in date order.
(() => {
  const el = document.getElementById("chart");
  const all = JSON.parse(document.getElementById("chart-data").textContent)
    .map((p) => ({ ...p, t: Date.parse(p.d) }));
  if (!el || !all.length) return;
  const NS = "http://www.w3.org/2000/svg";
  const GAP_MS = 150 * 864e5; // longer gaps = seasons out of the league: break the line
  const REF = 1500;
  const seasons = [...new Set(all.map((p) => p.s))];
  let points = all;

  const svgEl = (name, attrs = {}, parent) => {
    const n = document.createElementNS(NS, name);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (parent) parent.appendChild(n);
    return n;
  };
  const niceStep = (span) => {
    const raw = span / 5;
    const mag = 10 ** Math.floor(Math.log10(raw));
    return [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  };
  const fmtDate = (t) => new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

  function draw() {
    el.replaceChildren();
    const W = el.clientWidth, H = el.clientHeight;
    const m = { top: 12, right: 12, bottom: 26, left: 44 };
    const iw = W - m.left - m.right, ih = H - m.top - m.bottom;
    const t0 = points[0].t, t1 = points[points.length - 1].t || t0 + 1;
    let lo = Math.min(REF, ...points.map((p) => p.r)), hi = Math.max(REF, ...points.map((p) => p.r));
    const step = niceStep(Math.max(hi - lo, 40));
    lo = Math.floor((lo - step * 0.25) / step) * step;
    hi = Math.ceil((hi + step * 0.25) / step) * step;
    const x = (t) => m.left + (t1 === t0 ? iw / 2 : ((t - t0) / (t1 - t0)) * iw);
    const y = (r) => m.top + ih - ((r - lo) / (hi - lo)) * ih;

    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" }, el);
    const grid = svgEl("g", { class: "grid" }, svg);
    const axis = svgEl("g", { class: "axis" }, svg);
    for (let v = lo; v <= hi + 1e-9; v += step) {
      svgEl("line", { x1: m.left, x2: W - m.right, y1: y(v), y2: y(v) }, grid);
      const label = svgEl("text", { x: m.left - 8, y: y(v) + 4, "text-anchor": "end" }, axis);
      label.textContent = Math.round(v);
    }
    // X ticks: years (or months for a short range).
    const spanDays = (t1 - t0) / 864e5;
    const ticks = [];
    if (spanDays > 500) {
      const y0 = new Date(t0).getFullYear() + 1, y1 = new Date(t1).getFullYear();
      const every = Math.max(1, Math.ceil((y1 - y0 + 1) / Math.max(2, Math.floor(iw / 70))));
      for (let yr = y0; yr <= y1; yr += every) ticks.push([Date.UTC(yr, 0, 1), String(yr)]);
    } else {
      const d = new Date(t0); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + 1);
      const every = spanDays > 200 ? 2 : 1;
      for (; d.getTime() <= t1; d.setUTCMonth(d.getUTCMonth() + every))
        ticks.push([d.getTime(), d.toLocaleDateString(undefined, { month: "short", year: "2-digit", timeZone: "UTC" })]);
    }
    for (const [t, text] of ticks) {
      const label = svgEl("text", { x: x(t), y: H - 6, "text-anchor": "middle" }, axis);
      label.textContent = text;
    }
    if (REF > lo && REF < hi) svgEl("line", { class: "ref", x1: m.left, x2: W - m.right, y1: y(REF), y2: y(REF) }, svg);

    let d = "";
    points.forEach((p, i) => {
      const brk = i === 0 || p.t - points[i - 1].t > GAP_MS;
      d += `${brk ? "M" : "L"}${x(p.t).toFixed(1)},${y(p.r).toFixed(1)}`;
    });
    svgEl("path", { class: "line", d }, svg);
    // Isolated points (single-match segments) still need a visible mark.
    points.forEach((p, i) => {
      const alone = (i === 0 || p.t - points[i - 1].t > GAP_MS) && (i === points.length - 1 || points[i + 1].t - p.t > GAP_MS);
      if (alone) svgEl("circle", { class: "dot", cx: x(p.t), cy: y(p.r), r: 4 }, svg);
    });

    // Crosshair + tooltip.
    const hair = svgEl("line", { class: "hair", y1: m.top, y2: m.top + ih, visibility: "hidden" }, svg);
    const dot = svgEl("circle", { class: "dot", r: 5, visibility: "hidden" }, svg);
    const tip = document.createElement("div");
    tip.className = "tooltip";
    tip.hidden = true;
    el.appendChild(tip);
    const hit = svgEl("rect", { x: m.left, y: m.top, width: iw, height: ih, fill: "transparent" }, svg);
    const ts = points.map((p) => p.t);
    const nearest = (t) => {
      let a = 0, b = ts.length - 1;
      while (b - a > 1) { const c = (a + b) >> 1; if (ts[c] < t) a = c; else b = c; }
      return Math.abs(ts[a] - t) <= Math.abs(ts[b] - t) ? a : b;
    };
    const show = (i) => {
      const p = points[i];
      const px = x(p.t), py = y(p.r);
      for (const n of [hair, dot]) n.setAttribute("visibility", "visible");
      hair.setAttribute("x1", px); hair.setAttribute("x2", px);
      dot.setAttribute("cx", px); dot.setAttribute("cy", py);
      const strong = document.createElement("strong");
      strong.textContent = Math.round(p.r);
      tip.replaceChildren(strong, document.createTextNode(`${fmtDate(p.t)} · ${p.s}`));
      tip.hidden = false;
      tip.style.left = `${Math.min(Math.max(px, 70), W - 70)}px`;
      tip.style.top = `${Math.max(py, 56)}px`;
    };
    const hide = () => { for (const n of [hair, dot]) n.setAttribute("visibility", "hidden"); tip.hidden = true; };
    hit.addEventListener("pointermove", (e) => {
      const r = svg.getBoundingClientRect();
      const t = t0 + ((e.clientX - r.left - m.left) / iw) * (t1 - t0);
      show(nearest(t));
    });
    hit.addEventListener("pointerleave", hide);
    // Keyboard: arrow keys step through matches.
    el.tabIndex = 0;
    let kb = points.length - 1;
    el.onkeydown = (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      kb = Math.min(points.length - 1, Math.max(0, kb + (e.key === "ArrowRight" ? 1 : -1)));
      show(kb);
    };
    el.onblur = hide;
  }

  document.querySelectorAll(".range button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".range button").forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      const n = btn.dataset.range;
      const keep = n === "all" ? seasons : seasons.slice(-Number(n));
      points = all.filter((p) => keep.includes(p.s));
      draw();
    });
  });
  draw();
  let timer;
  new ResizeObserver(() => { clearTimeout(timer); timer = setTimeout(draw, 100); }).observe(el);
})();
