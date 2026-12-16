/* RigMap — Tandarra offshore fleet map */
(() => {
  "use strict";

  const STATUS = {
    operating:  { label: "On contract", color: "var(--op)",    hex: "#22c55e" },
    contracted: { label: "Contract starting", color: "var(--con)", hex: "#38bdf8" },
    available:  { label: "Available",   color: "var(--avail)", hex: "#f59e0b" },
    stacked:    { label: "Stacked / idle", color: "var(--stack)", hex: "#94a3b8" },
    sold:       { label: "Sold / retired", color: "var(--sold)", hex: "#ef4444" },
    unknown:    { label: "Unverified",  color: "var(--unk)",   hex: "#a78bfa" },
  };
  const TYPES = { drillship: "Drillship", semi: "Semisubmersible", jackup: "Jackup", platform: "Platform rig" };

  // Top-down-ish silhouettes, 32x32
  const GLYPH = {
    drillship: (f, s) => `<path d="M4 18h24l-3 6H8z" fill="${f}" stroke="${s}" stroke-width="1.6"/><path d="M15 5h2l1.5 13h-5z" fill="${f}" stroke="${s}" stroke-width="1.4"/><path d="M14 10h4" stroke="${s}" stroke-width="1.2"/>`,
    semi: (f, s) => `<rect x="5" y="9" width="22" height="5" rx="1" fill="${f}" stroke="${s}" stroke-width="1.6"/><path d="M8 14v7M24 14v7" stroke="${s}" stroke-width="2.4"/><rect x="4" y="21" width="24" height="4" rx="2" fill="${f}" stroke="${s}" stroke-width="1.6"/><path d="M15 3h2l1 6h-4z" fill="${f}" stroke="${s}" stroke-width="1.2"/>`,
    jackup: (f, s) => `<path d="M7 4v24M16 4v24M25 4v24" stroke="${s}" stroke-width="2"/><path d="M5 13h22l-3 5H8z" fill="${f}" stroke="${s}" stroke-width="1.6"/><path d="M14 7h4l1 6h-6z" fill="${f}" stroke="${s}" stroke-width="1.2"/>`,
    platform: (f, s) => `<rect x="6" y="9" width="20" height="7" fill="${f}" stroke="${s}" stroke-width="1.6"/><path d="M9 16l-2 11M23 16l2 11M14 16v11M18 16v11" stroke="${s}" stroke-width="1.8"/><path d="M15 3h2l1 6h-4z" fill="${f}" stroke="${s}" stroke-width="1.2"/>`,
  };
  const glyph = (type, fill, stroke = "#0b1220", size = 32) =>
    `<svg viewBox="0 0 32 32" width="${size}" height="${size}" aria-hidden="true">${(GLYPH[type] || GLYPH.jackup)(fill, stroke)}</svg>`;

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

  const money = (n) => (n ? `$${n >= 1e6 ? (n / 1e6).toFixed(2) + "M" : Math.round(n / 1000) + "k"}` : "");
  const getJSON = (u) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
  const ago = (ts) => {
    const d = (Date.now() - Date.parse(ts)) / 36e5;
    if (!isFinite(d)) return "";
    return d < 1 ? `${Math.max(1, Math.round(d * 60))} min ago` : d < 48 ? `${Math.round(d)} h ago` : `${Math.round(d / 24)} days ago`;
  };
  const MONTHS = { jan: 0, feb: 1, mar: 2, apr: 3, may: 4, jun: 5, jul: 6, aug: 7, sep: 8, oct: 9, nov: 10, dec: 11 };
  function parseWhen(s) {
    if (!s) return null;
    const t = s.toLowerCase();
    let m = t.match(/([a-z]{3})[a-z]*\s+(\d{4})/); if (m && m[1] in MONTHS) return new Date(+m[2], MONTHS[m[1]], 15);
    m = t.match(/q([1-4])\s*(\d{4})/); if (m) return new Date(+m[2], (+m[1]) * 3 - 2, 15);
    m = t.match(/(early|mid|late)?\s*(\d{4})/); if (m) return new Date(+m[2], m[1] === "early" ? 2 : m[1] === "late" ? 10 : 6, 1);
    return null;
  }
  const monthsLeft = (end) => { const d = parseWhen(end); return d ? Math.round((d - Date.now()) / (30.44 * 864e5)) : null; };

  // ---------- state ----------
  let RIGS = [], OPS = {}, ENR = { rigs: {}, operators: {} }, AIS = {}, AIS_META = {};
  const F = { types: new Set(Object.keys(TYPES)), status: new Set(Object.keys(STATUS)), ops: new Set(), tiers: new Set(["fsr", "extended"]), country: "", q: "", sort: "name" };
  const EMBED = window.RIGMAP_EMBED || null;
  let FIELDS = null;
  const markers = {};
  let current = null;

  // ---------- map ----------
  const map = L.map("map", { worldCopyJump: true, zoomControl: false, minZoom: 2, maxZoom: 18 }).setView([15, 10], 3);
  L.control.zoom({ position: "topright" }).addTo(map);
  const base = {
    "Dark": L.layerGroup([
        L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", { maxNativeZoom: 16, maxZoom: 19, attribution: "Esri, HERE, Garmin, &copy; OpenStreetMap contributors" }),
        L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxNativeZoom: 16, maxZoom: 19 }),
      ]),
    "Ocean": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}", { maxZoom: 13, attribution: "Esri, GEBCO, NOAA" }),
    "Satellite": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxZoom: 18, attribution: "Esri, Maxar, Earthstar" }),
  };
  const seamarks = L.tileLayer("https://tiles.openseamap.org/seamark/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "OpenSeaMap" });
  if (EMBED && EMBED.land) {
    L.geoJSON(EMBED.land, { interactive: false, style: { stroke: false, fillColor: "#1a2742", fillOpacity: 1 } }).addTo(map);
    map.attributionControl.addAttribution("Land: Natural Earth");
  } else {
    base.Dark.addTo(map);
    const layersCtl = L.control.layers(base, { "Sea marks": seamarks }, { position: "topright" }).addTo(map);
    if (window.RigFields) FIELDS = RigFields.attach(map, layersCtl, { esc, wikidataOn: true, outlines: true, outlinesOn: true, wells: true, basesOn: true });
  }
  const cluster = L.markerClusterGroup({ maxClusterRadius: 38, showCoverageOnHover: false, spiderfyOnMaxZoom: true });
  map.addLayer(cluster);

  // ---------- data ----------
  function loadCSV(url) {
    return new Promise((res, rej) => Papa.parse(url, { download: true, header: true, skipEmptyLines: true, complete: (r) => res(r.data), error: rej }));
  }

  const sources = EMBED ? Promise.resolve([EMBED.rigs, EMBED.operators, EMBED.enrich, EMBED.ais, {}])
    : Promise.all([loadCSV("data/rigs.csv?" + Date.now()), getJSON("data/operators.json"), getJSON("data/enrich.json"),
               getJSON("data/ais.json"), getJSON("api/positions")]);
  sources.then(([rigs, ops, enr, ais, api]) => {
    OPS = ops; ENR = { rigs: {}, operators: {}, ...enr };
    AIS_META = { updated: ais.updated, provider: api.provider };
    const merge = (src) => Object.entries(src.positions || {}).forEach(([id, p]) => {
      if (!AIS[id] || Date.parse(p.ts) > Date.parse(AIS[id].ts)) AIS[id] = p;
    });
    merge(ais); merge(api);
    RIGS = rigs.map((r) => {
      const e = ENR.rigs[r.id] || {};
      const live = AIS[r.id];
      const lat = live ? live.lat : parseFloat(r.lat), lon = live ? live.lon : parseFloat(r.lon);
      return { ...r, dayrate: +r.dayrate_usd || 0, year: r.year, live,
        lat: isFinite(lat) ? lat : null, lon: isFinite(lon) ? lon : null,
        image: r.image || e.image || "", image_credit: r.image ? "" : e.image_credit || "", image_license: e.image_license || "", image_page: e.image_page || "",
        spec: r.spec_url || e.spec_url || "",
        search: [r.name, r.client, r.location, r.country, r.design, OPS[r.operator]?.name, r.type, r.notes].join(" ").toLowerCase() };
    });
    Object.keys(OPS).forEach((k) => F.ops.add(k));
    buildFilters(); buildLegend(); buildSources(); render();
    openFromHash();
  });

  // ---------- helpers ----------
  function logo(opId, cls = "") {
    const o = OPS[opId] || {}; const l = ENR.operators?.[opId]?.logo || (o.domain ? `https://www.google.com/s2/favicons?domain=${o.domain}&sz=128` : "");
    const ini = (o.name || "?").split(/\s+/).map((w) => w[0]).join("").slice(0, 2);
    if (!l) return `<span class="logo-fallback ${cls}" style="background:${o.color}">${esc(ini)}</span>`;
    return `<img class="${cls}" src="${esc(l)}" alt="${esc(o.name)} logo" loading="lazy" referrerpolicy="no-referrer"
      onerror="this.outerHTML='<span class=&quot;logo-fallback ${cls}&quot; style=&quot;background:${o.color}&quot;>${esc(ini)}</span>'">`;
  }
  const visible = (r) => F.tiers.has(r.tier || "fsr") && F.types.has(r.type) && F.status.has(r.status) && F.ops.has(r.operator) && (!F.country || r.country === F.country) && (!F.q || F.q.split(/\s+/).every((t) => r.search.includes(t)));

  // ---------- filters ----------
  function chip(label, pressed, html, onClick, count) {
    const b = document.createElement("button");
    b.className = "chip"; b.setAttribute("aria-pressed", pressed); b.innerHTML = `${html}${esc(label)}${count != null ? ` <small>${count}</small>` : ""}`;
    b.onclick = () => { onClick(); b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true"); render(); };
    return b;
  }
  function buildMapLayers() {
    const box = $("#f-maplayers");
    if (!box || !FIELDS) { box && box.closest("section").remove(); return; }
    [["wikidata", "Oil & gas fields", "#a3e635"], ["gem", "Oil & gas fields (Global Energy Monitor)", "#2dd4bf"], ["outlines", "Field outlines (official data)", "#2dd4bf"], ["wells", "Oil & gas wells", "#e2e8f0"], ["bases", "Supply bases & heliports", "#38bdf8"]].forEach(([k, label, col]) => {
      const lay = FIELDS[k], b = document.createElement("button");
      b.className = "chip"; b.setAttribute("aria-pressed", map.hasLayer(lay));
      b.innerHTML = `<span class="dot" style="background:${col}"></span>${label}`;
      b.onclick = async () => {
        if (map.hasLayer(lay)) map.removeLayer(lay); else {
          map.addLayer(lay);
          if (k === "wells" && map.getZoom() < 5) {
            const ix = await FIELDS.wellsIndex();
            toast("Zoom in to see wells. Available: " + Object.values((ix && ix.sets) || {}).map((s) => s.name).join(", "));
          }
        }
        b.setAttribute("aria-pressed", map.hasLayer(lay));
      };
      box.append(b);
    });
    map.on("overlayadd overlayremove", () => box.querySelectorAll(".chip").forEach((b, i) => b.setAttribute("aria-pressed", map.hasLayer(FIELDS[["wikidata", "gem", "outlines", "wells", "bases"][i]]))));
  }
  function toast(msg) {
    let t = $("#toast"); if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.append(t); }
    t.textContent = msg; t.className = "show"; clearTimeout(toast.h); toast.h = setTimeout(() => (t.className = ""), 6000);
  }
  function buildFilters() {
    buildMapLayers();
    const ft = $("#f-type"), fs = $("#f-status"), fo = $("#f-op"), ftier = $("#f-tier");
    [["fsr", "Detailed (fleet status reports)"], ["extended", "Additional fleets (limited data)"]].forEach(([k, label]) =>
      ftier.append(chip(label, true, `<span class="dot" style="background:${k === "fsr" ? "var(--accent)" : "transparent"};border:2px solid var(--accent)"></span>`,
        () => toggle(F.tiers, k), RIGS.filter((r) => (r.tier || "fsr") === k).length)));
    Object.entries(TYPES).forEach(([k, v]) => ft.append(chip(v, true, glyph(k, "#cfe3f5", "#0b1220", 16), () => toggle(F.types, k), RIGS.filter((r) => r.type === k).length)));
    Object.entries(STATUS).forEach(([k, v]) => fs.append(chip(v.label, true, `<span class="dot" style="background:${v.color}"></span>`, () => toggle(F.status, k), RIGS.filter((r) => r.status === k).length)));
    Object.entries(OPS).sort((a, b) => a[1].name.localeCompare(b[1].name)).forEach(([k, o]) => {
      const b = document.createElement("button");
      b.className = "op"; b.setAttribute("aria-pressed", "true"); b.title = o.note || o.name;
      b.innerHTML = `${logo(k)}<span>${esc(o.name)}</span><small>${RIGS.filter((r) => r.operator === k).length}</small>`;
      b.onclick = (ev) => {
        if (ev.altKey || ev.detail === 2) { F.ops.clear(); F.ops.add(k); fo.querySelectorAll(".op").forEach((x) => x.setAttribute("aria-pressed", x === b)); }
        else { toggle(F.ops, k); b.setAttribute("aria-pressed", F.ops.has(k)); }
        render();
      };
      fo.append(b);
    });
    const counts = {};
    RIGS.forEach((r) => { const c = r.country || "Undisclosed"; counts[c] = (counts[c] || 0) + 1; });
    const fc = $("#f-country");
    fc.innerHTML = `<option value="">All countries (${RIGS.length})</option>` + Object.keys(counts).sort((a, b) => (a === "Undisclosed") - (b === "Undisclosed") || a.localeCompare(b))
      .map((c) => `<option value="${esc(c)}">${esc(c)} (${counts[c]})</option>`).join("");
    fc.addEventListener("change", () => { F.country = fc.value; render(); fitVisible(); });
    $("#reset").onclick = () => {
      F.types = new Set(Object.keys(TYPES)); F.status = new Set(Object.keys(STATUS)); F.ops = new Set(Object.keys(OPS)); F.tiers = new Set(["fsr", "extended"]); F.country = ""; F.q = "";
      fc.value = ""; $("#q").value = ""; document.querySelectorAll(".chip,.op").forEach((b) => b.setAttribute("aria-pressed", "true"));
      render(); map.setView([15, 10], 3);
    };
    $("#q").addEventListener("input", (e) => { F.q = e.target.value.trim().toLowerCase(); render(); });
    $("#sort").addEventListener("change", (e) => { F.sort = e.target.value; renderList(RIGS.filter(visible)); });
    $("#toggle-panel").onclick = () => $("#panel").classList.toggle("open");
  }
  const toggle = (set, k) => (set.has(k) ? set.delete(k) : set.add(k));

  function buildLegend() {
    $("#legend").innerHTML = Object.values(STATUS).map((s) => `<span><i style="background:${s.color}"></i>${s.label}</span>`).join("") +
      `<span><i style="background:transparent;border:2px solid var(--accent2)"></i>Live AIS</span>`;
  }
  function buildSources() {
    const rows = Object.entries(OPS).map(([, o]) => o.fsr_url ? `<a href="${esc(o.fsr_url)}" target="_blank" rel="noopener">${esc(o.name)}</a> ${esc(o.fsr_date)}` : `${esc(o.name)} ${esc(o.fsr_date)}`);
    const live = Object.keys(AIS).length;
    $("#sources").innerHTML = `<b>Sources:</b> drilling contractors' public fleet status reports — ${rows.join(" · ")}.<br>
      Positions: ${live} rigs from live AIS${AIS_META.updated ? ` (updated ${ago(AIS_META.updated)})` : ""}; others approximate (region in fleet status report).
      Photos: operator sites / Wikimedia Commons. Not affiliated with any operator. <a href="https://github.com/tandarra/rigmap" target="_blank" rel="noopener">Source &amp; data</a>`;
  }

  // ---------- render ----------
  function render() {
    const vis = RIGS.filter(visible);
    cluster.clearLayers();
    const layers = [];
    vis.forEach((r) => {
      if (r.lat == null) return;
      let m = markers[r.id];
      if (!m) {
        const st = STATUS[r.status] || STATUS.unknown;
        const icon = L.divIcon({ className: "", iconSize: [30, 30], iconAnchor: [15, 15],
          html: `<div class="rig-marker${r.live ? " live" : ""}">${glyph(r.type, st.hex, OPS[r.operator]?.color || "#0b1220", 30)}</div>` });
        m = markers[r.id] = L.marker([r.lat, r.lon], { icon, title: r.name, riseOnHover: true })
          .bindTooltip(`<b>${esc(r.name)}</b><br><span style="color:#8a9ab5">${esc(OPS[r.operator]?.name)} · ${esc(r.client || st.label)}</span>`, { className: "rig-tip", direction: "top", offset: [0, -12] })
          .on("click", () => openRig(r.id));
      }
      layers.push(m);
    });
    cluster.addLayers(layers);
    renderStats(vis); renderList(vis);
    $("#count-badge").textContent = vis.length;
  }

  function fitVisible() {
    const pts = RIGS.filter(visible).filter((r) => r.lat != null).map((r) => [r.lat, r.lon]);
    if (F.country && pts.length) map.fitBounds(pts, { padding: [60, 60], maxZoom: 7 });
    else if (!F.country) map.setView([15, 10], 3);
  }

  function renderStats(vis) {
    const by = (t) => vis.filter((r) => r.type === t);
    const avg = (arr) => { const a = arr.filter((r) => r.dayrate && r.status !== "stacked"); return a.length ? money(a.reduce((s, r) => s + r.dayrate, 0) / a.length) : "—"; };
    const util = vis.length ? Math.round((vis.filter((r) => r.status === "operating").length / vis.filter((r) => r.status !== "sold").length) * 100) : 0;
    $("#stats").innerHTML = `
      <div class="stat"><b>${vis.length}</b><span>rigs shown</span></div>
      <div class="stat"><b>${util || 0}%</b><span>on contract</span></div>
      <div class="stat"><b>${vis.filter((r) => r.live).length}</b><span>live AIS</span></div>
      <div class="stat wide"><div><b>${avg(by("drillship"))}</b><span>avg drillship rate</span></div><div><b>${avg(by("semi"))}</b><span>avg semi rate</span></div><div><b>${avg(by("jackup"))}</b><span>avg jackup rate</span></div></div>`;
  }

  function renderList(vis) {
    const s = [...vis];
    if (F.sort === "dayrate") s.sort((a, b) => b.dayrate - a.dayrate || a.name.localeCompare(b.name));
    else if (F.sort === "end") s.sort((a, b) => (parseWhen(a.contract_end) || 9e15) - (parseWhen(b.contract_end) || 9e15));
    else s.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
    $("#list-count").textContent = `(${s.length})`;
    $("#list").innerHTML = s.map((r) => {
      const st = STATUS[r.status] || STATUS.unknown;
      return `<li data-id="${r.id}" class="${current === r.id ? "active" : ""}"><span class="glyph">${glyph(r.type, st.hex, OPS[r.operator]?.color, 24)}</span>
        <span class="ln"><b>${esc(r.name)}</b><span>${esc(OPS[r.operator]?.name)} · ${esc(r.client || st.label)}${r.location ? " · " + esc(r.location) : ""}</span></span>
        ${r.lat == null ? '<span class="nopos">no pos</span>' : ""}${r.dayrate ? `<span class="rate">${money(r.dayrate)}</span>` : ""}</li>`;
    }).join("");
  }
  $("#list").addEventListener("click", (e) => { const li = e.target.closest("li"); if (li) { openRig(li.dataset.id, true); $("#panel").classList.remove("open"); } });

  // ---------- detail ----------
  function openRig(id, fly) {
    const r = RIGS.find((x) => x.id === id); if (!r) return;
    current = id; history.replaceState(null, "", "#rig=" + id);
    const o = OPS[r.operator] || {}, st = STATUS[r.status] || STATUS.unknown;
    const left = monthsLeft(r.contract_end);
    const contract = r.contract_start || r.contract_end ? `${esc(r.contract_start || "?")} → ${esc(r.contract_end || "?")}${left != null && left > 0 && r.status === "operating" ? ` <span class="muted">(~${left} mo left)</span>` : ""}` : "—";
    const q = encodeURIComponent(r.name);
    const mt = r.live?.mmsi || r.mmsi ? `https://www.marinetraffic.com/en/ais/details/ships/mmsi:${r.live?.mmsi || r.mmsi}` : `https://www.marinetraffic.com/en/ais/index/search/all/keyword:${q}`;
    const vf = r.imo ? `https://www.vesselfinder.com/vessels/details/${r.imo}` : `https://www.vesselfinder.com/vessels?name=${q}`;
    const credit = r.image ? `<span class="credit">${r.image_page ? `<a href="${esc(r.image_page)}" target="_blank" rel="noopener">` : ""}Photo: ${esc(r.image_credit || o.name)}${r.image_license ? " · " + esc(r.image_license) : ""}${r.image_page ? "</a>" : ""}</span>` : "";
    const posHtml = r.live
      ? `<span class="badge live">LIVE AIS</span><span>${esc(r.live.source)} · ${ago(r.live.ts)} · ${r.live.lat.toFixed(3)}, ${r.live.lon.toFixed(3)}${r.live.sog != null ? ` · ${r.live.sog} kn` : ""}${r.live.mmsi ? ` · MMSI ${esc(r.live.mmsi)}` : ""}</span>`
      : r.pos_source === "typical" ? `<span class="badge">TYPICAL AREA</span><span>Shown in this company's typical operating area — not a reported location. Use the AIS links for the real position.</span>`
      : r.pos_source === "fixed" ? `<span class="badge">FIXED</span><span>Fixed installation position.</span>`
      : r.lat != null ? `<span class="badge">APPROX</span><span>Approximate — placed in the region stated in the ${esc(o.name)} fleet status report (${esc(o.fsr_date)}). Use the AIS links for an exact position.</span>`
      : `<span class="badge">NO POS</span><span>No location disclosed in public sources.</span>`;

    $("#detail").innerHTML = `
      <div class="hero">${r.image ? heroPhoto(r) : `<span class="ph">${glyph(r.type, st.hex, o.color, 110)}</span>${photoFinder(r)}`}${credit}
        <button class="close" aria-label="Close">×</button></div>
      <div class="dbody">
        <div class="dop">${logo(r.operator)}<span>${esc(o.name)}</span></div>
        <div class="dname">${esc(r.name)}</div>
        <div class="tags"><span class="tag status" style="background:${st.hex}">${esc(st.label)}</span><span class="tag">${esc(TYPES[r.type] || r.type)}</span>${r.design ? `<span class="tag">${esc(r.design)}</span>` : ""}</div>
        <div class="facts">
          <div class="fact"><span>Client</span><b>${esc(r.client || "—")}</b></div>
          <div class="fact"><span>Location</span><b>${esc(r.location || "—")}</b>${r.country && r.country !== "Undisclosed" && !(r.location || "").includes(r.country) ? `<br><span style="text-transform:none;letter-spacing:0;font-size:12px">${esc(r.country)}</span>` : ""}</div>
          <div class="fact full"><span>Contract</span><b>${contract}</b></div>
          <div class="fact"><span>Dayrate</span><b class="mono">${r.dayrate ? "$" + r.dayrate.toLocaleString() : "Not disclosed"}</b></div>
          <div class="fact"><span>Built</span><b>${esc(r.year || "—")}</b></div>
          <div class="fact"><span>Water depth</span><b>${r.water_depth_ft ? (+r.water_depth_ft).toLocaleString() + " ft" : "—"}</b></div>
          <div class="fact"><span>Data as of</span><b>${esc(o.fsr_date || "—")}</b></div>
        </div>
        ${r.tier === "extended" ? `<p class="note warn">Additional fleet: limited public data. Client, contract and status may be incomplete or out of date.</p>` : ""}
        ${(() => { const n = (r.notes || "").replace(/Approximate — typical operating area\.\s*/, "").replace(/Limited public data — .*$/, "").trim(); return n ? `<p class="note">${esc(n)}</p>` : ""; })()}
        <div class="pos">${posHtml}</div>
        ${r.lat != null ? `<h4 class="sec">Weather &amp; sea state now</h4><div id="wx"></div>` : ""}
        <div class="links">
          <a class="${r.spec || o.fleet_url ? "" : "disabled"}" href="${esc(r.spec || o.fleet_url || "#")}" target="_blank" rel="noopener">📄<span>${r.spec ? "Rig specs" : "Operator fleet"}<small>${esc(o.domain || "not available")}</small></span></a>
          <a class="${o.fsr_url ? "" : "disabled"}" href="${esc(o.fsr_url || "#")}" target="_blank" rel="noopener">📊<span>Fleet status<small>${o.fsr_url ? esc(o.fsr_date) : "not published"}</small></span></a>
          <a href="${mt}" target="_blank" rel="noopener">🛰️<span>MarineTraffic<small>live position</small></span></a>
          <a href="${vf}" target="_blank" rel="noopener">🧭<span>VesselFinder<small>live position</small></span></a>
          ${r.tour_url ? `<a href="${esc(r.tour_url)}" target="_blank" rel="noopener">🥽<span>Rig Tours<small>${r.tour_url.replace(/\/$/, "") === "https://rig-tours.com" ? "jackup walkthrough" : "virtual tour"}</small></span></a>` : ""}
          <a href="#rig=${r.id}" data-copy>🔗<span>Copy link<small>share this rig</small></span></a>
        </div>
      </div>`;
    $("#detail").classList.add("open"); $("#detail").setAttribute("aria-hidden", "false");
    if (r.lat != null && window.RigWeather) RigWeather.render($("#wx"), r.lat, r.lon, true);
    $("#detail .close").onclick = closeRig;
    $("#detail [data-copy]").onclick = (e) => { e.preventDefault(); navigator.clipboard?.writeText(location.href); e.currentTarget.querySelector("small").textContent = "copied ✓"; };
    document.querySelectorAll("#list li").forEach((li) => li.classList.toggle("active", li.dataset.id === id));
    if (r.lat != null && (fly || !map.getBounds().contains([r.lat, r.lon]))) {
      map.flyTo([r.lat, r.lon], Math.max(map.getZoom(), 7), { duration: 0.8 });
    }
  }
  function closeRig() {
    current = null; $("#detail").classList.remove("open"); $("#detail").setAttribute("aria-hidden", "true");
    history.replaceState(null, "", location.pathname + location.search);
    document.querySelectorAll("#list li.active").forEach((li) => li.classList.remove("active"));
  }
  function openFromHash() { const m = location.hash.match(/rig=([\w-]+)/); if (m) openRig(m[1], true); }
  window.addEventListener("hashchange", openFromHash);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeRig(); });
})();
