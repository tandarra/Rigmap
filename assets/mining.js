/* RigMap — mining map: mines (Wikidata CC0 + OpenStreetMap ODbL), FIFO camps (OSM), airports (OurAirports, public domain), mining railways (OSM), export ports */
(() => {
  "use strict";
  const COMM = {
    "Iron ore": "#e0603a", Coal: "#a8a29e", Gold: "#facc15", Copper: "#f59e0b", Lithium: "#a78bfa", Nickel: "#2dd4bf", Bauxite: "#c2703d", Uranium: "#84cc16",
    "Rare earths": "#f0abfc", "Zinc / lead": "#60a5fa", Silver: "#e2e8f0", Diamonds: "#67e8f9", "Mineral sands": "#fde68a", Other: "#64748b",
  };
  const ORDER = Object.keys(COMM);
  const STATUS = { o: "Operating", p: "Proposed / developing", c: "Closed / mothballed" };
  const CAMP = "#fb7185", AIR = "#38bdf8", PORT = "#22d3ee";
  const RAIL = { "Rio Tinto": "#e11d48", BHP: "#f97316", Fortescue: "#3b82f6", "Roy Hill": "#22c55e", Aurizon: "#fbbf24", "Arc Infrastructure": "#a78bfa", ARTC: "#94a3b8",
    Vale: "#14b8a6", "QNS&L": "#f472b6", SNIM: "#eab308", Cartier: "#fb923c", LKAB: "#38bdf8", Transnet: "#ef4444" };
  const LAYERS = { mines: ["Mines", "#e0603a"], camps: ["FIFO camps", CAMP], airports: ["Airports", AIR], rail: ["Mining railways", "#f97316"], ports: ["Ports & terminals", PORT] };
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toggle = (set, k) => (set.has(k) ? set.delete(k) : set.add(k));
  const kmBetween = (a, b, c, d) => { const p = Math.PI / 180, h = Math.sin((c - a) * p / 2) ** 2 + Math.cos(a * p) * Math.cos(c * p) * Math.sin((d - b) * p / 2) ** 2; return 12742 * Math.asin(Math.min(1, Math.sqrt(h))); };
  const fmtKm = (k) => (k == null ? "—" : k < 10 ? `${k.toFixed(1)} km` : `${Math.round(k).toLocaleString()} km`);
  const MOBILE = matchMedia("(max-width:820px)").matches;

  // ---------- map ----------
  const map = L.map("map", { worldCopyJump: true, zoomControl: false, minZoom: 2, maxZoom: 18, preferCanvas: true }).setView([-21.9, 118.4], MOBILE ? 6 : 7);
  L.control.zoom({ position: "topright" }).addTo(map);
  const base = {
    Dark: L.layerGroup([
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", { maxNativeZoom: 16, maxZoom: 19, attribution: "Esri, HERE, Garmin, &copy; OpenStreetMap contributors" }),
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxNativeZoom: 16, maxZoom: 19 }),
    ]),
    Satellite: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxZoom: 18, attribution: "Esri, Maxar, Earthstar" }),
  };
  base.Dark.addTo(map);
  L.control.layers(base, {}, { position: "topright" }).addTo(map);
  map.createPane("rail"); map.getPane("rail").style.zIndex = 390;
  const railCanvas = L.canvas({ padding: 0.3, pane: "rail" }), canvas = L.canvas({ padding: 0.3 });
  const railLayer = L.layerGroup().addTo(map), dots = L.layerGroup().addTo(map), icons = L.layerGroup().addTo(map), labels = L.layerGroup().addTo(map);
  // square canvas marker for camps
  const Square = L.CircleMarker.extend({
    _updatePath() {
      const r = this._renderer;
      if (!r._drawing || this._empty()) return;
      const p = this._point, s = this._radius, ctx = r._ctx;
      ctx.beginPath(); ctx.rect(p.x - s, p.y - s, s * 2, s * 2);
      r._fillStroke(ctx, this);
    },
  });

  // ---------- data ----------
  let D = null, M = [], C = [], A = [], PO = [], RAILF = null, COMPANIES = {};
  const COMP = {};
  const F = { layers: new Set(Object.keys(LAYERS)), status: new Set(["o"]), comms: new Set(ORDER), country: "", comps: null, compQ: "", q: "" };
  const getJSON = (u) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  Promise.all([getJSON("data/mining.json"), getJSON("data/mining_companies.json")]).then(([d, comps]) => {
    if (!d) { $("#stats").innerHTML = `<div class="stat" style="grid-column:span 3"><b>—</b><span>Mining data is still being built. Try again shortly.</span></div>`; return; }
    D = d; COMPANIES = comps || {}; delete COMPANIES._note;
    const tbl = (t, i) => (i != null && i >= 0 ? d[t][i] : "");
    A = d.airports.map(([lat, lon, name, iata, icao, type, sched, ci, town], i) => ({ i, lat, lon, name, iata, icao, type, sched, country: tbl("countries", ci), town, fifo: !!(iata || sched) }));
    M = d.mines.map(([lat, lon, name, cmi, prods, status, ci, oi, wi, start, end, id, wiki, image, src, ai, ak, note], i) => {
      const op = tbl("companies", oi), own = tbl("companies", wi), comm = d.comms[cmi] || "Other";
      const cop = op ? companyOf(op) : "", cown = own ? companyOf(own) : "";
      return { kind: "mine", i, lat, lon, name, comm, prods, status, country: tbl("countries", ci), op, own, cop, cown, start, end, id, wiki, image, src, note: note || "", ap: A[ai], apkm: ak,
        score: (wiki ? 3 : 0) + (image ? 2 : 0) + (op || own ? 1 : 0) + (COMPANIES[cop] || COMPANIES[cown] ? 2 : 0) + (comm !== "Other" ? 1 : 0),
        search: `${name} ${op} ${own} ${COMP[cop]?.name || ""} ${COMP[cown]?.name || ""} ${comm} ${prods} ${tbl("countries", ci)}`.toLowerCase() };
    });
    C = d.camps.map(([lat, lon, name, oi, cap, id, ci, ai, ak], i) => {
      const op = tbl("companies", oi);
      return { kind: "camp", i, lat, lon, name, op, cop: op ? companyOf(op) : "", cap, id, country: tbl("countries", ci), ap: A[ai], apkm: ak,
        search: `${name} ${op} camp ${tbl("countries", ci)}`.toLowerCase() };
    });
    PO = d.ports.map(([lat, lon, name, what, approx], i) => ({ kind: "port", i, lat, lon, name, what, approx }));
    buildFilters(); render(); openFromHash();
    getJSON("data/mining_rail.geojson").then((g) => { RAILF = g; drawRail(); });
  });

  // ---------- companies ----------
  const slug = (t) => t.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  function companyOf(op) {
    const raw = String(op || "").trim();
    if (!raw) return "";
    const main = raw.replace(/\(.*?\)/g, "").trim().toLowerCase();
    let best = null, len = 0;
    for (const [k, c] of Object.entries(COMPANIES)) for (const a of c.aliases || []) {
      const al = a.toLowerCase();
      if ((main === al || main.startsWith(al + " ") || main.startsWith(al + ",")) && al.length > len) { best = k; len = al.length; }
    }
    const key = best || slug(raw.replace(/\(.*?\)/g, "")) || "";
    if (key && !COMP[key]) COMP[key] = best ? { ...COMPANIES[best] } : { name: raw, domain: "" };
    return key;
  }
  const hue = (t) => { let h = 0; for (const c of t) h = (h * 31 + c.charCodeAt(0)) % 360; return `hsl(${h} 45% 38%)`; };
  function logo(key, cls = "") {
    const c = COMP[key] || { name: "?" }, ini = c.name.replace(/[^A-Za-z0-9 ]/g, "").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
    const fb = `<span class="logo-fallback ${cls}" style="background:${hue(c.name)}">${esc(ini)}</span>`;
    if (!c.domain) return fb;
    return `<img class="${cls}" src="https://www.google.com/s2/favicons?domain=${esc(c.domain)}&sz=128" alt="${esc(c.name)} logo" loading="lazy" referrerpolicy="no-referrer"
      onerror="this.outerHTML='${fb.replace(/"/g, "&quot;")}'">`;
  }

  const qMatch = (s) => !F.q || F.q.split(/\s+/).every((t) => s.includes(t));
  const mineVisible = (m) => F.layers.has("mines") && F.status.has(m.status) && F.comms.has(m.comm in COMM ? m.comm : "Other") && (!F.country || m.country === F.country) &&
    (!F.comps || F.comps.has(m.cop) || F.comps.has(m.cown)) && qMatch(m.search);
  const campVisible = (c) => F.layers.has("camps") && (!F.country || c.country === F.country) && (!F.comps || F.comps.has(c.cop)) && qMatch(c.search);

  // ---------- filters ----------
  function chip(label, pressed, html, onClick, count) {
    const b = document.createElement("button");
    b.className = "chip"; b.setAttribute("aria-pressed", pressed);
    b.innerHTML = `${html}${esc(label)}${count != null ? ` <small>${count.toLocaleString()}</small>` : ""}`;
    b.onclick = (ev) => onClick(ev, b);
    return b;
  }
  const sw = (col, shape = "50%") => `<span class="dot" style="background:${col};border-radius:${shape}"></span>`;
  function buildFilters() {
    const fl = $("#f-layers"), lc = { mines: M.length, camps: C.length, airports: A.filter((a) => a.fifo).length, rail: null, ports: PO.length };
    Object.entries(LAYERS).forEach(([k, [label, col]]) => fl.append(chip(label, true, k === "rail" ? `<span class="dot" style="background:${col};border-radius:2px;height:4px;width:14px"></span>` :
      k === "camps" ? sw(col, "2px") : k === "airports" ? `<span style="font-size:13px;color:${col}">✈</span>` : k === "ports" ? `<span style="font-size:12px;color:${col}">⚓</span>` : sw(col),
    (ev, b) => { toggle(F.layers, k); b.setAttribute("aria-pressed", F.layers.has(k)); render(); drawRail(); }, lc[k])));
    const fs = $("#f-status"), sc = {};
    M.forEach((m) => (sc[m.status] = (sc[m.status] || 0) + 1));
    Object.entries(STATUS).forEach(([k, label]) => fs.append(chip(label, F.status.has(k), sw(k === "o" ? "#22c55e" : k === "p" ? "#fbbf24" : "#64748b"),
      (ev, b) => { toggle(F.status, k); b.setAttribute("aria-pressed", F.status.has(k)); render(); drawComps(); }, sc[k] || 0)));
    const fc = $("#f-comm"), counts = {};
    M.forEach((m) => (counts[m.comm] = (counts[m.comm] || 0) + 1));
    ORDER.filter((k) => counts[k]).forEach((k) => fc.append(chip(k, true, sw(COMM[k]), (ev, b) => {
      if (ev.detail === 2) { F.comms = new Set([k]); fc.querySelectorAll(".chip").forEach((x) => x.setAttribute("aria-pressed", x === b)); }
      else { toggle(F.comms, k); b.setAttribute("aria-pressed", F.comms.has(k)); }
      render(); drawComps();
    }, counts[k])));
    const cc = {}; M.forEach((m) => m.country && (cc[m.country] = (cc[m.country] || 0) + 1));
    const fco = $("#f-country");
    fco.innerHTML = `<option value="">All countries (${M.length.toLocaleString()} mines)</option>` + Object.keys(cc).sort().map((c) => `<option value="${esc(c)}">${esc(c)} (${cc[c].toLocaleString()})</option>`).join("");
    fco.onchange = () => { F.country = fco.value; render(); fit(); drawComps(); history.replaceState(null, "", F.country ? "#country=" + encodeURIComponent(F.country) : location.pathname); };
    $("#q").addEventListener("input", (e) => { F.q = e.target.value.trim().toLowerCase(); render(); });
    $("#f-op-q").addEventListener("input", (e) => { F.compQ = e.target.value.trim().toLowerCase(); drawComps(); });
    $("#toggle-panel").onclick = () => $("#panel").classList.toggle("open");
    $("#reset").onclick = () => {
      Object.assign(F, { layers: new Set(Object.keys(LAYERS)), status: new Set(["o"]), comms: new Set(ORDER), country: "", comps: null, compQ: "", q: "" });
      fco.value = ""; $("#q").value = ""; $("#f-op-q").value = "";
      [fl, fc].forEach((x) => x.querySelectorAll(".chip").forEach((b) => b.setAttribute("aria-pressed", "true")));
      fs.querySelectorAll(".chip").forEach((b, i) => b.setAttribute("aria-pressed", i === 0));
      render(); drawRail(); drawComps(); map.setView([-21.9, 118.4], MOBILE ? 6 : 7); closeDetail();
    };
    drawComps(); buildLegend();
    const S = D.sources || [];
    $("#sources").innerHTML = `<b>About this data:</b> mines from <a href="https://www.wikidata.org/" target="_blank" rel="noopener">Wikidata</a> (CC0) and
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> (ODbL, © OpenStreetMap contributors); FIFO camps and mining railways from OpenStreetMap (ODbL);
      airports from <a href="https://ourairports.com/data/" target="_blank" rel="noopener">OurAirports</a> (public domain); port positions are approximate.
      "Operating" means no closure is recorded — check the links before relying on it. Camps are found by name and tags, so some are missing and a few may be other accommodation.
      Updated ${esc(D.updated || "")}. Weather: Open-Meteo. <a href="https://github.com/tandarra/rigmap" target="_blank" rel="noopener">Source &amp; data</a>${S.length ? "" : ""}`;
  }
  let SHOW_ALL = false;
  function drawComps() {
    const n = {};
    M.filter((m) => F.status.has(m.status) && F.comms.has(m.comm) && (!F.country || m.country === F.country)).forEach((m) => {
      new Set([m.cop, m.cown].filter(Boolean)).forEach((k) => (n[k] = (n[k] || 0) + 1));
    });
    C.filter((c) => c.cop && (!F.country || c.country === F.country)).forEach((c) => (n[c.cop] = (n[c.cop] || 0) + 1));
    // known companies (with logos) first, then by number of sites
    let keys = Object.keys(n).sort((a, b) => (COMPANIES[b] ? 1 : 0) - (COMPANIES[a] ? 1 : 0) || n[b] - n[a]);
    if (F.compQ) keys = keys.filter((k) => (COMP[k]?.name || k).toLowerCase().includes(F.compQ) || (COMPANIES[k]?.aliases || []).some((a) => a.toLowerCase().includes(F.compQ)));
    const lim = SHOW_ALL || F.compQ ? Math.min(keys.length, 300) : 14, fo = $("#f-op");
    fo.innerHTML = "";
    keys.slice(0, lim).forEach((k) => {
      const b = document.createElement("button"), on = !F.comps || F.comps.has(k);
      b.className = "op"; b.setAttribute("aria-pressed", on); b.title = `${COMP[k].name} — ${n[k]} sites`;
      b.innerHTML = `${logo(k)}<span>${esc(COMP[k].name)}</span><small>${n[k]}</small>`;
      b.onclick = () => {
        if (!F.comps) F.comps = new Set([k]); else { toggle(F.comps, k); if (!F.comps.size) F.comps = null; }
        drawComps(); render(); fit();
      };
      fo.append(b);
    });
    const more = $("#f-op-more");
    more.innerHTML = (keys.length > lim ? `<button class="linkbtn" data-a="more">Show more companies</button>` : SHOW_ALL && !F.compQ ? `<button class="linkbtn" data-a="more">Show fewer</button>` : "") +
      (F.comps ? ` <button class="linkbtn" data-a="all">Show every company</button>` : "");
    more.querySelectorAll("button").forEach((b) => (b.onclick = () => { if (b.dataset.a === "all") { F.comps = null; render(); } else SHOW_ALL = !SHOW_ALL; drawComps(); }));
  }
  function buildLegend() {
    $("#legend").innerHTML = ORDER.slice(0, 8).map((k) => `<span><i style="background:${COMM[k]}"></i>${k}</span>`).join("") +
      `<span><i style="background:${CAMP};border-radius:2px"></i>FIFO camp</span><span style="color:${AIR}">✈ airport</span><span style="color:${PORT}">⚓ port</span>` +
      `<span><i style="background:#f97316;border-radius:2px;height:3px;width:14px"></i>mining rail</span>`;
  }

  // ---------- render ----------
  let VM = [], VC = [];
  const radius = (z, m) => (z <= 3 ? 2.2 : z <= 5 ? 3.4 : z <= 7 ? 5.5 : z <= 9 ? 7 : 8) + (m && m.score >= 5 ? 1 : 0);
  function render() {
    VM = M.filter(mineVisible); VC = C.filter(campVisible);
    draw();
    const byC = {};
    VM.forEach((m) => (byC[m.comm] = (byC[m.comm] || 0) + 1));
    const top = Object.entries(byC).filter(([k]) => k !== "Other").sort((a, b) => b[1] - a[1]).slice(0, 2).map(([k, v]) => `${k} ${v.toLocaleString()}`).join("<br>");
    $("#stats").innerHTML = `<div class="stat"><b>${VM.length.toLocaleString()}</b><span>mines${F.status.has("c") ? "" : " operating"}</span></div>
      <div class="stat"><b>${VC.length.toLocaleString()}</b><span>FIFO camps</span></div>
      <div class="stat"><b style="font-size:13px;line-height:1.35">${top || "—"}</b><span>top commodities</span></div>
      ${D.rail_km ? `<div class="stat wide"><div><b>${A.filter((a) => a.fifo).length.toLocaleString()}</b><span>airports with flights</span></div><div><b>${D.rail_km.toLocaleString()} km</b><span>mining &amp; heavy-haul rail</span></div><div><b>${PO.length}</b><span>export ports</span></div></div>` : ""}`;
    $("#count-badge").textContent = VM.length > 999 ? Math.round(VM.length / 1000) + "k" : VM.length;
  }
  const airIcon = (a, big) => L.divIcon({ className: "", iconSize: big ? [24, 24] : [18, 18], iconAnchor: big ? [12, 12] : [9, 9],
    html: `<div class="mn-air${big ? " big" : ""}${a.fifo ? "" : " strip"}">✈</div>` });
  const portIcon = L.divIcon({ className: "", iconSize: [22, 22], iconAnchor: [11, 11], html: `<div class="mn-port">⚓</div>` });
  function draw() {
    dots.clearLayers(); labels.clearLayers(); icons.clearLayers();
    const z = map.getZoom(), v = map.getBounds().pad(0.2);
    const inM = VM.filter((m) => v.contains([m.lat, m.lon])).sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
    const inC = VC.filter((c) => v.contains([c.lat, c.lon]));
    inM.slice().reverse().forEach((m) => {
      const col = COMM[m.comm] || COMM.Other, open = m.status === "o";
      L.circleMarker([m.lat, m.lon], { renderer: canvas, radius: radius(z, m), weight: open ? 1 : 1.4, color: open ? "#0b1220" : "#94a3b8", dashArray: open ? null : "2 2",
        fillColor: open ? col : "#475569", fillOpacity: open ? 0.9 : 0.55 })
        .bindTooltip(`<b>${esc(m.name)}</b><br><span style="color:#8a9ab5">${esc(m.comm === "Other" && m.prods ? m.prods : m.comm)} · ${esc(STATUS[m.status])}${m.op || m.own ? " · " + esc(COMP[m.cop || m.cown]?.name || m.op || m.own) : ""}</span>`, { className: "rig-tip", direction: "top" })
        .on("click", () => openMine(m.i, false)).addTo(dots);
    });
    if (z >= 5) inC.forEach((c) => new Square([c.lat, c.lon], { renderer: canvas, radius: z >= 9 ? 5 : z >= 7 ? 4 : 3, weight: 1.2, color: "#fff", fillColor: CAMP, fillOpacity: 0.95 })
      .bindTooltip(`<b>${esc(c.name)}</b><br><span style="color:#8a9ab5">FIFO / workers' camp${c.op ? " · " + esc(COMP[c.cop]?.name || c.op) : ""}${c.cap ? ` · ${c.cap.toLocaleString()} beds` : ""}</span>`, { className: "rig-tip", direction: "top" })
      .on("click", () => openCamp(c.i, false)).addTo(dots));
    if (F.layers.has("airports") && z >= 5) {
      const inA = A.filter((a) => (a.fifo || z >= 8) && (z >= 7 || a.type !== "S" || a.sched) && v.contains([a.lat, a.lon]) && (!F.country || a.country === F.country || z >= 7));
      inA.slice(0, 600).forEach((a) => {
        const big = a.type === "L" || a.type === "M" || !!a.sched;
        L.marker([a.lat, a.lon], { icon: airIcon(a, big), zIndexOffset: 500, keyboard: false })
          .bindTooltip(`<b>${esc(a.name)}</b><br><span style="color:#8a9ab5">${esc([a.iata, a.icao].filter(Boolean).join(" / "))}${a.sched ? " · scheduled flights" : ""}${a.town ? " · " + esc(a.town) : ""}</span>`, { className: "rig-tip", direction: "top" })
          .on("click", () => openAirport(a.i, false)).addTo(icons);
        if (a.iata && (big || z >= 8)) L.tooltip({ permanent: true, direction: "right", className: "wd-label mn-iata", offset: [10, 0], interactive: false }).setLatLng([a.lat, a.lon]).setContent(esc(a.iata)).addTo(labels);
      });
    }
    if (F.layers.has("ports")) PO.forEach((p) => L.marker([p.lat, p.lon], { icon: portIcon, zIndexOffset: 400, keyboard: false })
      .bindTooltip(`<b>${esc(p.name)}</b><br><span style="color:#8a9ab5">${esc(p.what)}</span>`, { className: "rig-tip", direction: "top" })
      .on("click", () => openPort(p.i)).addTo(icons));
    if (z >= 7) inM.filter((m) => z >= 8 || m.score >= 5).slice(0, z >= 8 ? 80 : 40).forEach((m) => L.tooltip({ permanent: true, direction: "right", className: "wd-label", offset: [radius(z, m) + 2, 0], interactive: false })
      .setLatLng([m.lat, m.lon]).setContent(esc(m.name)).addTo(labels));
    if (z >= 9) inC.slice(0, 60).forEach((c) => L.tooltip({ permanent: true, direction: "right", className: "wd-label mn-camp-l", offset: [7, 0], interactive: false })
      .setLatLng([c.lat, c.lon]).setContent(esc(c.name)).addTo(labels));
    $("#list-count").textContent = `(${inM.length.toLocaleString()} in view${inC.length ? ` · ${inC.length} camps` : ""})`;
    $("#list").innerHTML = inM.slice(0, 150).map((m) => `<li data-i="${m.i}"><span class="glyph"><span class="dot" style="display:inline-block;width:14px;height:14px;border-radius:50%;background:${m.status === "o" ? COMM[m.comm] : "#475569"}"></span></span>
      <span class="ln"><b>${m.cop || m.cown ? logo(m.cop || m.cown) : ""}${esc(m.name)}</b><span>${m.status !== "o" ? "Closed · " : ""}${esc(m.comm)} · ${esc(COMP[m.cop || m.cown]?.name || m.op || m.own || "operator not recorded")} · ${esc(m.country)}</span></span>
      <span class="rate">${m.ap && m.ap.iata ? esc(m.ap.iata) : ""}</span></li>`).join("") +
      inC.slice(0, 30).map((c) => `<li data-c="${c.i}"><span class="glyph"><span class="dot" style="display:inline-block;width:12px;height:12px;border-radius:2px;background:${CAMP};border:1px solid #fff"></span></span>
      <span class="ln"><b>${esc(c.name)}</b><span>FIFO camp · ${esc(COMP[c.cop]?.name || c.op || "operator not recorded")}${c.cap ? ` · ${c.cap.toLocaleString()} beds` : ""}</span></span><span class="rate">${c.ap && c.ap.iata ? esc(c.ap.iata) : ""}</span></li>`).join("");
  }
  function drawRail() {
    railLayer.clearLayers();
    if (!RAILF || !F.layers.has("rail")) return;
    const z = map.getZoom();
    L.geoJSON(RAILF, { renderer: railCanvas, interactive: true,
      style: (f) => ({ color: RAIL[f.properties.o] || "#cbd5e1", weight: z <= 4 ? 2 : z <= 6 ? 3 : z <= 9 ? 4 : 5, opacity: RAIL[f.properties.o] ? 0.9 : 0.6 }),
      onEachFeature: (f, l) => l.bindTooltip(`<b>${esc(f.properties.n || "Railway")}</b><br><span style="color:#8a9ab5">${esc(f.properties.o || "operator not recorded")}${f.properties.u ? " · " + esc(f.properties.u) : ""}</span>`, { className: "rig-tip", sticky: true }),
    }).addTo(railLayer);
  }
  let lastZ = map.getZoom();
  map.on("moveend", () => { if (!D) return; draw(); if (map.getZoom() !== lastZ) { lastZ = map.getZoom(); drawRail(); } });
  $("#list").addEventListener("click", (e) => {
    const li = e.target.closest("li"); if (!li) return;
    li.dataset.c != null ? openCamp(+li.dataset.c, true) : openMine(+li.dataset.i, true);
    $("#panel").classList.remove("open");
  });
  function fit() {
    if (!(F.country || F.comps) || !(VM.length + VC.length)) return;
    const pts = VM.concat(VC);
    const q = (arr, f) => arr[Math.min(arr.length - 1, Math.max(0, Math.floor(f * (arr.length - 1))))];
    const la = pts.map((p) => p.lat).sort((a, b) => a - b), lo = pts.map((p) => p.lon).sort((a, b) => a - b), k = pts.length > 50 ? 0.02 : 0;
    map.fitBounds([[q(la, k), q(lo, k)], [q(la, 1 - k), q(lo, 1 - k)]], { padding: [40, 40], maxZoom: 9 });
  }

  // ---------- detail ----------
  const link = (href, icon, title, sub) => href ? `<a href="${esc(href)}" target="_blank" rel="noopener">${icon}<span>${esc(title)}<small>${esc(sub)}</small></span></a>` : "";
  function recordURL(id) {
    if (/^Q\d+$/.test(id)) return `https://www.wikidata.org/wiki/${id}`;
    const m = /^osm-([nwr])(\d+)$/.exec(id);
    if (m) return `https://www.openstreetmap.org/${{ n: "node", w: "way", r: "relation" }[m[1]]}/${m[2]}`;
    return /^[a-z]{2}-/.test(id) ? "https://github.com/tandarra/rigmap/blob/main/data/mines_curated.csv" : "";
  }
  const photoHTML = (src, page, credit) => `<img class="bg" src="${esc(src)}" alt="" aria-hidden="true" referrerpolicy="no-referrer" onerror="this.remove()">
    <img class="photo" src="${esc(src)}" alt="" referrerpolicy="no-referrer" onerror="this.parentNode.querySelectorAll('img').forEach(i=>i.remove())">
    ${page ? `<span class="credit"><a href="${esc(page)}" target="_blank" rel="noopener">Photo: ${esc(credit)}</a></span>` : ""}`;
  function photoFinder(name, kind) {
    const q = encodeURIComponent(name), ql = encodeURIComponent(`"${name}" ${kind}`);
    return `<div class="findphoto"><span>No free photo yet · find one:</span>
      <a href="https://www.google.com/search?tbm=isch&q=${ql}" target="_blank" rel="noopener">Google Images</a>
      <a href="https://commons.wikimedia.org/w/index.php?search=${q}&title=Special:MediaSearch&type=image" target="_blank" rel="noopener">Wikimedia</a></div>`;
  }
  const bigWord = (txt, col) => `<span class="ph" style="width:auto;height:auto;opacity:1;font:700 40px var(--display);color:${col};text-align:center;padding:0 20px">${esc(txt)}</span>`;
  const airLine = (a, k) => a ? `<b>${esc(a.name)}</b> <span class="mono" style="color:var(--accent2)">${esc(a.iata || a.icao)}</span><br><span style="text-transform:none;letter-spacing:0;font-size:12px">${fmtKm(k)} away${a.sched ? " · scheduled flights" : ""}</span>` : "—";
  function nearest(list, lat, lon, n, maxKm) {
    return list.map((x) => [kmBetween(lat, lon, x.lat, x.lon), x]).filter(([d]) => d <= maxKm).sort((a, b) => a[0] - b[0]).slice(0, n);
  }
  const navList = (rows, attr, sub) => rows.length ? `<ul class="comp">${rows.map(([d, x]) => `<li ${attr}="${x.i}" class="mn-go"><span class="dot" style="display:inline-block;width:10px;height:10px;flex:none;border-radius:${x.kind === "camp" ? "2px" : "50%"};background:${x.kind === "camp" ? CAMP : x.kind === "airport" ? AIR : COMM[x.comm] || COMM.Other}"></span>
      <span style="flex:1">${esc(x.name)}${sub ? ` <span class="muted">${esc(sub(x))}</span>` : ""}</span><span class="mono muted">${fmtKm(d)}</span></li>`).join("")}</ul>` : `<p class="muted small">None found nearby in the data.</p>`;
  function show(html, hash, lat, lon, fly) {
    history.replaceState(null, "", hash);
    const d = $("#detail");
    d.innerHTML = html;
    d.classList.add("open"); d.setAttribute("aria-hidden", "false"); d.scrollTop = 0;
    d.querySelector(".close").onclick = closeDetail;
    const cp = d.querySelector("[data-copy]");
    if (cp) cp.onclick = (e) => { e.preventDefault(); navigator.clipboard && navigator.clipboard.writeText(location.href); e.currentTarget.querySelector("small").textContent = "copied"; };
    d.querySelectorAll("[data-gm]").forEach((li) => (li.onclick = () => openMine(+li.dataset.gm, true)));
    d.querySelectorAll("[data-gc]").forEach((li) => (li.onclick = () => openCamp(+li.dataset.gc, true)));
    d.querySelectorAll("[data-ga]").forEach((li) => (li.onclick = () => openAirport(+li.dataset.ga, true)));
    window.RigWeather && RigWeather.render($("#wx"), lat, lon, false);
    if (fly) map.flyTo([lat, lon], Math.max(map.getZoom(), 9), { duration: 0.8 });
  }
  const commonLinks = (name, lat, lon, extra) => `
          ${link(`https://www.google.com/search?q=${encodeURIComponent(`"${name}" ${extra}`)}`, "🔎", "Web search", "news & operator")}
          ${link(`https://www.google.com/maps/@${lat},${lon},4000m/data=!3m1!1e3`, "🛰️", "Satellite view", "Google Maps")}
          ${link(`https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=14/${lat}/${lon}`, "🗺️", "OpenStreetMap", "site & roads")}`;
  function openMine(i, fly) {
    const m = M[i]; if (!m) return;
    const col = COMM[m.comm] || COMM.Other, ck = m.cop || m.cown, q = encodeURIComponent(m.name);
    const commons = m.image ? `https://commons.wikimedia.org/wiki/Special:FilePath/${encodeURIComponent(m.image)}?width=900` : "";
    const camps = nearest(C, m.lat, m.lon, 3, 250), gemUrl = /^https?:/.test(m.note) ? m.note : "", rec = gemUrl || recordURL(m.id);
    const yrs = m.start ? (m.end ? `${m.start}–${m.end}` : m.start) : m.end ? `closed ${m.end}` : "—";
    show(`<div class="hero" id="m-hero">${commons ? photoHTML(commons, `https://commons.wikimedia.org/wiki/File:${encodeURIComponent(m.image)}`, "Wikimedia Commons") :
        `${bigWord(m.comm === "Other" && m.prods ? m.prods.split(",")[0] : m.comm, col)}${photoFinder(m.name, "mine")}`}
        <button class="close" aria-label="Close">×</button></div>
      <div class="dbody">
        <div class="dop">${ck ? logo(ck) : ""}<span>${esc(m.op ? COMP[m.cop]?.name || m.op : "Operator not recorded")}${m.own && m.cown !== m.cop ? ` · owner ${esc(COMP[m.cown]?.name || m.own)}` : ""}</span></div>
        <div class="dname">${esc(m.name)}</div>
        <div class="tags"><span class="tag status" style="background:${m.status === "o" ? "#22c55e" : m.status === "p" ? "#b45309" : "#64748b"}">${esc(STATUS[m.status])}</span><span class="tag" style="border-color:${col}">${esc(m.comm)}</span>${m.prods ? `<span class="tag">${esc(m.prods)}</span>` : ""}</div>
        <div class="facts">
          <div class="fact"><span>Commodity</span><b>${esc(m.prods || m.comm)}</b></div>
          <div class="fact"><span>Country</span><b>${esc(m.country || "—")}</b></div>
          <div class="fact"><span>Operator</span><b>${esc(m.op || "—")}</b></div>
          <div class="fact"><span>Owner</span><b>${esc(m.own || "—")}</b></div>
          <div class="fact"><span>Opened</span><b>${esc(yrs)}</b></div>
          <div class="fact"><span>Status</span><b>${m.status === "o" ? (m.src >= 6 ? "Operating" : "Operating <span class='muted'>(no closure recorded)</span>") : esc(STATUS[m.status])}</b></div>
          <div class="fact full"><span>Closest airport for FIFO</span><b>${airLine(m.ap, m.apkm)}</b></div>
        </div>
        ${m.note && !gemUrl ? `<p class="note">${esc(m.note)}</p>` : ""}
        <p class="note">Source: ${m.src === 0 ? `<a href="${esc(rec)}" target="_blank" rel="noopener">Wikidata</a> (CC0)` : m.src === 6 ? `<a href="${esc(rec)}" target="_blank" rel="noopener">RigMap curated list</a> — corrections welcome` : m.src === 7 ? `<a href="${esc(rec)}" target="_blank" rel="noopener">Global Energy Monitor</a> (CC BY 4.0)` : `<a href="${esc(rec)}" target="_blank" rel="noopener">OpenStreetMap</a> (ODbL)`}, record ${esc(m.id)}.${m.src >= 6 ? "" : " Volunteer-maintained — operator, owner and status may be out of date."}</p>
        <h4 class="sec">Nearest FIFO camps</h4>${navList(camps, "data-gc", (c) => c.op ? COMP[c.cop]?.name || c.op : "")}
        <h4 class="sec">Weather now</h4><div id="wx"></div>
        <h4 class="sec">Verify &amp; explore</h4>
        <div class="links">
          ${link(m.wiki ? `https://en.wikipedia.org/wiki/${encodeURIComponent(m.wiki).replace(/%2F/g, "/")}` : `https://en.wikipedia.org/w/index.php?search=${q}`, "📚", "Wikipedia", m.wiki ? "article" : "search")}
          ${link(rec, "📄", m.src === 0 ? "Wikidata" : m.src === 6 ? "RigMap list" : m.src === 7 ? "GEM wiki" : "OpenStreetMap", "source record")}
          ${commonLinks(m.name, m.lat, m.lon, `mine ${COMP[ck]?.name || m.op || ""}`)}
          ${m.ap ? `<a href="#" data-ga="${m.ap.i}" class="mn-go">✈️<span>${esc(m.ap.iata || m.ap.icao)} airport<small>${fmtKm(m.apkm)} away</small></span></a>` : ""}
          <a href="#mine=${esc(encodeURIComponent(m.id))}" data-copy>🔗<span>Copy link<small>share this mine</small></span></a>
        </div>
      </div>`, "#mine=" + encodeURIComponent(m.id), m.lat, m.lon, fly);
    $("#detail").querySelectorAll("a[data-ga]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); openAirport(+a.dataset.ga, true); }));
    if (!commons && m.wiki) {
      fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(m.wiki)}`).then((r) => (r.ok ? r.json() : null)).then((w) => {
        const src = w && (w.thumbnail?.source || w.originalimage?.source), h = $("#m-hero");
        if (src && h && location.hash === "#mine=" + encodeURIComponent(m.id) && !/map|locator|logo|flag|\.svg/i.test(src)) {
          h.querySelector(".ph")?.remove(); h.querySelector(".findphoto")?.remove();
          h.insertAdjacentHTML("afterbegin", photoHTML(src, w.content_urls?.desktop?.page || "", "Wikipedia"));
        }
      }).catch(() => {});
    }
  }
  function openCamp(i, fly) {
    const c = C[i]; if (!c) return;
    const mines = nearest(M.filter((m) => m.status === "o"), c.lat, c.lon, 5, 150), rec = recordURL(c.id);
    show(`<div class="hero" style="height:150px">${bigWord("FIFO camp", CAMP)}<button class="close" aria-label="Close">×</button></div>
      <div class="dbody">
        <div class="dop">${c.cop ? logo(c.cop) : ""}<span>${esc(c.op ? COMP[c.cop]?.name || c.op : "Operator not recorded")}</span></div>
        <div class="dname">${esc(c.name)}</div>
        <div class="tags"><span class="tag status" style="background:${CAMP}">Workers' accommodation</span>${c.country ? `<span class="tag">${esc(c.country)}</span>` : ""}</div>
        <div class="facts">
          <div class="fact"><span>Operator</span><b>${esc(c.op || "—")}</b></div>
          <div class="fact"><span>Beds</span><b class="mono">${c.cap ? c.cap.toLocaleString() : "not tagged"}</b></div>
          <div class="fact full"><span>Closest airport for FIFO</span><b>${airLine(c.ap, c.apkm)}</b></div>
          <div class="fact full"><span>Nearest mine</span><b>${mines[0] ? `${esc(mines[0][1].name)} <span class="muted">${fmtKm(mines[0][0])}</span>` : "none within 150 km in the data"}</b></div>
        </div>
        <p class="note">Source: <a href="${esc(rec)}" target="_blank" rel="noopener">OpenStreetMap</a> (ODbL), ${esc(c.id)}. Found by its name and tags — check before relying on it.</p>
        <h4 class="sec">Mines nearby</h4>${navList(mines, "data-gm", (m) => m.comm)}
        <h4 class="sec">Weather now</h4><div id="wx"></div>
        <h4 class="sec">Verify &amp; explore</h4>
        <div class="links">
          ${link(rec, "📄", "OpenStreetMap record", "source")}
          ${commonLinks(c.name, c.lat, c.lon, "camp accommodation")}
          <a href="#camp=${esc(encodeURIComponent(c.id))}" data-copy>🔗<span>Copy link<small>share this camp</small></span></a>
        </div>
      </div>`, "#camp=" + encodeURIComponent(c.id), c.lat, c.lon, fly);
  }
  function openAirport(i, fly) {
    const a = A[i]; if (!a) return;
    const mines = nearest(M.filter((m) => m.status === "o"), a.lat, a.lon, 400, 150), camps = nearest(C, a.lat, a.lon, 200, 150);
    const byC = {}; mines.forEach(([, m]) => (byC[m.comm] = (byC[m.comm] || 0) + 1));
    const code = a.iata || a.icao;
    show(`<div class="hero" style="height:150px">${bigWord(code || "✈", AIR)}<button class="close" aria-label="Close">×</button></div>
      <div class="dbody">
        <div class="dop"><span>${esc(a.town || "")}${a.town && a.country ? ", " : ""}${esc(a.country)}</span></div>
        <div class="dname">${esc(a.name)}</div>
        <div class="tags"><span class="tag status" style="background:${AIR}">${a.type === "L" ? "Large airport" : a.type === "M" ? "Medium airport" : "Small airport / airstrip"}</span>${a.sched ? `<span class="tag">Scheduled flights</span>` : ""}</div>
        <div class="facts">
          <div class="fact"><span>IATA</span><b class="mono">${esc(a.iata || "—")}</b></div>
          <div class="fact"><span>ICAO</span><b class="mono">${esc(a.icao || "—")}</b></div>
          <div class="fact"><span>Mines within 150 km</span><b>${mines.length.toLocaleString()}</b></div>
          <div class="fact"><span>Camps within 150 km</span><b>${camps.length.toLocaleString()}</b></div>
          ${Object.keys(byC).length ? `<div class="fact full"><span>Mix</span><b>${Object.entries(byC).sort((x, y) => y[1] - x[1]).slice(0, 5).map(([k, n]) => `${esc(k)} ${n}`).join(" · ")}</b></div>` : ""}
        </div>
        <h4 class="sec">Operating mines within 150 km</h4>${navList(mines.slice(0, 40), "data-gm", (m) => m.comm)}${mines.length > 40 ? `<p class="muted small">+ ${mines.length - 40} more</p>` : ""}
        <h4 class="sec">Weather now</h4><div id="wx"></div>
        <h4 class="sec">Verify &amp; explore</h4>
        <div class="links">
          ${link(`https://ourairports.com/airports/${encodeURIComponent(a.icao || a.iata)}/`, "📄", "OurAirports", "runways & frequencies")}
          ${code ? link(`https://www.flightradar24.com/data/airports/${encodeURIComponent((a.iata || a.icao).toLowerCase())}`, "🛫", "Flightradar24", "arrivals & departures") : ""}
          ${commonLinks(a.name, a.lat, a.lon, "airport")}
        </div>
      </div>`, "#airport=" + encodeURIComponent(code || i), a.lat, a.lon, fly);
  }
  function openPort(i) {
    const p = PO[i]; if (!p) return;
    const mines = nearest(M.filter((m) => m.status === "o"), p.lat, p.lon, 10, 400);
    show(`<div class="hero" style="height:150px">${bigWord("⚓ Export port", PORT)}<button class="close" aria-label="Close">×</button></div>
      <div class="dbody">
        <div class="dname">${esc(p.name)}</div>
        <div class="tags"><span class="tag status" style="background:${PORT}">Mining port / terminal</span></div>
        <div class="facts"><div class="fact full"><span>Ships</span><b>${esc(p.what)}</b></div></div>
        <p class="note">Position is approximate (curated list).</p>
        <h4 class="sec">Operating mines within 400 km</h4>${navList(mines, "data-gm", (m) => m.comm)}
        <h4 class="sec">Weather now</h4><div id="wx"></div>
        <h4 class="sec">Verify &amp; explore</h4>
        <div class="links">${link(`https://en.wikipedia.org/w/index.php?search=${encodeURIComponent(p.name.split(" (")[0] + " port")}`, "📚", "Wikipedia", "search")}
          ${link(`https://www.marinetraffic.com/en/ais/home/centerx:${p.lon}/centery:${p.lat}/zoom:11`, "🚢", "MarineTraffic", "ships in port")}
          ${commonLinks(p.name, p.lat, p.lon, "port")}</div>
      </div>`, "#port=" + i, p.lat, p.lon, true);
  }
  window.addEventListener("hashchange", () => D && openFromHash());
  function closeDetail() { $("#detail").classList.remove("open"); history.replaceState(null, "", location.pathname); }
  function openFromHash() {
    const m = location.hash.match(/(mine|camp|airport|country)=([^&]+)/);
    if (!m) return;
    const v = decodeURIComponent(m[2]);
    if (m[1] === "mine") { const x = M.find((r) => r.id === v); if (x) { if (!F.status.has(x.status)) { F.status.add(x.status); $("#f-status").querySelectorAll(".chip").forEach((b, k) => b.setAttribute("aria-pressed", F.status.has(Object.keys(STATUS)[k]))); render(); } openMine(x.i, true); } }
    else if (m[1] === "camp") { const x = C.find((r) => r.id === v); if (x) openCamp(x.i, true); }
    else if (m[1] === "airport") { const x = A.find((r) => r.iata === v || r.icao === v); if (x) openAirport(x.i, true); }
    else { $("#detail").classList.remove("open"); F.country = v; $("#f-country").value = v; render(); fit(); drawComps(); }
  }
})();
