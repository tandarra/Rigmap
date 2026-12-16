/* RigMap — shared oil & gas field layers for the drilling and production maps.
   RigFields.attach(map, layersControl, { wikidata: true|false, outlines: true|false, esc })
   - "Oil & gas fields (Wikidata)": ~6,600 fields, gas fields, refineries, LNG terminals and platforms worldwide (CC0),
     labelled by name once zoomed in, so you can see which field a rig or platform sits on.
   - "Field outlines from government registers": reservoir polygons from data/fields_open.geojson.
   - "Oil & gas fields (Global Energy Monitor)": ~7,400 GOGET field points + ~1,100 simplified outlines (CC BY 4.0),
     data/gem_fields.json and data/gem_field_outlines.json (outlines load once zoomed in to 5+).
   All load lazily the first time they are switched on. */
(() => {
  "use strict";
  const KIND = {
    field: ["Oil field", "#a3e635"], gas_field: ["Gas field", "#f59e0b"], platform: ["Platform", "#e2e8f0"], refinery: ["Refinery", "#c084fc"],
    lng: ["LNG terminal", "#38bdf8"], gas_plant: ["Gas plant", "#fbbf24"], fpso: ["FPSO", "#2dd4bf"], terminal: ["Oil terminal", "#f472b6"],
  };
  const HC = { oil: "#a3e635", gas: "#f59e0b", condensate: "#f472b6", "oil/gas": "#2dd4bf", "": "#94a3b8" };
  const esc0 = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const get = (u) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);

  function attach(map, ctl, opts = {}) {
    const esc = opts.esc || esc0, base = opts.base || "";
    if (!map.getPane("fieldPane")) map.createPane("fieldPane").style.zIndex = 380;   // above tiles, below markers
    const canvas = L.canvas({ padding: 0.3, pane: "fieldPane" });

    // ---- Wikidata points ----
    const wd = L.layerGroup(), wdLabels = L.layerGroup();
    let WD = null, wdOn = false;
    const draw = () => {
      wd.clearLayers(); wdLabels.clearLayers();
      if (!wdOn || !WD) return;
      const z = map.getZoom(), v = map.getBounds().pad(0.15);
      if (z < 3) return;
      let labels = 0;
      WD.rows.forEach(([lat, lon, name, kind, country, op, yr, qid, wiki, state]) => {
        if (!v.contains([lat, lon])) return;
        const k = KIND[kind] || KIND.field, closed = state === "closed";
        L.circleMarker([lat, lon], { renderer: canvas, pane: "fieldPane", radius: z >= 8 ? 5 : z >= 6 ? 3.5 : 2.4, weight: closed ? 1.4 : 0.8,
          color: closed ? k[1] : "#0b1220", fillColor: closed ? "transparent" : k[1], fillOpacity: closed ? 0 : 0.75 })
          .bindPopup(`<b>${esc(name || "Unnamed")}</b><br><span style="color:${k[1]}">● ${esc(k[0])}</span>${closed ? " · closed / retired" : ""}
            ${country ? "<br>" + esc(country) : ""}${op ? "<br>Operator: " + esc(op) : ""}${yr ? "<br>Since " + esc(yr) : ""}
            <br>${wiki ? `<a href="${esc(wiki)}" target="_blank" rel="noopener">Wikipedia</a> · ` : ""}<a href="https://www.wikidata.org/wiki/${esc(qid)}" target="_blank" rel="noopener">Wikidata</a>
            <br><span style="font:11px monospace">CC0 — Wikidata · not yet catalogued by RigMap</span>`)
          .addTo(wd);
        if (z >= 7 && name && labels < 160) {
          labels++;
          L.tooltip({ permanent: true, direction: "right", className: "wd-label", offset: [6, 0], interactive: false }).setLatLng([lat, lon]).setContent(esc(name)).addTo(wdLabels);
        }
      });
    };
    const wdGroup = L.layerGroup([wd, wdLabels]);
    wdGroup.on("add", async () => {
      wdOn = true;
      if (!WD) WD = (opts.embed && opts.embed.wikidata) || (await get(base + "data/wikidata_assets.json")) || { rows: [] };
      draw();
    });
    wdGroup.on("remove", () => { wdOn = false; wd.clearLayers(); wdLabels.clearLayers(); });
    map.on("moveend", draw);


    // ---- Global Energy Monitor oil & gas fields (GOGET, CC BY 4.0): points + simplified outlines, lazy-loaded ----
    const GF = { o: ["Oil field", "#a3e635"], g: ["Gas field", "#f59e0b"], og: ["Oil & gas field", "#2dd4bf"], gc: ["Gas / condensate field", "#f472b6"] };
    const GST = { operating: "Producing", discovered: "Discovered (undeveloped)", "in-development": "In development", mothballed: "Mothballed / shut in",
      abandoned: "Abandoned", decommissioning: "Decommissioning", cancelled: "Cancelled", exploration: "Exploration", "underground gas storage": "Underground gas storage", "": "Status not stated" };
    // "Prudhoe Bay Oil and Gas Field" -> "Prudhoe Bay" for map labels (full name stays in the popup)
    const shortName = (n) => String(n).replace(/^\[[^\]]*\]\s*-\s*/, "").replace(/\s+(?:(?:oil|gas|condensate|and|&|non-associated|associated)\s+)*(?:field|fields|asset|project|unit)$/i, "") || n;
    const gemG = L.layerGroup(), gemPts = L.layerGroup(), gemOl = L.layerGroup(), gemLbl = L.layerGroup();
    let GEMF = null, GEMO = null, gemOn = false, gemOlLoading = false;
    const gemPopup = (i) => {
      const [lat, lon, name, fuel, st, onoff, op, start, country, sub, prod, wiki, kind] = GEMF.rows[i], f = GF[fuel] || ["Field", "#94a3b8"], src = GEMF.source || {};
      return `<b>${esc(name)}</b>${kind === "p" ? " <small>(project)</small>" : ""}<br><span style="color:${f[1]}">● ${esc(f[0])}</span> · ${esc(GST[st] ?? st)}
        <br>${onoff === "off" ? "Offshore" : onoff === "on" ? "Onshore" : "On/offshore not stated"} · ${esc(sub ? sub + ", " : "")}${esc(country)}
        ${op ? "<br>Operator: " + esc(op) : ""}${start ? "<br>Production start: " + esc(start) : ""}${prod ? `<br><span class="small">Production: ${esc(prod)}</span>` : ""}
        <br>${wiki ? `<a href="${esc(/^https?:/.test(wiki) ? wiki : (src.wiki || "https://www.gem.wiki/") + wiki)}" target="_blank" rel="noopener">GEM wiki page</a> · ` : ""}<a href="${esc(src.url)}" target="_blank" rel="noopener">Source: Global Energy Monitor</a>
        <br><span style="font:11px monospace">CC BY 4.0 — ${esc(GEMF.release || "GOGET")}</span>`;
    };
    const drawGem = async () => {
      gemPts.clearLayers(); gemLbl.clearLayers();
      if (!gemOn || !GEMF) return;
      const z = map.getZoom(), v = map.getBounds().pad(0.15);
      let labels = 0;
      const inView = GEMF.rows.filter((r) => v.contains([r[0], r[1]])).length, labelOK = z >= 7 && (inView < 220 || z >= 10);
      GEMF.rows.forEach((r, i) => {
        const [lat, lon, name, fuel, st] = r;
        if (!v.contains([lat, lon])) return;
        const c = (GF[fuel] || ["", "#94a3b8"])[1], dead = /abandon|decommission|cancel|mothball/.test(st), undev = /discover|explor|develop/.test(st);
        L.circleMarker([lat, lon], { renderer: canvas, pane: "fieldPane", radius: z >= 8 ? 5.5 : z >= 5 ? 3.6 : 2.4, weight: undev || dead ? 1.6 : 0.8,
          color: undev || dead ? c : "#0b1220", fillColor: c, fillOpacity: dead ? 0 : undev ? 0.25 : 0.85, gi: i })
          .bindPopup(() => gemPopup(i)).addTo(gemPts);
        if (labelOK && labels < 140) { labels++; L.tooltip({ permanent: true, direction: "right", className: "wd-label", offset: [6, 0], interactive: false }).setLatLng([lat, lon]).setContent(esc(shortName(name))).addTo(gemLbl); }
      });
      if (z >= 5 && !GEMO && !gemOlLoading) {
        gemOlLoading = true;
        GEMO = (opts.embed && opts.embed.gemOutlines) || (await get(base + "data/gem_field_outlines.json")) || { outlines: [] };
        GEMO.outlines.forEach(([i, polys]) => { const c = (GF[GEMF.rows[i]?.[3]] || ["", "#94a3b8"])[1];
          L.polygon(polys, { pane: "fieldPane", renderer: canvas, color: c, weight: 1, opacity: 0.8, fillColor: c, fillOpacity: 0.12 }).bindPopup(() => gemPopup(i)).addTo(gemOl); });
      }
      if (GEMO) { if (z >= 5) gemOl.addTo(gemG); else gemG.removeLayer(gemOl); }
    };
    gemG.addLayer(gemPts); gemG.addLayer(gemLbl);
    gemG.on("add", async () => {
      gemOn = true;
      if (!GEMF) GEMF = (opts.embed && opts.embed.gemFields) || (await get(base + "data/gem_fields.json")) || { rows: [] };
      map.attributionControl.addAttribution("Fields: Global Energy Monitor (CC BY 4.0)");
      drawGem();
    });
    gemG.on("remove", () => { gemOn = false; gemPts.clearLayers(); gemLbl.clearLayers(); });
    map.on("moveend", () => gemOn && drawGem());

    // ---- reservoir outlines ----
    const ol = L.layerGroup(), olLabels = L.layerGroup();
    let OL = null, olPolys = [];
    const labelOutlines = () => {
      olLabels.clearLayers();
      if (!map.hasLayer(ol) || map.getZoom() < 7) return;
      const v = map.getBounds(); let n = 0;
      olPolys.forEach((l) => { const c = l.getBounds().getCenter();
        if (n < 120 && v.contains(c)) { n++; L.tooltip({ permanent: true, direction: "center", className: "wd-label field-name", interactive: false }).setLatLng(c).setContent(l.options.fname).addTo(olLabels); } });
    };
    map.on("moveend", labelOutlines);
    ol.on("remove", () => olLabels.clearLayers());
    ol.on("add", async () => {
      if (!OL) OL = await get(base + "data/fields_open.geojson");
      if (!OL || !OL.features || ol.getLayers().length) return;
      L.geoJSON(OL, { pane: "fieldPane", style: (f) => { const c = HC[f.properties.hc] || HC[""]; return { color: c, weight: 1, opacity: 0.85, fillColor: c, fillOpacity: 0.18 }; },
        onEachFeature: (f, l) => { const p = f.properties, s = (OL.sources || [])[p.src] || {};
          l.options.fname = esc(p.name); olPolys.push(l);
          l.bindPopup(`<b>${esc(p.name)}</b><br>${esc(p.hc || "")}${p.status ? " · " + esc(p.status) : ""}${p.operator ? "<br>" + esc(p.operator) : ""}
            <br><a href="${esc(s.url)}" target="_blank" rel="noopener">Source: ${esc(s.name)}</a>`); } }).addTo(ol);
      olLabels.addTo(map); labelOutlines();
    });

    // ---- wells from national registers (one file per register, loaded when in view) ----
    const WCOL = { oil: "#a3e635", gas: "#f59e0b", "oil/gas": "#2dd4bf", dry: "#64748b", other: "#a78bfa", "": "#e2e8f0" };
    const WLBL = { oil: "Oil", gas: "Gas", "oil/gas": "Oil & gas", dry: "Dry / no shows", other: "Water, injection, storage or other", "": "Not stated" };
    const wl = L.layerGroup(), wlDots = L.layerGroup(), WSETS = {};
    let WIDX = null;
    const drawWells = async () => {
      wlDots.clearLayers();
      if (!map.hasLayer(wl) || map.getZoom() < 5) return;
      if (!WIDX) WIDX = (await get(base + "data/wells/index.json")) || { sets: {} };
      const v = map.getBounds(), want = Object.entries(WIDX.sets || {}).filter(([, m]) => v.intersects([[m.bbox[0], m.bbox[1]], [m.bbox[2], m.bbox[3]]]));
      await Promise.all(want.filter(([k]) => !WSETS[k]).map(async ([k]) => (WSETS[k] = (await get(`${base}data/wells/${k}.json`)) || { rows: [] })));
      wlDots.clearLayers();
      const pad = v.pad(0.2), z = map.getZoom();
      want.forEach(([k, meta]) => (WSETS[k].rows || []).forEach(([lat, lon, name, status, cont, op, yr]) => {
        if (!pad.contains([lat, lon])) return;
        L.circleMarker([lat, lon], { renderer: canvas, pane: "fieldPane", radius: z >= 9 ? 3.2 : 2, weight: 0.5, color: "#0b1220", fillColor: WCOL[cont] || WCOL[""], fillOpacity: 0.9 })
          .bindPopup(`<b>${esc(name || "Unnamed well")}</b><br><span style="color:${WCOL[cont] || WCOL[""]}">● ${esc(WLBL[cont] ?? cont)}</span>${status ? "<br><i>" + esc(status) + "</i>" : ""}
            ${op ? "<br>" + esc(op) : ""}${yr ? "<br>Spudded " + esc(yr) : ""}<br><a href="${esc(meta.url)}" target="_blank" rel="noopener">Source: ${esc(meta.name)}</a><br><span style="font:11px monospace">${esc(meta.license)}</span>`)
          .addTo(wlDots);
      }));
    };
    wl.on("add", () => { wlDots.addTo(map); drawWells(); });
    wl.on("remove", () => { wlDots.clearLayers(); map.removeLayer(wlDots); });
    map.on("moveend", drawWells);

    // ---- offshore supply bases & helicopter bases ----
    const bases = L.layerGroup(), baseLabels = L.layerGroup();
    let BASES = null;
    const icon = (k) => L.divIcon({ className: "", iconSize: [22, 22], iconAnchor: [11, 11],
      html: k === "heli" ? `<div class="base-ico heli" title="Helicopter base">H</div>` : `<div class="base-ico supply" title="Supply base">⚓</div>` });
    const drawBaseLabels = () => {
      baseLabels.clearLayers();
      if (!map.hasLayer(bases) || !BASES || map.getZoom() < 6) return;
      BASES.rows.forEach(([lat, lon, name]) => L.tooltip({ permanent: true, direction: "right", className: "wd-label base-label", offset: [12, 0], interactive: false })
        .setLatLng([lat, lon]).setContent(esc(name)).addTo(baseLabels));
    };
    bases.on("add", async () => {
      if (!BASES) BASES = (await get(base + "data/bases.json")) || { rows: [] };
      if (!bases.getLayers().length) BASES.rows.forEach(([lat, lon, name, kind, region, code, pos, note, link]) =>
        L.marker([lat, lon], { icon: icon(kind), zIndexOffset: -200 })
          .bindPopup(`<b>${esc(name)}</b><br><span style="color:${kind === "heli" ? "#38bdf8" : "#f59e0b"}">${kind === "heli" ? "Helicopter base" : "Offshore supply base"}</span>${code ? " · " + esc(code) : ""}
            <br>${esc(region)}${note ? "<br>" + esc(note) : ""}${pos === "approx" ? "<br><i>Approximate position (port area)</i>" : ""}
            <br><a href="${esc(link)}" target="_blank" rel="noopener">${kind === "heli" ? "Airport details" : "Map"}</a>`)
          .addTo(bases));
      baseLabels.addTo(map); drawBaseLabels();
    });
    bases.on("remove", () => { baseLabels.clearLayers(); map.removeLayer(baseLabels); });
    map.on("zoomend", drawBaseLabels);

    if (opts.gem !== false) ctl.addOverlay(gemG, "Oil & gas fields (Global Energy Monitor)");
    if (opts.wikidata !== false) ctl.addOverlay(wdGroup, "Oil & gas fields (Wikidata)");
    if (opts.bases !== false) ctl.addOverlay(bases, "Supply bases & heliports");
    if (opts.basesOn) bases.addTo(map);
    if (opts.wells) ctl.addOverlay(wl, "Oil & gas wells (open data)");
    if (opts.outlines) ctl.addOverlay(ol, "Field outlines (official data)");
    if (opts.wikidataOn) wdGroup.addTo(map);
    if (opts.outlinesOn) ol.addTo(map);
    if (opts.gemOn) gemG.addTo(map);
    return { gem: gemG, wikidata: wdGroup, outlines: ol, wells: wl, bases, wellsIndex: () => (WIDX ? Promise.resolve(WIDX) : get(base + "data/wells/index.json").then((x) => (WIDX = x))) };
  }
  window.RigFields = { attach };
})();
