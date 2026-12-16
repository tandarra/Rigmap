/* RigMap — production, LNG & pipeline map */
(() => {
  "use strict";
  const EMBED = window.RIGMAP_EMBED || null;

  const TYPES = {
    fpso: ["FPSO", "floating"], fso: ["FSO", "floating"], flng: ["FLNG", "floating"], fsru: ["FSRU", "floating"],
    cpf: ["Production semi / CPF", "floating"], semi: ["Production semi", "floating"], tlp: ["TLP", "floating"], spar: ["Spar", "floating"],
    platform: ["Fixed platform", "fixed"], lng_plant: ["LNG plant", "onshore"], gas_plant: ["Gas plant", "onshore"],
    cpp: ["Compressor / CPP", "onshore"], terminal: ["Terminal", "onshore"], hub: ["Gas hub", "onshore"],
    petrochem: ["Petrochemical / refinery", "onshore"], storage: ["Gas storage", "onshore"], regas: ["LNG import terminal", "onshore"],
  };
  const STATUS = {
    producing: { label: "Operating", hex: "#22c55e" }, construction: { label: "Under construction", hex: "#38bdf8" },
    planned: { label: "Planned / pre-FID", hex: "#f59e0b" }, decommissioning: { label: "Decommissioning", hex: "#f97316" },
    decommissioned: { label: "Decommissioned", hex: "#94a3b8" }, idle: { label: "Idle / mothballed", hex: "#eab308" }, unknown: { label: "Unverified", hex: "#a78bfa" },
    cancelled: { label: "Cancelled / shelved", hex: "#475569" },
  };
  const DEFAULT_STATUS = () => new Set(Object.keys(STATUS).filter((k) => k !== "cancelled"));   // cancelled / shelved projects: off until asked for
  const PRODUCT = { gas: "#f59e0b", condensate: "#f472b6", oil: "#a3e635", products: "#60a5fa" };

  const G = {
    ship: (f, s) => `<path d="M3 17h26l-3 7H6z" fill="${f}" stroke="${s}" stroke-width="1.6"/><rect x="8" y="11" width="14" height="6" fill="${f}" stroke="${s}" stroke-width="1.3"/><path d="M24 17V8" stroke="${s}" stroke-width="2"/>`,
    lngship: (f, s) => `<path d="M3 18h26l-3 6H6z" fill="${f}" stroke="${s}" stroke-width="1.6"/><circle cx="10" cy="15" r="3.4" fill="${f}" stroke="${s}" stroke-width="1.3"/><circle cx="17" cy="15" r="3.4" fill="${f}" stroke="${s}" stroke-width="1.3"/><circle cx="24" cy="15" r="3.4" fill="${f}" stroke="${s}" stroke-width="1.3"/>`,
    semi: (f, s) => `<rect x="5" y="8" width="22" height="7" rx="1" fill="${f}" stroke="${s}" stroke-width="1.6"/><path d="M8 15v7M24 15v7" stroke="${s}" stroke-width="2.4"/><rect x="4" y="21" width="24" height="4" rx="2" fill="${f}" stroke="${s}" stroke-width="1.6"/>`,
    spar: (f, s) => `<rect x="8" y="6" width="16" height="7" fill="${f}" stroke="${s}" stroke-width="1.6"/><rect x="12" y="13" width="8" height="14" rx="3" fill="${f}" stroke="${s}" stroke-width="1.6"/>`,
    platform: (f, s) => `<rect x="5" y="7" width="22" height="8" fill="${f}" stroke="${s}" stroke-width="1.6"/><path d="M8 15l-2 12M24 15l2 12M14 15v12M18 15v12" stroke="${s}" stroke-width="1.8"/>`,
    plant: (f, s) => `<rect x="3" y="14" width="26" height="12" rx="1" fill="${f}" stroke="${s}" stroke-width="1.6"/><circle cx="10" cy="11" r="5" fill="${f}" stroke="${s}" stroke-width="1.5"/><circle cx="22" cy="11" r="5" fill="${f}" stroke="${s}" stroke-width="1.5"/>`,
    cpp: (f, s) => `<rect x="5" y="9" width="22" height="16" rx="2" fill="${f}" stroke="${s}" stroke-width="1.6"/><circle cx="16" cy="17" r="4.5" fill="none" stroke="${s}" stroke-width="1.8"/><path d="M16 12.5v9M11.5 17h9" stroke="${s}" stroke-width="1.2"/>`,
    hub: (f, s) => `<path d="M16 4l12 12-12 12L4 16z" fill="${f}" stroke="${s}" stroke-width="1.8"/>`,
  };
  const SHAPE = { fpso: "ship", fso: "ship", flng: "lngship", fsru: "lngship", cpf: "semi", semi: "semi", tlp: "semi", spar: "spar",
    platform: "platform", lng_plant: "plant", gas_plant: "plant", terminal: "plant", cpp: "cpp", hub: "hub", petrochem: "plant", storage: "cpp", regas: "plant" };
  const glyph = (type, fill, stroke = "#0b1220", size = 28) => `<svg viewBox="0 0 32 32" width="${size}" height="${size}" aria-hidden="true">${G[SHAPE[type] || "platform"](fill, stroke)}</svg>`;

  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // no free photo on file: offer photo searches (links only — those photos belong to their owners)
  function photoFinder(r) {
    const q = encodeURIComponent(r.name), kind = { drillship: "drillship", jackup: "jack-up rig", semi: "semi-submersible", fpso: "FPSO", platform: "platform" }[r.type] || "";
    const ql = encodeURIComponent(`"${r.name}" ${kind}`.trim());
    return `<div class="findphoto"><span>No free photo yet · find one:</span>
      <a href="https://www.google.com/search?tbm=isch&q=${ql}" target="_blank" rel="noopener">Google Images</a>
      <a href="https://www.shipspotting.com/photos/gallery?shipName=${q}" target="_blank" rel="noopener">ShipSpotting</a>
      <a href="https://commons.wikimedia.org/w/index.php?search=${q}&title=Special:MediaSearch&type=image" target="_blank" rel="noopener">Wikimedia</a></div>`;
  }
  // whole photo, centred, over a blurred copy of itself (no cropping)
  const heroPhoto = (r) => `<img class="bg" src="${esc(r.image)}" alt="" aria-hidden="true" referrerpolicy="no-referrer" onerror="this.remove()"><img class="photo" src="${esc(r.image)}" alt="${esc(r.name)}" referrerpolicy="no-referrer" onerror="this.parentNode.querySelectorAll('img').forEach(i=>i.remove())">`;

  const getJSON = (u) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const ago = (ts) => { const d = (Date.now() - Date.parse(ts)) / 36e5; return !isFinite(d) ? "" : d < 1 ? `${Math.max(1, Math.round(d * 60))} min ago` : d < 48 ? `${Math.round(d)} h ago` : `${Math.round(d / 24)} days ago`; };
  const loadCSV = (url) => new Promise((res, rej) => Papa.parse(url, { download: true, header: true, skipEmptyLines: true, complete: (r) => res(r.data), error: rej }));

  let COMPANIES = {}, COMP = {}, FAC = [], PROJ = {}, PIPES = null, AIS = {}, OFF = {}, ENR = { facilities: {} }, WELLS = null, OPEN = null, GEMLNG = null, GASP = null, RF = null;
  const F = { comps: null, compQ: "", types: new Set(Object.keys(TYPES)), status: DEFAULT_STATUS(), country: "", project: "", q: "",
    layers: new Set(["facilities", "pipelines", "fields", "gemlng", "gasplants", "gemfields"]) };
  // where each facility comes from: hand-curated country folders, or one of the open datasets merged in below
  const LAYER_OF = { gem: "gemlng", gp: "gasplants" };
  const markers = {};
  const GEMF_COUNT = () => null;

  // ---------- map ----------
  const map = L.map("map", { worldCopyJump: true, zoomControl: false, minZoom: 2, maxZoom: 18, preferCanvas: true }).setView([0, 125], 3);
  L.control.zoom({ position: "topright" }).addTo(map);
  if (EMBED && EMBED.land) {
    L.geoJSON(EMBED.land, { interactive: false, style: { stroke: false, fillColor: "#1a2742", fillOpacity: 1 } }).addTo(map);
    map.attributionControl.addAttribution("Land: Natural Earth");
  } else {
    const base = {
      "Dark": L.layerGroup([
        L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", { maxNativeZoom: 16, maxZoom: 19, attribution: "Esri, HERE, Garmin, &copy; OpenStreetMap contributors" }),
        L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxNativeZoom: 16, maxZoom: 19 }),
      ]),
      "Satellite": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxZoom: 18, attribution: "Esri, Maxar, Earthstar" }),
      "Ocean": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}", { maxZoom: 13, attribution: "Esri, GEBCO, NOAA" }),
    };
    base.Dark.addTo(map);
    const layersCtl = L.control.layers(base, { "Sea marks": L.tileLayer("https://tiles.openseamap.org/seamark/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "OpenSeaMap" }) }, { position: "topright" }).addTo(map);
    if (window.RigFields) RF = RigFields.attach(map, layersCtl, { esc, basesOn: true, gemOn: true });
  }
  const cluster = L.markerClusterGroup({ maxClusterRadius: 30, showCoverageOnHover: false, disableClusteringAtZoom: 8 });
  const fieldLayer = L.layerGroup(), pipeLayer = L.layerGroup(), wellLayer = L.layerGroup(), openLayer = L.layerGroup();
  map.addLayer(fieldLayer); map.addLayer(cluster); map.addLayer(pipeLayer);

  // ---------- data ----------
  const src = EMBED ? Promise.resolve([EMBED.facilities, EMBED.projects, EMBED.pipelines, EMBED.ais, EMBED.offloading, EMBED.enrich, EMBED.companies, EMBED.gemLng, EMBED.gasPlants])
    : Promise.all([loadCSV("data/facilities.csv?" + Date.now()), getJSON("data/projects.json"), getJSON("data/pipelines.geojson"),
                   getJSON("data/ais.json"), getJSON("data/offloading.json"), getJSON("data/enrich.json"), getJSON("data/companies.json"),
                   getJSON("data/gem_lng.json"), getJSON("data/gas_plants.json")]);
  // GEM LNG terminals -> facility rows (one per terminal per status; trains rolled up)
  function gemRows(g) {
    if (!g || !g.rows) return [];
    const ix = Object.fromEntries(g.columns.map((c, i) => [c, i]));
    return g.rows.map((a) => {
      const v = (k) => a[ix[k]], kind = v("kind"), cap = v("cap_mtpa"), fsru = kind === "fsru";
      return { id: v("id"), name: v("name"), type: kind, status: v("status"), operator: v("operator") || "", owner: v("owner") || "", field: "",
        country: v("country"), lat: v("lat"), lon: v("lon"), start_year: v("start") || "", water_depth_m: "",
        capacity: cap ? `${cap} Mtpa ${kind === "lng_plant" || kind === "flng" ? "liquefaction" : "regasification"}` : "",
        notes: [fsru ? `Floating storage & regasification unit${v("vessel") ? " (" + v("vessel") + ")" : ""}` : kind === "flng" ? `Floating LNG${v("vessel") ? " (" + v("vessel") + ")" : ""}` : "",
          [v("location"), v("state")].filter(Boolean).join(", "), v("parent") ? "Parents: " + v("parent") : "", v("fid") ? "FID: " + v("fid") : "",
          v("cost_usd") ? `Cost ~US$${(v("cost_usd") / 1e9).toFixed(1)} bn` : "", v("other_names") ? "Also: " + v("other_names") : "",
          v("accuracy") === "approximate" ? "Position approximate (GEM)" : ""].filter(Boolean).join(" · "),
        src: "gem", gem: { wiki: [v("wiki")], units: v("units"), release: g.release }, srcInfo: g.source };
    });
  }
  // gas processing plants & production facilities (EIA, NRCan/NACEI, OpenStreetMap)
  const GP_TYPE = { gas_plant: "gas_plant", cpf: "cpp", compressor: "cpp", terminal: "terminal", refinery: "petrochem", platform: "platform" };
  function gasRows(g) {
    if (!g || !g.rows) return [];
    return g.rows.map(([lat, lon, name, op, status, cap, country, state, si, ref, kind], i) => {
      const s = g.sources[si] || {}, osm = /^[nwr]\d+$/.test(ref || "");
      return { id: "gp-" + (osm ? ref : i), name, type: GP_TYPE[kind] || "gas_plant", status: status || "producing", operator: op || "", owner: "", field: "",
        country, lat, lon, start_year: "", water_depth_m: "", capacity: cap || "", notes: [state, osm ? "" : ref ? "Data: " + ref : ""].filter(Boolean).join(" · "),
        src: "gp", srcInfo: { ...s, href: osm ? OSM_URL(ref) : s.url } };
    });
  }
  src.then(([fac, proj, pipes, ais, off, enr, comps, gemLng, gasP]) => {
    GEMLNG = gemLng; GASP = gasP;
    COMPANIES = Object.fromEntries(Object.entries(comps || {}).filter(([k]) => !k.startsWith("_")));
    (proj || []).forEach((p) => (PROJ[p.id] = p));
    PIPES = pipes || { features: [] }; AIS = (ais && ais.positions) || {}; OFF = off || {};
    ENR = { facilities: {}, ...(enr || {}) };
    const cur = (GEMLNG && GEMLNG.curated) || {};
    fac.forEach((r) => { if (cur[r.id]) { r.gem = { ...cur[r.id], release: GEMLNG.release }; if (!r.capacity && cur[r.id].cap_mtpa) r.capacity = `${cur[r.id].cap_mtpa} Mtpa (Global Energy Monitor)`; } });
    if (GEMLNG) map.attributionControl.addAttribution("LNG terminals &amp; fields: Global Energy Monitor (CC BY 4.0)");
    if (GASP && GASP.rows) map.attributionControl.addAttribution("Gas plants: US EIA, NRCan/NACEI, © OpenStreetMap");
    FAC = fac.concat(gemRows(GEMLNG), gasRows(GASP)).map((r) => {
      const live = AIS[r.id];
      const lat = live ? live.lat : parseFloat(r.lat), lon = live ? live.lon : parseFloat(r.lon);
      const e = (ENR.facilities || {})[r.id] || {};
      const company = companyOf(r.operator);
      return { ...r, company, live, lat: isFinite(lat) ? lat : null, lon: isFinite(lon) ? lon : null, image: e.image || "", image_credit: e.image_credit || "",
        image_license: e.image_license || "", image_page: e.image_page || "", wiki: e.wiki || "", tankers: (OFF[r.id] || {}).current || [],
        search: [r.name, r.operator, COMP[company]?.name, r.owner, r.field, r.country, PROJ[r.project]?.name, TYPES[r.type]?.[0], r.notes].join(" ").toLowerCase() };
    });
    buildFilters(); buildLegend(); buildSources(); render(); drawPipes();
    const m = location.hash.match(/(fac|project|country)=([^&]+)/);
    if (m && m[1] === "country") { F.country = decodeURIComponent(m[2]); $("#f-country").value = F.country; render(); fit(); }
    else if (m) m[1] === "fac" ? openFac(m[2], true) : selectProject(m[2]);
  });

  // ---------- companies ----------
  const slug = (t) => t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  function companyOf(op) {
    const raw = String(op || "").trim();
    if (!raw) return "unknown";
    const main = raw.split(" / ")[0].replace(/\(.*?\)/g, "").trim().toLowerCase();
    let best = null, len = 0;
    for (const [k, c] of Object.entries(COMPANIES)) for (const a of c.aliases || []) {
      const al = a.toLowerCase();
      if ((main === al || main.startsWith(al + " ")) && al.length > len) { best = k; len = al.length; }
    }
    const key = best || slug(raw.replace(/\(.*?\)/g, "").split(" / ")[0]) || "unknown";
    if (!COMP[key]) COMP[key] = best ? { ...COMPANIES[best] } : { name: raw.replace(/\s*\(verify\)/i, "").split(" / ")[0] || "Unknown", domain: "" };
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

  const visible = (r) => F.layers.has(LAYER_OF[r.src] || "facilities") && (!F.comps || F.comps.has(r.company)) && F.types.has(r.type) && F.status.has(r.status || "unknown") &&
    (!F.country || r.country === F.country) && (!F.project || r.project === F.project) && (!F.q || F.q.split(/\s+/).every((t) => r.search.includes(t)));

  // ---------- filters ----------
  function chip(label, pressed, html, onClick, count) {
    const b = document.createElement("button");
    b.className = "chip"; b.setAttribute("aria-pressed", pressed);
    b.innerHTML = `${html}${esc(label)}${count != null ? ` <small>${count}</small>` : ""}`;
    b.onclick = () => { onClick(); b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true"); render(); };
    return b;
  }
  const toggle = (set, k) => (set.has(k) ? set.delete(k) : set.add(k));
  function buildFilters() {
    const fl = $("#f-layer");
    [["facilities", "Catalogued assets", FAC.filter((r) => !r.src).length], ["gemlng", "LNG terminals (Global Energy Monitor)", FAC.filter((r) => r.src === "gem").length],
     ["gasplants", "Gas plants & processing (EIA · NRCan · OSM)", FAC.filter((r) => r.src === "gp").length], ["gemfields", "Oil & gas fields (Global Energy Monitor)", GEMF_COUNT()], ["pipelines", "Pipelines", PIPES.features.length], ["fields", "Field outlines", null], ["hcfields", "Oil & gas reservoirs (open data)", null], ["open", "All platforms (open data)", null], ["opendc", "Decommissioned & removed (open data)", null], ["owells", "Oil & gas wells (open data)", null], ["wells", "QLD CSG wells", null]].forEach(([k, l, n]) => {
      const b = chip(l, F.layers.has(k), `<span class="dot" style="background:${k === "pipelines" ? PRODUCT.gas : k === "wells" ? "#fde68a" : k === "open" ? "#94a3b8" : k === "opendc" ? "#f97316" : k === "fields" ? "transparent;border:1.5px dashed #7dd3fc" : k === "hcfields" ? "linear-gradient(90deg,#a3e635 50%,#f59e0b 50%)" : k === "owells" ? "#e2e8f0" : k === "gemlng" ? "#38bdf8" : k === "gasplants" ? "#fbbf24" : k === "gemfields" ? "linear-gradient(90deg,#a3e635 33%,#2dd4bf 33% 66%,#f59e0b 66%)" : "var(--accent)"}"></span>`,
        () => { toggle(F.layers, k); if (k === "gemfields" && RF) F.layers.has(k) ? RF.gem.addTo(map) : map.removeLayer(RF.gem); if (k === "pipelines") drawPipes(); if (k === "wells") toggleWells(); if (k === "open" || k === "opendc") toggleOpen(); if (k === "fields") render(); if (k === "hcfields") toggleHcFields(); if (k === "owells") drawWells(true); }, n);
      fl.append(b);
    });
    Object.entries(TYPES).forEach(([k, [label]]) => {
      const n = FAC.filter((r) => r.type === k).length;
      if (n) $("#f-type").append(chip(label, true, glyph(k, "#cfe3f5", "#0b1220", 16), () => toggle(F.types, k), n));
    });
    Object.entries(STATUS).forEach(([k, s]) => {
      const n = FAC.filter((r) => (r.status || "unknown") === k).length;
      if (n) $("#f-status").append(chip(s.label, F.status.has(k), `<span class="dot" style="background:${s.hex}"></span>`, () => toggle(F.status, k), n));
    });
    buildCompanies();
    const counts = {}; FAC.forEach((r) => (counts[r.country] = (counts[r.country] || 0) + 1));
    const fc = $("#f-country");
    fc.innerHTML = `<option value="">All countries (${FAC.length})</option>` + Object.keys(counts).sort().map((c) => `<option value="${esc(c)}">${esc(c)} (${counts[c]})</option>`).join("");
    fc.onchange = () => { F.country = fc.value; render(); fit(); };
    const fp = $("#f-project");
    fp.innerHTML = `<option value="">All projects</option>` + Object.values(PROJ).map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
    fp.onchange = () => selectProject(fp.value);
    $("#q").addEventListener("input", (e) => { F.q = e.target.value.trim().toLowerCase(); render(); });
    $("#toggle-panel").onclick = () => $("#panel").classList.toggle("open");
    $("#reset").onclick = () => {
      F.comps = null; F.compQ = ""; $("#f-op-q").value = ""; drawCompanies();
      F.types = new Set(Object.keys(TYPES)); F.status = DEFAULT_STATUS(); F.country = ""; F.project = ""; F.q = "";
      fc.value = ""; fp.value = ""; $("#q").value = "";
      document.querySelectorAll("#f-type .chip").forEach((b) => b.setAttribute("aria-pressed", "true"));
      document.querySelectorAll("#f-status .chip").forEach((b) => b.setAttribute("aria-pressed", b.textContent.startsWith(STATUS.cancelled.label) ? "false" : "true"));
      render(); drawPipes(); map.setView([0, 125], 3); closeDetail();
    };
  }
  function buildLegend() {
    $("#legend").innerHTML = Object.values(STATUS).map((s) => `<span><i style="background:${s.hex}"></i>${s.label}</span>`).join("") +
      Object.entries(PRODUCT).map(([k, c]) => `<span><i style="background:${c};border:0;border-radius:0;height:3px;width:14px"></i>${k} pipeline</span>`).join("");
  }
  let SHOW_ALL_COMPS = false;
  function buildCompanies() {
    $("#f-op-q").addEventListener("input", (e) => { F.compQ = e.target.value.trim().toLowerCase(); drawCompanies(); });
    drawCompanies();
  }
  function drawCompanies() {
    const n = {}; FAC.forEach((r) => (n[r.company] = (n[r.company] || 0) + 1));
    let keys = Object.keys(n).filter((k) => k !== "unknown").sort((a, b) => n[b] - n[a] || COMP[a].name.localeCompare(COMP[b].name));
    if (F.compQ) keys = keys.filter((k) => COMP[k].name.toLowerCase().includes(F.compQ));
    const limit = SHOW_ALL_COMPS || F.compQ ? keys.length : 14, fo = $("#f-op");
    fo.innerHTML = "";
    keys.slice(0, limit).forEach((k) => {
      const b = document.createElement("button"), on = !F.comps || F.comps.has(k);
      b.className = "op"; b.setAttribute("aria-pressed", on); b.title = COMP[k].name;
      b.innerHTML = `${logo(k)}<span>${esc(COMP[k].name)}</span><small>${n[k]}</small>`;
      b.onclick = (ev) => {
        const all = Object.keys(n);
        if (ev.detail === 2 || ev.altKey || !F.comps) { F.comps = new Set([k]); }
        else { toggle(F.comps, k); if (!F.comps.size || F.comps.size === all.length) F.comps = null; }
        drawCompanies(); render(); if (F.comps) fit();
      };
      fo.append(b);
    });
    const more = keys.length - limit;
    $("#f-op-more").innerHTML = more > 0 ? `<button class="linkbtn">Show all ${keys.length} companies</button>` : SHOW_ALL_COMPS && !F.compQ ? `<button class="linkbtn">Show fewer</button>` : "";
    $("#f-op-more").innerHTML += F.comps ? ` <button class="linkbtn" data-all="1">Show every company</button>` : "";
    $("#f-op-more").querySelectorAll("button").forEach((b) => (b.onclick = () => {
      if (b.dataset.all) { F.comps = null; render(); } else SHOW_ALL_COMPS = !SHOW_ALL_COMPS;
      drawCompanies();
    }));
  }
  function buildSources() {
    $("#sources").innerHTML = `<b>About this data:</b> facility positions are approximate (field or site location) unless marked LIVE AIS; pipeline routes are schematic.
      LNG terminals and oil &amp; gas fields: <a href="https://globalenergymonitor.org/" target="_blank" rel="noopener">Global Energy Monitor</a> (CC BY 4.0).
      Gas processing plants: US EIA (public domain), NRCan / NACEI (Open Government Licence – Canada), © OpenStreetMap contributors (ODbL).
      Project figures cite their sources on each project card. Tanker activity is inferred from AIS (see each facility). Weather: Open-Meteo.
      Not affiliated with any operator. <a href="https://github.com/tandarra/rigmap" target="_blank" rel="noopener">Source &amp; data</a>`;
  }

  // ---------- render ----------
  // ---------- field bubbles: offshore assets of the same field wrapped in a labelled circle ----------
  function drawFields(vis) {
    fieldLayer.clearLayers();
    if (!F.layers.has("fields") || map.getZoom() < 5) return;
    const groups = {};
    vis.forEach((r) => {
      if (r.lat == null || !r.field || TYPES[r.type]?.[1] === "onshore" || /basin/i.test(r.field)) return;
      (groups[r.field] = groups[r.field] || []).push(r);
    });
    Object.entries(groups).forEach(([field, rs]) => {
      const lat = rs.reduce((a, r) => a + r.lat, 0) / rs.length, lon = rs.reduce((a, r) => a + r.lon, 0) / rs.length, c = L.latLng(lat, lon);
      const far = Math.max(...rs.map((r) => c.distanceTo([r.lat, r.lon])));
      const col = PROJ[rs[0].project]?.color || "#7dd3fc";
      L.circle(c, { radius: Math.max(4000, far * 1.25 + 2500), color: col, weight: 1.4, dashArray: "5 5", opacity: 0.8, fillColor: col, fillOpacity: 0.07, interactive: false, field })
        .addTo(fieldLayer);
    });
    // labels on the top edge of each bubble, once zoomed in far enough that they don't pile up
    if (map.getZoom() >= 8) fieldLayer.eachLayer((l) => {
      const rs = groups[l.options.field] || [];
      L.tooltip({ permanent: true, direction: "top", className: "field-label", offset: [0, -2] })
        .setLatLng([l.getBounds().getNorth(), l.getLatLng().lng]).setContent(`${esc(l.options.field)} field${rs.length > 1 ? ` · ${rs.length} assets` : ""}`).addTo(fieldLayer);
    });
  }
  map.on("zoomend", () => drawFields(FAC.filter(visible)));

  function render() {
    const vis = FAC.filter(visible);
    drawFields(vis);
    cluster.clearLayers();
    cluster.addLayers(vis.filter((r) => r.lat != null).map((r) => {
      if (!markers[r.id]) {
        const st = STATUS[r.status] || STATUS.unknown, col = PROJ[r.project]?.color || "#0b1220";
        markers[r.id] = L.marker([r.lat, r.lon], { title: r.name, riseOnHover: true, icon: L.divIcon({ className: "", iconSize: [28, 28], iconAnchor: [14, 14],
          html: `<div class="rig-marker${r.live ? " live" : ""}${r.tankers.length ? " busy" : ""}">${glyph(r.type, st.hex, col, 28)}</div>` }) })
          .bindTooltip(`<b>${esc(r.name)}</b><br><span style="color:#8a9ab5">${esc(TYPES[r.type]?.[0])} · ${esc(r.operator)}${r.tankers.length ? " · 🚢 tanker alongside" : ""}</span>`, { className: "rig-tip", direction: "top", offset: [0, -10] })
          .on("click", () => openFac(r.id));
      }
      return markers[r.id];
    }));
    const km = PIPES.features.filter(pipeVisible).reduce((s, p) => s + (+p.properties.length_km || 0), 0);
    $("#stats").innerHTML = `<div class="stat"><b>${vis.length}</b><span>facilities</span></div>
      <div class="stat"><b>${Math.round(km).toLocaleString()}</b><span>km pipeline</span></div>
      ${OPEN && (F.layers.has("open") || F.layers.has("opendc")) ? `<div class="stat"><b>${(OPEN.shown || 0).toLocaleString()}</b><span>open-data ${F.layers.has("open") ? "platforms" : "decommissioned"}</span></div>` : `<div class="stat"><b>${FAC.filter((r) => r.tankers.length).length}</b><span>tankers alongside</span></div>`}`;
    $("#count-badge").textContent = vis.length;
    $("#list-count").textContent = `(${vis.length})`;
    $("#list").innerHTML = vis.sort((a, b) => a.name.localeCompare(b.name)).map((r) => {
      const st = STATUS[r.status] || STATUS.unknown;
      return `<li data-id="${r.id}"><span class="glyph">${glyph(r.type, st.hex, PROJ[r.project]?.color, 24)}</span>
        <span class="ln"><b>${logo(r.company)}${esc(r.name)}</b><span>${esc(TYPES[r.type]?.[0])} · ${esc(r.operator)} · ${esc(r.country)}</span></span>
        ${r.tankers.length ? '<span class="rate">🚢</span>' : ""}</li>`;
    }).join("");
  }
  $("#list").addEventListener("click", (e) => { const li = e.target.closest("li"); if (li) { openFac(li.dataset.id, true); $("#panel").classList.remove("open"); } });

  const pipeVisible = (p) => F.layers.has("pipelines") && (!F.project || p.properties.project === F.project);
  function drawPipes() {
    pipeLayer.clearLayers();
    PIPES.features.filter(pipeVisible).forEach((p) => {
      const pr = p.properties;
      L.geoJSON(p, { style: { color: PRODUCT[pr.product] || "#f59e0b", weight: F.project ? 4 : 2.5, opacity: 0.9, dashArray: pr.schematic ? "6 5" : null } })
        .bindTooltip(`<b>${esc(pr.name)}</b><br><span style="color:#8a9ab5">${pr.length_km ? pr.length_km + " km" : ""}${pr.diameter ? " · " + esc(pr.diameter) : ""} · ${esc(pr.product)} · schematic route</span>`, { className: "rig-tip", sticky: true })
        .on("click", () => openPipe(pr)).addTo(pipeLayer);
    });
  }

  async function toggleWells() {
    wellLayer.clearLayers();
    if (!F.layers.has("wells")) { map.removeLayer(wellLayer); return; }
    if (!WELLS) WELLS = EMBED ? EMBED.wells : await getJSON("data/wells_qld.json");
    if (!WELLS || !WELLS.wells) { alertBox("Queensland CSG well data hasn't been downloaded yet — it is fetched by the repo's “Queensland CSG wells” GitHub Action."); return; }
    const r = L.canvas({ padding: 0.5 });
    WELLS.wells.forEach(([lat, lon, name, status, company, date]) => L.circleMarker([lat, lon], { renderer: r, radius: 2, weight: 0, fillColor: "#fde68a", fillOpacity: 0.75 })
      .bindPopup(`<b>${esc(name)}</b><br>${esc(status)}${company ? " · " + esc(company) : ""}${date ? "<br>" + esc(date) : ""}<br><a href="${WELLS.source_url}" target="_blank" rel="noopener">Source: ${esc(WELLS.source)}</a>`).addTo(wellLayer));
    map.addLayer(wellLayer);
    if (map.getZoom() < 6) map.flyTo([-26.3, 149.6], 7);
  }
  const OSM_URL = (ref) => `https://www.openstreetmap.org/${{ n: "node", w: "way", r: "relation" }[ref[0]]}/${ref.slice(1)}`;
  // oil & gas wells from national registers — one file per register, loaded only when it's in view
  const WCOL = { oil: "#a3e635", gas: "#f59e0b", "oil/gas": "#2dd4bf", dry: "#64748b", other: "#a78bfa", "": "#e2e8f0" };
  const WLBL = { oil: "Oil", gas: "Gas", "oil/gas": "Oil & gas", dry: "Dry / no shows", other: "Water, injection, storage or other", "": "Not stated" };
  let WIDX = null; const WSETS = {}, owLayer = L.layerGroup(), owCanvas = L.canvas({ padding: 0.3 });
  async function drawWells(toggled) {
    if (!F.layers.has("owells")) { owLayer.clearLayers(); map.removeLayer(owLayer); return; }
    if (!WIDX) WIDX = EMBED ? EMBED.wellsIndex : await getJSON("data/wells/index.json");
    if (!WIDX || !WIDX.sets) { alertBox("The open-data well layer hasn't been built yet — it is created by the repo's “Oil & gas wells (open data)” GitHub Action."); return; }
    map.addLayer(owLayer);
    if (map.getZoom() < 5) {
      owLayer.clearLayers();
      if (toggled) alertBox("Zoom in to a country to see its wells. Available: " + Object.values(WIDX.sets).map((s) => `${s.name} (${s.count.toLocaleString()})`).join(", ") + ".");
      return;
    }
    if ($("#detail").textContent.includes("Zoom in to a country to see its wells")) closeDetail();
    const v = map.getBounds(), want = Object.entries(WIDX.sets).filter(([, s]) => v.intersects([[s.bbox[0], s.bbox[1]], [s.bbox[2], s.bbox[3]]]));
    await Promise.all(want.filter(([k]) => !WSETS[k]).map(async ([k]) => (WSETS[k] = (await getJSON(`data/wells/${k}.json`)) || { rows: [] })));
    owLayer.clearLayers();
    const pad = v.pad(0.2);
    want.forEach(([k, meta]) => (WSETS[k]?.rows || []).forEach(([lat, lon, name, status, cont, op, yr]) => {
      if (!pad.contains([lat, lon])) return;
      L.circleMarker([lat, lon], { renderer: owCanvas, radius: map.getZoom() >= 9 ? 3.2 : 2.2, weight: 0.5, color: "#0b1220", fillColor: WCOL[cont] || WCOL[""], fillOpacity: 0.9 })
        .bindPopup(`<b>${esc(name || "Unnamed well")}</b><br><span style="color:${WCOL[cont] || WCOL[""]}">● ${esc(WLBL[cont] ?? cont)}</span>${status ? "<br><i>" + esc(status) + "</i>" : ""}
          ${op ? "<br>" + esc(op) : ""}${yr ? "<br>Spudded " + esc(yr) : ""}<br><a href="${esc(meta.url)}" target="_blank" rel="noopener">Source: ${esc(meta.name)}</a><br><span style="font:11px monospace">${esc(meta.license)}</span>`)
        .addTo(owLayer);
    }));
  }
  map.on("moveend", () => F.layers.has("owells") && drawWells(false));

  // oil & gas field (reservoir) outlines from public registers
  const HC = { oil: ["Oil", "#a3e635"], gas: ["Gas", "#f59e0b"], condensate: ["Gas / condensate", "#f472b6"], "oil/gas": ["Oil & gas", "#2dd4bf"], "": ["Unspecified", "#94a3b8"] };
  map.createPane("hcPane").style.zIndex = 350;
  let HCF = null; const hcLayer = L.layerGroup();
  async function toggleHcFields() {
    hcLayer.clearLayers(); document.querySelectorAll(".hc-leg").forEach((e) => e.remove());
    if (!F.layers.has("hcfields")) { map.removeLayer(hcLayer); return; }
    if (!HCF) HCF = EMBED ? EMBED.fields : await getJSON("data/fields_open.geojson");
    if (!HCF || !HCF.features) { alertBox("The oil & gas field outline layer hasn't been built yet — it is created by the repo's “Oil & gas field outlines (open data)” GitHub Action."); return; }
    L.geoJSON(HCF, { pane: "hcPane", style: (f) => { const c = (HC[f.properties.hc] || HC[""])[1]; return { color: c, weight: 1, opacity: 0.9, fillColor: c, fillOpacity: 0.22 }; },
      onEachFeature: (f, l) => { const p = f.properties, s = HCF.sources[p.src] || {};
        l.bindPopup(`<b>${esc(p.name)}</b><br><span style="color:${(HC[p.hc] || HC[""])[1]}">■ ${esc((HC[p.hc] || HC[""])[0])}</span>${p.status ? " · " + esc(p.status) : ""}${p.operator ? "<br>" + esc(p.operator) : ""}
          <br><a href="${esc(s.url)}" target="_blank" rel="noopener">Source: ${esc(s.name)}</a><br><span style="font:11px monospace">${esc(s.license)}</span>`); } }).addTo(hcLayer);
    map.addLayer(hcLayer);
    $("#legend").insertAdjacentHTML("beforeend", Object.values(HC).slice(0, 4).map(([l, c]) => `<span class="hc-leg"><i style="background:${c};opacity:.7"></i>${l} field</span>`).join(""));
  }

  // open-data layer: one file, two switches — operating platforms, and decommissioning / removed ones
  const OPEN_CLS = { o: ["Operating / in place", "#7dd3fc"], d: ["Decommissioning / out of use", "#f97316"], x: ["Decommissioned / removed", "#94a3b8"] };
  async function toggleOpen() {
    openLayer.clearLayers();
    const wantO = F.layers.has("open"), wantD = F.layers.has("opendc");
    if (!wantO && !wantD) { map.removeLayer(openLayer); render(); return; }
    if (!OPEN) OPEN = EMBED ? EMBED.open : await getJSON("data/platforms_open.json");
    if (!OPEN || !OPEN.platforms) { alertBox("The worldwide open-data platform layer hasn't been built yet — it is created by the repo's “Worldwide platforms (open data)” GitHub Action."); return; }
    const r = L.canvas({ padding: 0.5 });
    OPEN.shown = 0;
    OPEN.platforms.forEach(([lat, lon, name, op, status, si, ref, cls = "o"]) => {
      if (cls === "o" ? !wantO : !wantD) return;
      const s = OPEN.sources[si] || {}, href = /^[nwr]\d+$/.test(ref) ? OSM_URL(ref) : ref, c = OPEN_CLS[cls] || OPEN_CLS.o;
      OPEN.shown++;
      L.circleMarker([lat, lon], { renderer: r, radius: cls === "o" ? 2.4 : 2.8, weight: 0.6, color: "#0b1220", fillColor: c[1], fillOpacity: 0.85 })
        .bindPopup(`<b>${esc(name || "Unnamed platform")}</b>${op ? "<br>" + esc(op) : ""}<br><span style="color:${c[1]}">● ${esc(c[0])}</span>${status ? "<br><i>" + esc(status) + "</i>" : ""}
          <br><a href="${esc(href)}" target="_blank" rel="noopener">Source: ${esc(s.name)}</a><br><span style="font:11px monospace">${esc(s.license)}</span>
          <br><span style="font:11px monospace">Not yet catalogued — add it to its country folder on GitHub</span>`).addTo(openLayer);
    });
    map.addLayer(openLayer);
    map.attributionControl.addAttribution("Open platforms: © OpenStreetMap contributors (ODbL), Sodir (NLOD), BOEM, EMODnet");
    render();
  }
  function alertBox(msg) { $("#detail").innerHTML = `<div class="dbody"><button class="close" aria-label="Close">×</button><p class="note warn">${esc(msg)}</p></div>`; $("#detail").classList.add("open"); $("#detail .close").onclick = closeDetail; }

  function fit() {
    const pts = FAC.filter(visible).filter((r) => r.lat != null).map((r) => [r.lat, r.lon]);
    if (F.project) PIPES.features.filter(pipeVisible).forEach((p) => p.geometry.coordinates.forEach(([lo, la]) => pts.push([la, lo])));
    const wide = innerWidth > 820;
    if ((F.country || F.project || F.comps) && pts.length) map.fitBounds(pts, { paddingTopLeft: [40, 40], paddingBottomRight: [wide && F.project ? 470 : 40, wide ? 40 : Math.round(innerHeight * 0.5)], maxZoom: 9 });
  }

  // ---------- detail ----------
  const link = (href, icon, title, sub) => href ? `<a href="${esc(href)}" target="_blank" rel="noopener">${icon}<span>${esc(title)}<small>${esc(sub)}</small></span></a>` : "";
  function verifyLinks(lat, lon, name, floating, mmsi, imo, wiki) {
    const q = encodeURIComponent(name);
    return `<div class="links">
      ${floating ? link(mmsi ? `https://www.marinetraffic.com/en/ais/details/ships/mmsi:${mmsi}` : `https://www.marinetraffic.com/en/ais/index/search/all/keyword:${q}`, "🛰️", "MarineTraffic", mmsi ? "MMSI " + mmsi : "AIS search") : ""}
      ${floating ? link(imo ? `https://www.vesselfinder.com/vessels/details/${imo}` : `https://www.vesselfinder.com/vessels?name=${q}`, "🧭", "VesselFinder", imo ? "IMO " + imo : "AIS search") : ""}
      ${lat != null ? link(`https://www.google.com/maps/@${lat},${lon},13z/data=!3m1!1e3`, "🗺️", "Satellite view", "check the position") : ""}
      ${link(wiki || `https://en.wikipedia.org/w/index.php?search=${q}`, "📚", "Wikipedia", wiki ? "article" : "search")}
    </div>`;
  }
  function tankerHTML(r) {
    const o = OFF[r.id];
    if (!["fpso", "fso", "flng", "fsru", "lng_plant", "terminal"].includes(r.type)) return "";
    if (!o) return `<h4 class="sec">Tanker activity</h4><p class="muted small">No AIS observations yet. Tanker detection runs where the map has AIS coverage (Norwegian waters via BarentsWatch, plus any provider you add). Check live traffic on MarineTraffic or VesselFinder below.</p>`;
    const row = (c, past) => {
      const mt = `https://www.marinetraffic.com/en/ais/details/ships/mmsi:${c.mmsi}`, vf = c.imo ? `https://www.vesselfinder.com/vessels/details/${c.imo}` : `https://www.vesselfinder.com/vessels?name=${encodeURIComponent(c.name || "")}`;
      return `<div class="tanker"><b>${esc(c.name || "MMSI " + c.mmsi)}</b> <span class="tag">${esc(past ? "departed " + ago(c.ended) : c.status)}</span>
        <div class="small muted">MMSI ${esc(c.mmsi)}${c.imo ? " · IMO " + esc(c.imo) : ""} · ${c.distance_km} km away · draught ${c.first_draught ?? "?"} → ${c.last_draught ?? "?"} m${c.draught_change_m != null ? ` (${c.draught_change_m > 0 ? "+" : ""}${c.draught_change_m})` : ""}${c.destination ? " · dest " + esc(c.destination) : ""}
        · first seen ${ago(c.first_seen)} · facility position ${esc(c.facility_position)}</div>
        <div class="small">Verify: <a href="${mt}" target="_blank" rel="noopener">MarineTraffic</a> · <a href="${vf}" target="_blank" rel="noopener">VesselFinder</a> · source ${esc(c.source)}</div></div>`;
    };
    return `<h4 class="sec">Tanker activity <span class="muted small">checked ${ago(o.checked)}</span></h4>
      ${o.current.length ? o.current.map((c) => row(c, false)).join("") : `<p class="muted small">No tanker alongside at the last check.</p>`}
      ${o.history.length ? `<details><summary class="small">Recent visits (${o.history.length})</summary>${o.history.map((c) => row(c, true)).join("")}</details>` : ""}
      <p class="muted small">Inferred from AIS: a tanker/LNG carrier stopped within 2 km (8 km if our facility position is approximate). Loading vs discharging is from reported draught change — crew-entered, so treat as a hint.</p>`;
  }
  // Global Energy Monitor block: units / trains with their own status, and the GEM wiki page(s)
  function gemHTML(r) {
    const g = r.gem; if (!g) return "";
    const units = (g.units || []).filter(Boolean);
    return `<h4 class="sec">Global Energy Monitor${r.src ? "" : " (matched terminal)"}</h4>
      ${g.terminals ? `<p class="muted small">${esc(g.terminals.join(" · "))}${g.cap_mtpa ? ` — operating capacity ${g.cap_mtpa} Mtpa` : ""}</p>` : ""}
      ${units.length ? `<table class="units small"><tr><th>Unit</th><th>Status</th><th>Mtpa</th><th>Start</th></tr>${units.map(([n, s, c, y]) => `<tr><td>${esc(n)}</td><td>${esc(s)}</td><td>${c ?? "—"}</td><td>${esc(y || "—")}</td></tr>`).join("")}</table>` : ""}
      <div class="links">${(g.wiki || []).filter(Boolean).map((w) => link("https://www.gem.wiki/" + w, "📘", "GEM wiki", decodeURIComponent(w).replace(/_/g, " "))).join("")}</div>
      <p class="muted small">Source: Global Energy Monitor, ${esc(g.release || "Global Gas Infrastructure Tracker")} — CC BY 4.0.</p>`;
  }
  function srcHTML(r) {
    if (!r.src) {   // hand-curated row: its own source links, plus the country folder it lives in
      const urls = String(r.sources || "").split(/\s+/).filter((u) => /^https?:\/\//.test(u)), slugc = slug(r.country || "");
      const host = (u) => { try { return new URL(u).hostname.replace("www.", ""); } catch (e) { return u; } };
      return `<h4 class="sec">Source</h4><p class="small">${urls.map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(host(u))}</a>`).join(" · ") || "<span class=\"muted\">No source link yet</span>"}
        <br><a href="https://github.com/tandarra/Rigmap/tree/main/data/countries/${esc(slugc)}" target="_blank" rel="noopener">RigMap catalogue · ${esc(r.country)}</a> <span class="muted">(CC BY 4.0 — corrections welcome)</span></p>`;
    }
    if (r.src !== "gp" || !r.srcInfo) return "";
    const s = r.srcInfo;
    return `<h4 class="sec">Source</h4><p class="small"><a href="${esc(s.href || s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a><br><span class="muted">${esc(s.license)} · not yet catalogued by hand — add it to its country folder on GitHub</span></p>`;
  }
  function projectCard(p, compact) {
    if (!p) return "";
    const comps = FAC.filter((r) => r.project === p.id), pipes = PIPES.features.filter((x) => x.properties.project === p.id);
    return `<div class="proj">
      <h4 class="sec" style="border-left:4px solid ${p.color};padding-left:8px">${esc(p.name)}</h4>
      <div class="facts">
        <div class="fact full"><span>Partners</span><b>${esc(p.partners || "—")}</b></div>
        <div class="fact full"><span>Capex</span><b class="mono">${esc(p.capex || "—")}</b></div>
        <div class="fact"><span>FID</span><b>${esc(p.fid || "—")}</b></div>
        <div class="fact"><span>Construction start</span><b>${esc(p.construction_start || "—")}</b></div>
        <div class="fact"><span>First production</span><b>${esc(p.first_production || "—")}</b></div>
        <div class="fact"><span>First export</span><b>${esc(p.first_export || "—")}</b></div>
        ${p.capacity ? `<div class="fact full"><span>Capacity</span><b>${esc(p.capacity)}</b></div>` : ""}
      </div>
      ${p.epc && p.epc.length ? `<h4 class="sec">Who built it</h4><ul class="epc">${p.epc.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}
      ${compact ? "" : `<p class="small">${esc(p.description)}</p>`}
      <h4 class="sec">How it connects</h4>
      <ul class="comp">${comps.map((r) => `<li data-fac="${r.id}">${glyph(r.type, (STATUS[r.status] || STATUS.unknown).hex, p.color, 18)} ${esc(r.name)} <span class="muted">· ${esc(TYPES[r.type]?.[0])}</span></li>`).join("")}
        ${pipes.map((x) => `<li>${`<i class="pipe" style="background:${PRODUCT[x.properties.product]}"></i>`} ${esc(x.properties.name)} <span class="muted">· ${x.properties.length_km ? x.properties.length_km + " km" : "pipeline"}</span></li>`).join("")}</ul>
      <div class="links">${(p.links || []).map((l) => link(l.url, "🔗", l.label, new URL(l.url).hostname.replace("www.", ""))).join("")}</div>
      ${p.sources && p.sources.length ? `<details><summary class="small">Sources for these figures (${p.sources.length})</summary><ul class="srcs">${p.sources.map((u) => `<li><a href="${esc(u)}" target="_blank" rel="noopener">${esc(new URL(u).hostname.replace("www.", ""))}${esc(new URL(u).pathname.slice(0, 50))}</a></li>`).join("")}</ul></details>` : ""}
    </div>`;
  }
  function showDetail(html) {
    const d = $("#detail");
    d.innerHTML = html; d.classList.add("open"); d.setAttribute("aria-hidden", "false");
    d.querySelectorAll(".close").forEach((b) => (b.onclick = closeDetail));
    d.querySelectorAll("[data-fac]").forEach((li) => (li.onclick = () => openFac(li.dataset.fac, true)));
    d.scrollTop = 0;
  }
  function closeDetail() { $("#detail").classList.remove("open"); history.replaceState(null, "", location.pathname); }

  function openFac(id, fly) {
    const r = FAC.find((x) => x.id === id); if (!r) return;
    history.replaceState(null, "", "#fac=" + id);
    const st = STATUS[r.status] || STATUS.unknown, p = PROJ[r.project], floating = TYPES[r.type]?.[1] === "floating";
    const offshore = TYPES[r.type]?.[1] !== "onshore";
    const pos = r.live ? `<span class="badge live">LIVE AIS</span><span>${esc(r.live.source)} · ${ago(r.live.ts)} · ${r.live.lat.toFixed(3)}, ${r.live.lon.toFixed(3)}</span>`
      : `<span class="badge">APPROX</span><span>Approximate ${offshore ? "field" : "site"} location (${r.lat?.toFixed(2)}, ${r.lon?.toFixed(2)}). Verify with the satellite / AIS links.</span>`;
    showDetail(`
      <div class="hero">${r.image ? heroPhoto(r) : `<span class="ph">${glyph(r.type, st.hex, p?.color, 110)}</span>${photoFinder(r)}`}
        ${r.image ? `<span class="credit"><a href="${esc(r.image_page)}" target="_blank" rel="noopener">Photo: ${esc(r.image_credit)}${r.image_license ? " · " + esc(r.image_license) : ""}</a></span>` : ""}
        <button class="close" aria-label="Close">×</button></div>
      <div class="dbody">
        <div class="dop">${logo(r.company)}<span>${esc(r.operator)}${r.owner ? " · " + esc(r.owner) : ""}</span></div>
        <div class="dname">${esc(r.name)}</div>
        <div class="tags"><span class="tag status" style="background:${st.hex}">${esc(st.label)}</span><span class="tag">${esc(TYPES[r.type]?.[0])}</span>${p ? `<span class="tag" style="border-color:${p.color}">${esc(p.name)}</span>` : ""}</div>
        <div class="facts">
          <div class="fact"><span>Field / site</span><b>${esc(r.field || "—")}</b></div>
          <div class="fact"><span>Country</span><b>${esc(r.country)}</b></div>
          <div class="fact"><span>Start-up</span><b>${esc(r.start_year || "—")}</b></div>
          <div class="fact"><span>Water depth</span><b>${r.water_depth_m ? esc(r.water_depth_m) + " m" : "—"}</b></div>
          ${r.capacity ? `<div class="fact full"><span>Capacity / size</span><b>${esc(r.capacity)}</b></div>` : ""}
        </div>
        ${r.notes ? `<p class="note">${esc(r.notes)}</p>` : ""}
        <div class="pos">${pos}</div>
        <h4 class="sec">Weather &amp; sea state now</h4><div id="wx"></div>
        ${tankerHTML(r)}
        ${gemHTML(r)}${srcHTML(r)}
        <h4 class="sec">Verify &amp; explore</h4>
        ${verifyLinks(r.lat, r.lon, r.name, floating, r.live?.mmsi || r.mmsi, r.imo, r.wiki)}
        ${p ? projectCard(p, true) : ""}
      </div>`);
    window.RigWeather && RigWeather.render($("#wx"), r.lat, r.lon, offshore);
    if (r.lat != null && fly) map.flyTo([r.lat, r.lon], Math.max(map.getZoom(), 8), { duration: 0.8 });
  }
  function openPipe(pr) {
    const p = PROJ[pr.project];
    showDetail(`<div class="dbody"><button class="close" aria-label="Close" style="position:static;float:right">×</button>
      <div class="dop"><span>${esc(pr.operator || "")}</span></div><div class="dname">${esc(pr.name)}</div>
      <div class="tags"><span class="tag" style="background:${PRODUCT[pr.product]};color:#04121f;border:0">${esc(pr.product)} pipeline</span><span class="tag">schematic route</span></div>
      <div class="facts"><div class="fact"><span>Length</span><b>${pr.length_km ? pr.length_km + " km" : "—"}</b></div><div class="fact"><span>Diameter</span><b>${esc(pr.diameter || "—")}</b></div>
        <div class="fact full"><span>Built by</span><b>${esc(pr.builder || "—")}</b></div></div>
      ${pr.note ? `<p class="note">${esc(pr.note)}</p>` : ""}
      <p class="muted small">The route is drawn through a few waypoints for illustration; it is not the surveyed alignment. Lengths and diameters come from the project sources listed below.</p>
      ${projectCard(p)}</div>`);
  }
  function selectProject(id) {
    F.project = id || ""; $("#f-project").value = F.project;
    render(); drawPipes(); fit();
    if (id && PROJ[id]) { history.replaceState(null, "", "#project=" + id); showDetail(`<div class="dbody"><button class="close" aria-label="Close" style="position:static;float:right">×</button><div class="dop"><span>${esc(PROJ[id].operator)} · ${esc(PROJ[id].country)}</span></div><div class="dname">${esc(PROJ[id].name)}</div><div class="tags"><span class="tag">${esc(PROJ[id].kind)}</span></div>${projectCard(PROJ[id])}</div>`); }
    else closeDetail();
  }
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDetail(); });
})();
