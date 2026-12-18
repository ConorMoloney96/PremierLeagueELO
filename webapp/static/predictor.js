// Head-to-head predictor: looks up precomputed probabilities.
(() => {
  const matrix = JSON.parse(document.getElementById("matrix").textContent);
  const home = document.getElementById("pred-home");
  const away = document.getElementById("pred-away");
  const out = document.getElementById("pred-result");
  const pct = (p) => `${Math.round(p * 100)}%`;

  function seg(cls, p) {
    const s = document.createElement("span");
    s.className = `seg ${cls}`;
    s.style.flexGrow = p;
    s.textContent = pct(p);
    return s;
  }
  function stat(label, p) {
    const d = document.createElement("div");
    const strong = document.createElement("strong");
    strong.textContent = pct(p);
    d.append(strong, document.createElement("br"), document.createTextNode(label));
    return d;
  }
  function update() {
    out.replaceChildren();
    const h = home.value, a = away.value;
    if (h === a) { out.textContent = "Pick two different teams."; return; }
    const [ph, pd, pa] = matrix[h][a];
    const bar = document.createElement("div");
    bar.className = "prob";
    bar.setAttribute("role", "img");
    bar.setAttribute("aria-label", `${h} win ${pct(ph)}, draw ${pct(pd)}, ${a} win ${pct(pa)}`);
    bar.append(seg("seg-home", ph), seg("seg-draw", pd), seg("seg-away", pa));
    const nums = document.createElement("div");
    nums.className = "numbers";
    const last = stat(`${a} win`, pa);
    last.style.textAlign = "right";
    const mid = stat("Draw", pd);
    mid.style.textAlign = "center";
    nums.append(stat(`${h} win`, ph), mid, last);
    out.append(bar, nums);
  }
  home.addEventListener("change", update);
  away.addEventListener("change", update);
  update();
})();
