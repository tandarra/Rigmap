/* RigMap — shared oil & gas field layers for the drilling and production maps.
   RigFields.attach(map, layersControl, { wikidata: true|false, outlines: true|false, esc })
   - "Oil & gas fields (Wikidata)": ~6,600 fields, gas fields, refineries, LNG terminals and platforms worldwide (CC0),
     labelled by name once zoomed in, so you can see which field a rig or platform sits on.
   - "Field outlines (Norway, Sodir)": reservoir polygons from data/fields_open.geojson.
   Both load lazily the first time they are switched on. */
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

    if (opts.wikidata !== false) ctl.addOverlay(wdGroup, "Oil & gas fields (Wikidata)");
    if (opts.outlines) ctl.addOverlay(ol, "Field outlines (Norway)");
    if (opts.wikidataOn) wdGroup.addTo(map);
    if (opts.outlinesOn) ol.addTo(map);
    return { wikidata: wdGroup, outlines: ol };
  }
  window.RigFields = { attach };
})();
