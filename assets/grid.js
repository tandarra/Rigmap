/* RigMap — Energy tab: live grid panel (load vs generation by country). Data: data/grid_live.json, built every ~15 min by scripts/fetch_grid.py */
(() => {
  "use strict";
  const box = document.getElementById("grid-live");
  if (!box) return;
  const FUEL = {
    Coal: "#a8a29e", Gas: "#f59e0b", Oil: "#ef4444", Hydro: "#38bdf8", Nuclear: "#a78bfa", Geothermal: "#f97316", Solar: "#facc15", Wind: "#2dd4bf",
    Biomass: "#84cc16", Waste: "#a16207", Storage: "#e879f9", Thermal: "#78716c", Other: "#94a3b8",
  };
  const SHORT = { "au-nem": "NEM", "au-wem": "WEM", gb: "GB", nz: "NZ", "us-ciso": "CAISO", "us-erco": "ERCOT", "us-nyis": "NYISO", "us-miso": "MISO",
    "us-l48": "US48", "us-pjm": "PJM", "us-swpp": "SPP", "us-isne": "ISNE", "us-soco": "SOCO", "us-tva": "TVA", "us-bpat": "BPA", "us-fpl": "FPL",
    "ca-on": "ON", "ca-qc": "QC", tw: "TW", "ca-ab": "AB", br: "BR", dk: "DK" };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (mw) => {
    if (mw == null || isNaN(mw)) return "—";
    const a = Math.abs(mw);
    if (a < 1000) return `${Math.round(mw).toLocaleString()} MW`;
    const gw = mw / 1000;
    return `${gw.toFixed(a < 10000 ? 2 : a < 100000 ? 1 : 0)} GW`;
  };
  const short = (g) => SHORT[g.id] || (g.id.startsWith("eu-") ? g.id.slice(3).toUpperCase() : g.id.toUpperCase());
  const ageMin = (g) => (Date.now() - Date.parse(g.ts)) / 60000;
  const ago = (m) => (m < 1.5 ? "just now" : m < 90 ? `${Math.round(m)} min ago` : m < 48 * 60 ? `${(m / 60).toFixed(m < 600 ? 1 : 0)} h ago` : `${Math.round(m / 1440)} days ago`);
  const stale = (g) => g.stale || ageMin(g) > 240;

  let G = [], H = {}, open = new Set(), showAll = false, country = "", layer = null;

  function load() {
    const j = (u) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    Promise.all([j("data/grid_live.json"), j("data/grid_history.json")]).then(([live, hist]) => {
      G = (live && live.grids) || [];
      H = (hist && hist.grids) || {};
      render(); badges();
    });
  }

  // ---------- pieces ----------
  function mixBar(g) {
    const f = Object.entries(g.fuels || {}).filter(([, v]) => v > 0);
    const tot = f.reduce((s, [, v]) => s + v, 0);
    if (!tot) return "";
    return `<div class="gl-mix" role="img" aria-label="Generation mix">${f.map(([k, v]) =>
      `<i style="width:${(v / tot) * 100}%;background:${FUEL[k] || FUEL.Other}" title="${esc(k)} ${fmt(v)} (${Math.round((v / tot) * 100)}%)"></i>`).join("")}</div>`;
  }
  function mixLegend(g) {
    const f = Object.entries(g.fuels || {});
    const tot = f.filter(([, v]) => v > 0).reduce((s, [, v]) => s + v, 0);
    if (!f.length) return "";
    return `<div class="gl-fuels">${f.map(([k, v]) => `<span><i style="background:${FUEL[k] || FUEL.Other}"></i>${esc(k)} <b>${fmt(v)}</b>${v > 0 && tot ? ` <small>${Math.round((v / tot) * 100)}%</small>` : v < 0 && k === "Storage" ? " <small>charging</small>" : ""}</span>`).join("")}</div>`;
  }
  function flow(g) {
    if (g.net_import == null) return "";
    const v = g.net_import;
    if (Math.abs(v) < 0.5) return `<span class="gl-flow">balanced</span>`;
    return `<span class="gl-flow ${v > 0 ? "imp" : "exp"}">${v > 0 ? "importing" : "exporting"} ${fmt(Math.abs(v))}</span>`;
  }
  function spark(g, big) {
    const pts = H[g.id];
    if (!pts || pts.length < 3) return big ? `<div class="gl-nospark">24 h history builds up as the feed runs.</div>` : "";
    const W = 300, Ht = big ? 64 : 26, t1 = Date.now() / 60000, t0 = t1 - 24 * 60;
    const vals = pts.flatMap((p) => [p[1], p[2]]).filter((v) => v != null);
    if (!vals.length) return "";
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (hi - lo < hi * 0.05) { lo -= hi * 0.03; hi += hi * 0.03; }
    const x = (t) => (((t - t0) / (t1 - t0)) * W).toFixed(1), y = (v) => (Ht - 2 - ((v - lo) / (hi - lo || 1)) * (Ht - 4)).toFixed(1);
    const line = (i) => {
      let d = "", pen = false, prev = null;
      pts.forEach((p) => {
        const v = p[i];
        if (v == null || p[0] < t0 - 30 || (prev != null && p[0] - prev > 90)) pen = false;
        if (v != null && p[0] >= t0 - 30) { d += `${pen ? "L" : "M"}${x(p[0])} ${y(v)}`; pen = true; prev = p[0]; }
      });
      return d;
    };
    const lg = line(2), ll = line(1);
    return `<svg class="gl-spark${big ? " big" : ""}" viewBox="0 0 ${W} ${Ht}" preserveAspectRatio="none" aria-label="Last 24 hours: load and generation">
      ${lg ? `<path d="${lg}" class="g"/>` : ""}${ll ? `<path d="${ll}" class="l"/>` : ""}</svg>
      ${big ? `<div class="gl-spark-k"><span><i class="l"></i>load</span><span><i class="g"></i>generation</span><span class="muted">24 h · ${fmt(lo)}–${fmt(hi)}</span></div>` : ""}`;
  }
  function srcLine(g) {
    const m = ageMin(g), s = g.source || {};
    return `<div class="gl-src${stale(g) ? " stale" : ""}">${stale(g) ? "⚠ " : ""}Reading ${esc(ago(m))} (${esc(new Date(g.ts).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }))})${g.stale ? " — latest fetch failed, showing the last good value" : ""}.
      Source: <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a> · ${esc(s.licence)}</div>`;
  }
  function card(g) {
    const notes = [g.load_note, g.gen_note, g.fuel_note, g.net_import_note, g.lag_note].filter(Boolean);
    const split = g.gen_split ? Object.entries(g.gen_split).filter(([, v]) => v != null) : [];
    const links = (g.links || []).slice().sort((a, b) => Math.abs(b.mw) - Math.abs(a.mw)).slice(0, 10);
    return `<div class="gl-card" data-id="${esc(g.id)}">
      <div class="gl-head"><b>${esc(g.name)}</b>${g.country && !g.name.includes(g.country) ? `<span class="muted">${esc(g.country)}</span>` : ""}<button class="gl-x" aria-label="Collapse">×</button></div>
      <div class="gl-big">
        <div><span>Load</span><b>${fmt(g.load)}</b></div>
        <div><span>Generation</span><b>${fmt(g.gen)}</b></div>
        <div><span>Net flow</span><b class="small">${g.net_import == null ? "—" : g.net_import > 0.5 ? `▼ ${fmt(g.net_import)}<small>import</small>` : g.net_import < -0.5 ? `▲ ${fmt(-g.net_import)}<small>export</small>` : `0<small>${g.islanded ? "islanded" : "balanced"}</small>`}</b></div>
      </div>
      ${mixBar(g)}${mixLegend(g)}
      ${split.length ? `<div class="gl-fuels">${split.map(([k, v]) => `<span>${esc(k)} <b>${fmt(v)}</b></span>`).join("")}</div>` : ""}
      ${!Object.keys(g.fuels || {}).length && !split.length ? `<div class="gl-nospark">This source gives no fuel split.</div>` : ""}
      ${spark(g, true)}
      ${links.length ? `<h4 class="sec">Interconnectors <span class="muted small">+ = into ${esc(g.name.split(" (")[0])}</span></h4><ul class="gl-links">${links.map((l) => `<li><span>${esc(l.name)}</span><b class="${l.mw > 0 ? "imp" : l.mw < 0 ? "exp" : ""}">${l.mw > 0 ? "+" : ""}${fmt(l.mw)}</b></li>`).join("")}</ul>` : ""}
      ${g.internal_links && g.internal_links.length ? `<h4 class="sec">Between regions <span class="muted small">+ = towards the second-named region</span></h4><ul class="gl-links">${g.internal_links.map((l) => `<li><span>${esc(l.name)}</span><b>${l.mw > 0 ? "+" : ""}${fmt(l.mw)}</b></li>`).join("")}</ul>` : ""}
      ${g.regions && g.regions.length ? `<h4 class="sec">Regions</h4><table class="gl-reg"><tr><th></th><th>Load</th><th>Gen</th><th>Net in</th>${g.regions.some((r) => r.price != null) ? `<th>${esc(g.price_unit || "$/MWh")}</th>` : ""}</tr>${g.regions.map((r) =>
        `<tr><td>${esc(r.id)}</td><td>${fmt(r.load)}</td><td>${fmt(r.gen)}</td><td class="${r.net_import > 0 ? "imp" : r.net_import < 0 ? "exp" : ""}">${r.net_import == null ? "—" : (r.net_import > 0 ? "+" : "") + fmt(r.net_import)}</td>${r.price != null ? `<td>${Math.round(r.price).toLocaleString()}</td>` : ""}</tr>`).join("")}</table>` : ""}
      ${notes.length ? `<details class="gl-notes"><summary>What these numbers mean</summary><ul>${notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></details>` : ""}
      ${g.check_note ? `<div class="gl-src stale">⚠ ${esc(g.check_note)}</div>` : ""}
      ${srcLine(g)}
    </div>`;
  }
  function row(g, maxLoad) {
    const v = g.load ?? g.gen ?? 0;
    return `<li class="gl-row${stale(g) ? " stale" : ""}" data-id="${esc(g.id)}" tabindex="0">
      <span class="gl-code">${esc(short(g))}</span>
      <span class="gl-mid"><b>${esc(g.name)}</b>${mixBar(g) || `<div class="gl-mix none"><i style="width:${Math.max(4, (v / maxLoad) * 100)}%"></i></div>`}</span>
      <span class="gl-num"><b>${fmt(g.load ?? g.gen)}</b><small>${g.load != null && g.gen != null ? `gen ${fmt(g.gen)}` : g.load == null ? "gen" : "load"}</small></span>
    </li>`;
  }

  // ---------- render ----------
  const matches = (g) => country && (g.names || []).includes(country);
  function inView(g) {
    const map = window.RigEnergy && window.RigEnergy.map;
    if (!map || g.lat == null) return false;
    try { return map.getBounds().contains([g.lat, g.lon]); } catch (e) { return false; }
  }
  let mvT = null, hooked = false;
  function hookMap() {
    const map = window.RigEnergy && window.RigEnergy.map;
    if (hooked || !map) return;
    hooked = true;
    map.on("moveend", () => { clearTimeout(mvT); mvT = setTimeout(() => { if (!G.some(matches)) render(); }, 250); });
  }
  function render() {
    hookMap();
    if (!G.length) { box.innerHTML = ""; return; }
    const sel = G.filter(matches);
    const newest = Math.min(...G.map(ageMin));
    let html = `<h3>Live grid <span class="hint">${G.length} grids · load vs generation · ${esc(ago(newest))}</span></h3>`;
    if (sel.length) {
      // a country with several grids (US, Canada, Australia): biggest one open, the rest as rows you can open
      const ss = sel.slice().sort((a, b) => (b.load ?? b.gen ?? 0) - (a.load ?? a.gen ?? 0)), mx = ss[0].load ?? ss[0].gen ?? 1;
      html += card(ss[0]);
      if (ss.length > 1) html += `<ul class="gl-list">${ss.slice(1).map((g) => (open.has(g.id) ? `<li class="gl-open">${card(g)}</li>` : row(g, mx))).join("")}</ul>`;
      html += `<button class="linkbtn gl-all" data-a="clear">See all ${G.length} live grids</button>`;
    } else {
      // grids on screen first (biggest first), then the rest; re-ordered as the map moves
      const big = (a, b) => (b.load ?? b.gen ?? 0) - (a.load ?? a.gen ?? 0);
      const vis = G.filter(inView).sort(big), rest = G.filter((g) => !inView(g)).sort(big), list = vis.concat(rest);
      const maxLoad = Math.max(...list.map((g) => g.load ?? g.gen ?? 0)) || 1;
      const lim = showAll ? list.length : 8;
      const li = (g) => (open.has(g.id) ? `<li class="gl-open">${card(g)}</li>` : row(g, maxLoad));
      html += `<div class="gl-src">${vis.length ? `${vis.length} in view` : "None in view"}${vis.length < G.length ? " · then the largest elsewhere" : ""}</div>`;
      html += `<ul class="gl-list">${vis.slice(0, lim).map(li).join("")}${vis.length && rest.length && lim > vis.length ? `<li class="gl-sep">Elsewhere</li>` : ""}${rest.slice(0, Math.max(0, lim - vis.length)).map(li).join("")}</ul>`;
      if (list.length > 8) html += `<button class="linkbtn gl-all" data-a="more">${showAll ? "Show fewer" : `Show all ${list.length} grids`}</button>`;
      if (country) html += `<div class="gl-src">No live feed for ${esc(country)} yet.</div>`;
    }
    box.innerHTML = html;
  }
  box.addEventListener("click", (e) => {
    const a = e.target.closest("[data-a]");
    if (a) {
      if (a.dataset.a === "more") showAll = !showAll;
      if (a.dataset.a === "clear") { const fc = document.getElementById("f-country"); if (fc) { fc.value = ""; fc.dispatchEvent(new Event("change")); } }
      render(); return;
    }
    if (e.target.closest("a, summary, details")) return;
    const x = e.target.closest(".gl-x");
    const r = e.target.closest("[data-id]");
    if (!r) return;
    const id = r.dataset.id;
    if (x) {
      open.delete(id);
      const sel = G.filter(matches).sort((a, b) => (b.load ?? b.gen ?? 0) - (a.load ?? a.gen ?? 0));
      if (sel[0] && sel[0].id === id) {   // closing the featured card clears the country filter
        const fc = document.getElementById("f-country");
        if (fc) { fc.value = ""; fc.dispatchEvent(new Event("change")); }
      }
    }
    else if (r.classList.contains("gl-row")) open.add(id);
    else return;
    render();
  });
  box.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.classList.contains("gl-row")) e.target.click(); });

  // ---------- map badges ----------
  function badges() {
    const map = window.RigEnergy && window.RigEnergy.map;
    if (!map || !window.L) return;
    if (!layer) { layer = L.layerGroup().addTo(map); map.on("zoomend moveend", badges); }
    layer.clearLayers();
    const placed = [];
    // biggest (and the filtered country) first; skip any badge that would overlap one already drawn
    G.slice().sort((a, b) => (matches(b) - matches(a)) || ((b.load ?? b.gen ?? 0) - (a.load ?? a.gen ?? 0))).forEach((g) => {
      const v = g.load ?? g.gen;
      if (g.lat == null || v == null) return;
      const pt = map.latLngToContainerPoint([g.lat, g.lon]), w = 26 + (short(g).length + fmt(v).length) * 6.2;
      if (placed.some((q) => Math.abs(q.x - pt.x) < (q.w + w) / 2 + 4 && Math.abs(q.y - pt.y) < 22)) return;
      placed.push({ x: pt.x, y: pt.y, w });
      L.marker([g.lat, g.lon], {
        icon: L.divIcon({ className: "gl-badge-wrap", html: `<span class="gl-badge${stale(g) ? " stale" : ""}"><b>${esc(short(g))}</b> ${fmt(v)}</span>`, iconSize: null }),
        keyboard: false, zIndexOffset: 500,
      }).bindTooltip(`<b>${esc(g.name)}</b><br><span style="color:#8a9ab5">load ${fmt(g.load)} · generation ${fmt(g.gen)} · ${esc(ago(ageMin(g)))}</span>`, { className: "rig-tip", direction: "top" })
        .on("click", () => {
          open.add(g.id); showAll = true; render();
          document.getElementById("panel")?.classList.add("open");
          const el = box.querySelector(`.gl-card[data-id="${CSS.escape(g.id)}"]`);
          el && el.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }).addTo(layer);
    });
  }

  // follow the energy map's country filter (it can change by select, reset button, or #country= link)
  setInterval(() => {
    const fc = document.getElementById("f-country");
    const v = fc ? fc.value : "";
    if (v !== country) { country = v; render(); badges(); }
  }, 600);
  load();
  setInterval(load, 5 * 60 * 1000);
})();
