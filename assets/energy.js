/* RigMap — energy map: power stations worldwide (WRI Global Power Plant Database, CC BY 4.0) */
(() => {
  "use strict";
  const FUEL = {
    Coal: "#a8a29e", Gas: "#f59e0b", Oil: "#ef4444", Hydro: "#38bdf8", Nuclear: "#a78bfa", Geothermal: "#f97316", Solar: "#facc15", Wind: "#2dd4bf",
    Biomass: "#84cc16", Waste: "#a16207", "Wave and Tidal": "#0ea5e9", Storage: "#e879f9", Cogeneration: "#fb7185", Petcoke: "#57534e", Other: "#94a3b8",
  };
  const STATUS = { o: ["Operating", 1], c: ["Under construction", 1], p: ["Planned / consented", 1], r: ["Retired", 0] };
  const ORDER = ["Coal", "Gas", "Oil", "Hydro", "Nuclear", "Geothermal", "Solar", "Wind", "Biomass", "Waste", "Wave and Tidal", "Storage", "Cogeneration", "Petcoke", "Other"];
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtMW = (mw) => (mw >= 1000 ? `${(mw / 1000).toFixed(mw >= 10000 ? 0 : 1)} GW` : `${Math.round(mw).toLocaleString()} MW`);
  const toggle = (set, k) => (set.has(k) ? set.delete(k) : set.add(k));

  // ---------- map ----------
  const map = L.map("map", { worldCopyJump: true, zoomControl: false, minZoom: 2, maxZoom: 18, preferCanvas: true }).setView([20, 20], 3);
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
  window.RigEnergy = { map };   // used by assets/grid.js (live grid badges)
  const canvas = L.canvas({ padding: 0.3 }), dots = L.layerGroup().addTo(map), labels = L.layerGroup().addTo(map);

  // ---------- data ----------
  let D = null, P = [], OWN = [];
  const F = { status: new Set(["o", "c", "p"]), fuels: new Set(ORDER), mw: 0, country: "", owners: null, ownerQ: "", q: "" };
  let CO = [];
  const getJ = (u) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
  Promise.all([fetch("data/power_plants.json", { cache: "no-cache" }).then((r) => r.json()), getJ("data/energy_companies.json"), getJ("data/companies.json")]).then(([d, ec, oc]) => {
    CO = [ec, oc].flatMap((c) => Object.entries(c).filter(([k]) => !k.startsWith("_")).map(([, v]) => v))
      .flatMap((c) => (c.aliases || []).map((a) => ({ a: a.toLowerCase(), c }))).sort((x, y) => y.a.length - x.a.length);
    D = d;
    P = d.rows.map(([lat, lon, name, fi, mw, oi, year, ci, gen, gy, ui, id, other, status = "o", src = 0, wiki = "", img = ""], i) => {
      const fuel = d.fuels[fi], owner = d.owners[oi] || "", [iso3, country] = d.countries[ci] || ["", ""];
      return { i, lat, lon, name, fuel, mw, owner, year, iso3, country, gen, gy, url: d.urls[ui] || "", id, other, status, src, wiki, img,
        search: `${name} ${owner} ${country} ${fuel}`.toLowerCase() };
    });
    buildFilters(); render(); openFromHash();
  });

  const visible = (p) => F.status.has(p.status) && F.fuels.has(p.fuel in FUEL ? p.fuel : "Other") && p.mw >= F.mw && (!F.country || p.country === F.country) &&
    (!F.owners || F.owners.has(p.owner)) && (!F.q || F.q.split(/\s+/).every((t) => p.search.includes(t)));

  // ---------- filters ----------
  function chip(label, pressed, html, onClick, count) {
    const b = document.createElement("button");
    b.className = "chip"; b.setAttribute("aria-pressed", pressed);
    b.innerHTML = `${html}${esc(label)}${count != null ? ` <small>${count.toLocaleString()}</small>` : ""}`;
    b.onclick = (ev) => onClick(ev, b);
    return b;
  }
  function buildFilters() {
    const fs = $("#f-status"), sc = {};
    P.forEach((p) => (sc[p.status] = (sc[p.status] || 0) + 1));
    Object.entries(STATUS).filter(([k]) => sc[k]).forEach(([k, [label]]) => fs.append(chip(label, F.status.has(k),
      `<span class="dot" style="background:${k === "o" ? "#22c55e" : k === "c" ? "transparent;border:2px dashed #38bdf8" : k === "p" ? "transparent;border:2px dotted #f59e0b" : "#64748b"}"></span>`,
      (ev, b) => { toggle(F.status, k); b.setAttribute("aria-pressed", F.status.has(k)); render(); drawOwners(); }, sc[k])));
    const ff = $("#f-fuel"), counts = {};
    P.forEach((p) => (counts[p.fuel] = (counts[p.fuel] || 0) + 1));
    ORDER.filter((k) => counts[k]).forEach((k) => ff.append(chip(k, true, `<span class="dot" style="background:${FUEL[k]}"></span>`, (ev, b) => {
      if (ev.detail === 2) { F.fuels = new Set([k]); ff.querySelectorAll(".chip").forEach((x) => x.setAttribute("aria-pressed", x === b)); }
      else { toggle(F.fuels, k); b.setAttribute("aria-pressed", F.fuels.has(k)); }
      render(); drawOwners();
    }, counts[k])));
    $("#f-mw").onchange = (e) => { F.mw = +e.target.value; render(); };
    const cc = {}; P.forEach((p) => (cc[p.country] = (cc[p.country] || 0) + 1));
    const fc = $("#f-country");
    fc.innerHTML = `<option value="">All countries (${P.length.toLocaleString()})</option>` + Object.keys(cc).sort().map((c) => `<option value="${esc(c)}">${esc(c)} (${cc[c].toLocaleString()})</option>`).join("");
    fc.onchange = () => { F.country = fc.value; render(); fit(); drawOwners(); history.replaceState(null, "", F.country ? "#country=" + encodeURIComponent(F.country) : location.pathname); };
    $("#q").addEventListener("input", (e) => { F.q = e.target.value.trim().toLowerCase(); render(); });
    $("#f-op-q").addEventListener("input", (e) => { F.ownerQ = e.target.value.trim().toLowerCase(); drawOwners(); });
    $("#toggle-panel").onclick = () => $("#panel").classList.toggle("open");
    $("#reset").onclick = () => {
      Object.assign(F, { status: new Set(["o", "c", "p"]), fuels: new Set(ORDER), mw: 0, country: "", owners: null, ownerQ: "", q: "" });
      $("#f-mw").value = "0"; fc.value = ""; $("#q").value = ""; $("#f-op-q").value = "";
      ff.querySelectorAll(".chip").forEach((b) => b.setAttribute("aria-pressed", "true"));
      fs.querySelectorAll(".chip").forEach((b, i) => b.setAttribute("aria-pressed", Object.keys(STATUS).filter((k) => sc[k])[i] !== "r"));
      render(); drawOwners(); map.setView([20, 20], 3); closeDetail();
    };
    drawOwners(); buildLegend();
    $("#sources").innerHTML = `<b>About this data:</b> ${esc(D.source.name)} (<a href="${esc(D.source.url)}" target="_blank" rel="noopener">${esc(D.source.license)}</a>) — ${esc(D.source.note)}
      Many owners are not recorded in the source. Weather: Open-Meteo. <a href="https://github.com/tandarra/rigmap" target="_blank" rel="noopener">Source &amp; data</a>`;
  }
  let SHOW_ALL = false;
  const hue = (t) => { let h = 0; for (const c of t) h = (h * 31 + c.charCodeAt(0)) % 360; return `hsl(${h} 45% 38%)`; };
  const companyFor = (owner) => {
    if (!owner) return null;
    const o = owner.toLowerCase();
    const hit = CO.find(({ a }) => o.startsWith(a) || (a.length >= 6 && new RegExp(`\\b${a.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`).test(o)));
    return hit ? hit.c : null;
  };
  const logoCache = {};
  const badge = (name, cls = "") => {
    if (!(name in logoCache)) logoCache[name] = companyFor(name);
    const c = logoCache[name], fb = initials(name, cls);
    return c && c.domain ? `<img class="${cls}" src="https://www.google.com/s2/favicons?domain=${esc(c.domain)}&sz=128" alt="${esc(c.name)} logo" loading="lazy" referrerpolicy="no-referrer" onerror="this.outerHTML='${fb.replace(/"/g, "&quot;")}'">` : fb;
  };
  const initials = (name, cls = "") => `<span class="logo-fallback ${cls}" style="background:${hue(name)}">${esc(name.replace(/[^A-Za-z0-9 ]/g, "").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase())}</span>`;
  function drawOwners() {
    const mw = {}, n = {};
    P.filter((p) => p.owner && F.status.has(p.status) && F.fuels.has(p.fuel) && (!F.country || p.country === F.country)).forEach((p) => { mw[p.owner] = (mw[p.owner] || 0) + p.mw; n[p.owner] = (n[p.owner] || 0) + 1; });
    let keys = Object.keys(mw).sort((a, b) => mw[b] - mw[a]);
    if (F.ownerQ) keys = keys.filter((k) => k.toLowerCase().includes(F.ownerQ));
    const lim = SHOW_ALL || F.ownerQ ? Math.min(keys.length, 300) : 14, fo = $("#f-op");
    fo.innerHTML = "";
    keys.slice(0, lim).forEach((k) => {
      const b = document.createElement("button"), on = !F.owners || F.owners.has(k);
      b.className = "op"; b.setAttribute("aria-pressed", on); b.title = `${k} — ${fmtMW(mw[k])} in ${n[k]} plants`;
      b.innerHTML = `${badge(k)}<span>${esc(k)}</span><small>${fmtMW(mw[k])}</small>`;
      b.onclick = () => {
        if (!F.owners) F.owners = new Set([k]); else { toggle(F.owners, k); if (!F.owners.size) F.owners = null; }
        drawOwners(); render(); fit();
      };
      fo.append(b);
    });
    const more = $("#f-op-more");
    more.innerHTML = (keys.length > lim ? `<button class="linkbtn" data-a="more">Show more owners</button>` : SHOW_ALL && !F.ownerQ ? `<button class="linkbtn" data-a="more">Show fewer</button>` : "") +
      (F.owners ? ` <button class="linkbtn" data-a="all">Show every owner</button>` : "");
    more.querySelectorAll("button").forEach((b) => (b.onclick = () => { if (b.dataset.a === "all") { F.owners = null; render(); } else SHOW_ALL = !SHOW_ALL; drawOwners(); }));
  }
  function buildLegend() {
    $("#legend").innerHTML = ORDER.slice(0, 9).map((k) => `<span><i style="background:${FUEL[k]}"></i>${k}</span>`).join("") + `<span><i style="background:transparent;border:1px dashed #94a3b8"></i>size = capacity</span>`;
  }

  // ---------- render ----------
  let VIS = [];
  const radius = (mw, z) => Math.max(1.6, Math.min(26, Math.sqrt(mw) * (z <= 3 ? 0.18 : z <= 5 ? 0.3 : z <= 7 ? 0.45 : 0.6)));
  function render() {
    VIS = P.filter(visible);
    draw();
    const op = VIS.filter((p) => p.status === "o"), gw = op.reduce((s, p) => s + p.mw, 0) / 1000, byFuel = {};
    const pipe = VIS.filter((p) => p.status === "c" || p.status === "p").reduce((s, p) => s + p.mw, 0) / 1000;
    op.forEach((p) => (byFuel[p.fuel] = (byFuel[p.fuel] || 0) + p.mw));
    const top = Object.entries(byFuel).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([f, m]) => `${f} ${Math.round((m / (gw * 1000 || 1)) * 100)}%`).join("<br>");
    const g = (x) => (x >= 100 ? Math.round(x).toLocaleString() : x.toFixed(1));
    $("#stats").innerHTML = `<div class="stat"><b>${VIS.length.toLocaleString()}</b><span>power stations</span></div>
      <div class="stat"><b>${g(gw)}</b><span>GW operating${pipe ? ` · +${g(pipe)} GW building / planned` : ""}</span></div>
      <div class="stat"><b style="font-size:13px;line-height:1.35">${top || "—"}</b><span>operating mix</span></div>`;
    $("#count-badge").textContent = VIS.length > 999 ? Math.round(VIS.length / 1000) + "k" : VIS.length;
  }
  function draw() {
    dots.clearLayers(); labels.clearLayers();
    const z = map.getZoom(), v = map.getBounds().pad(0.2);
    const inView = VIS.filter((p) => v.contains([p.lat, p.lon])).sort((a, b) => b.mw - a.mw);
    // big plants last so they sit on top
    inView.slice().reverse().forEach((p) => {
      const col = FUEL[p.fuel] || FUEL.Other, st = p.status;
      L.circleMarker([p.lat, p.lon], { renderer: canvas, radius: radius(p.mw || 5, z),
        weight: st === "o" ? 0.8 : 1.6, color: st === "o" ? "#0b1220" : st === "r" ? "#64748b" : col, dashArray: st === "c" ? "4 3" : st === "p" ? "1 3" : null,
        fillColor: st === "r" ? "#475569" : col, fillOpacity: st === "o" ? 0.8 : st === "c" ? 0.35 : st === "p" ? 0.12 : 0.5 })
        .bindTooltip(`<b>${esc(p.name)}</b><br><span style="color:#8a9ab5">${esc(STATUS[st][0])} · ${esc(p.fuel)} · ${p.mw ? fmtMW(p.mw) : "size not stated"}${p.owner ? " · " + esc(p.owner) : ""}</span>`, { className: "rig-tip", direction: "top" })
        .on("click", () => openPlant(p.i, false)).addTo(dots);
    });
    if (z >= 7) inView.slice(0, 80).forEach((p) => L.tooltip({ permanent: true, direction: "right", className: "wd-label", offset: [radius(p.mw, z) + 2, 0], interactive: false })
      .setLatLng([p.lat, p.lon]).setContent(esc(p.name)).addTo(labels));
    $("#list-count").textContent = `(${inView.length.toLocaleString()} in view)`;
    $("#list").innerHTML = inView.slice(0, 150).map((p) => `<li data-i="${p.i}"><span class="glyph"><span class="dot" style="display:inline-block;width:14px;height:14px;border-radius:50%;background:${FUEL[p.fuel] || FUEL.Other}"></span></span>
      <span class="ln"><b>${esc(p.name)}</b><span>${p.status !== "o" ? esc(STATUS[p.status][0]) + " · " : ""}${esc(p.fuel)} · ${esc(p.owner || "owner not recorded")} · ${esc(p.country)}</span></span><span class="rate">${p.mw ? fmtMW(p.mw) : "—"}</span></li>`).join("");
  }
  map.on("moveend", () => VIS.length && draw());
  $("#list").addEventListener("click", (e) => { const li = e.target.closest("li"); if (li) { openPlant(+li.dataset.i, true); $("#panel").classList.remove("open"); } });
  function fit() {
    if (!(F.country || F.owners) || !VIS.length) return;
    // ignore far-flung outliers (overseas territories, offshore points) so the view frames the bulk of the plants
    const q = (arr, f) => arr[Math.min(arr.length - 1, Math.max(0, Math.floor(f * (arr.length - 1))))];
    const la = VIS.map((p) => p.lat).sort((a, b) => a - b), lo = VIS.map((p) => p.lon).sort((a, b) => a - b), k = VIS.length > 50 ? 0.01 : 0;
    map.fitBounds([[q(la, k), q(lo, k)], [q(la, 1 - k), q(lo, 1 - k)]], { padding: [40, 40], maxZoom: 9 });
  }

  // ---------- detail ----------
  const link = (href, icon, title, sub) => href ? `<a href="${esc(href)}" target="_blank" rel="noopener">${icon}<span>${esc(title)}<small>${esc(sub)}</small></span></a>` : "";
  function recordURL(p) {
    if (p.url) return p.url;
    if (/^Q\d+$/.test(p.id)) return `https://www.wikidata.org/wiki/${p.id}`;
    let m = /^osm-([nwr])(\d+)$/.exec(p.id);
    if (m) return `https://www.openstreetmap.org/${{ n: "node", w: "way", r: "relation" }[m[1]]}/${m[2]}`;
    m = /^eia-(\d+)/.exec(p.id);
    if (m) return `https://www.eia.gov/electricity/data/browser/#/plant/${m[1]}`;
    return (D.sources || [])[p.src]?.url || "";
  }
  const photoHTML = (src, page, credit) => `<img class="bg" src="${esc(src)}" alt="" aria-hidden="true" referrerpolicy="no-referrer" onerror="this.remove()">
    <img class="photo" src="${esc(src)}" alt="" referrerpolicy="no-referrer" onerror="this.parentNode.querySelectorAll('img').forEach(i=>i.remove())">
    ${page ? `<span class="credit"><a href="${esc(page)}" target="_blank" rel="noopener">Photo: ${esc(credit)}</a></span>` : ""}`;
  function openPlant(i, fly) {
    const p = P[i]; if (!p) return;
    history.replaceState(null, "", "#plant=" + encodeURIComponent(p.id));
    const q = encodeURIComponent(p.name), col = FUEL[p.fuel] || FUEL.Other;
    const d = $("#detail");
    const commons = p.img ? `https://commons.wikimedia.org/wiki/Special:FilePath/${encodeURIComponent(p.img)}?width=900` : "";
    d.innerHTML = `<div class="hero" id="e-hero">${commons ? photoHTML(commons, `https://commons.wikimedia.org/wiki/File:${encodeURIComponent(p.img)}`, "Wikimedia Commons") :
        `<span class="ph" style="width:auto;height:auto;opacity:1;font:700 40px var(--display);color:${col}">${esc(p.mw ? fmtMW(p.mw) : p.fuel)}</span>`}
        <button class="close" aria-label="Close">×</button></div>
      <div class="dbody">
        <div class="dop">${p.owner ? badge(p.owner) : ""}<span>${esc(p.owner || "Owner not recorded")}</span></div>
        <div class="dname">${esc(p.name)}</div>
        <div class="tags"><span class="tag status" style="background:${p.status === "o" ? "#22c55e" : p.status === "c" ? "#38bdf8" : p.status === "p" ? "#f59e0b" : "#64748b"};color:#04121f">${esc(STATUS[p.status][0])}</span><span class="tag" style="border-color:${col}">${esc(p.fuel)}</span>${p.other ? `<span class="tag">also ${esc(p.other.replace(/\//g, ", "))}</span>` : ""}</div>
        <div class="facts">
          <div class="fact"><span>Capacity</span><b class="mono">${p.mw ? esc(fmtMW(p.mw)) : "not stated"}</b></div>
          <div class="fact"><span>${p.status === "o" || p.status === "r" ? "Commissioned" : "Expected start"}</span><b>${esc(p.year || "—")}</b></div>
          <div class="fact"><span>Country</span><b>${esc(p.country)}</b></div>
          <div class="fact"><span>Generation</span><b>${p.gen !== "" ? `${Number(p.gen).toLocaleString()} GWh <span class="muted">(${esc(p.gy)})</span>` : "—"}</b></div>
          ${p.gen !== "" && p.mw ? `<div class="fact full"><span>Capacity factor</span><b>${Math.round((p.gen * 1000) / (p.mw * 8760) * 100)}% <span class="muted">— share of the year at full output</span></b></div>` : ""}
        </div>
        <p class="note">Source: <a href="${esc((D.sources || [])[p.src]?.url || D.source.url)}" target="_blank" rel="noopener">${esc((D.sources || [])[p.src]?.name || D.source.name)}</a> (${esc((D.sources || [])[p.src]?.license || D.source.license)}), record ${esc(p.id)}.${p.src === 0 ? " WRI figures are as reported up to 2021 — check the links below for anything newer." : ""}</p>
        <h4 class="sec">Weather now</h4><div id="wx"></div>
        <h4 class="sec">Verify &amp; explore</h4>
        <div class="links">
          ${link(recordURL(p), "📄", "Source record", recordURL(p) ? new URL(recordURL(p), location.href).hostname : "")}
          ${link(p.wiki ? `https://en.wikipedia.org/wiki/${encodeURIComponent(p.wiki).replace(/%2F/g, "/")}` : `https://en.wikipedia.org/w/index.php?search=${q}`, "📚", "Wikipedia", p.wiki ? "article" : "search")}
          ${link(`https://www.gem.wiki/index.php?search=${q}`, "🌐", "GEM.wiki", "Global Energy Monitor")}
          ${link(`https://www.google.com/search?q=${encodeURIComponent(`"${p.name}" power station ${p.owner || ""}`)}`, "🔎", "Web search", "news & owner")}
          ${link(`https://www.google.com/maps/@${p.lat},${p.lon},2000m/data=!3m1!1e3`, "🛰️", "Satellite view", "check the site")}
          ${link(`https://www.openstreetmap.org/?mlat=${p.lat}&mlon=${p.lon}#map=15/${p.lat}/${p.lon}`, "🗺️", "OpenStreetMap", "site & grid")}
          <a href="#plant=${esc(encodeURIComponent(p.id))}" data-copy>🔗<span>Copy link<small>share this plant</small></span></a>
        </div>
      </div>`;
    d.classList.add("open"); d.setAttribute("aria-hidden", "false"); d.scrollTop = 0;
    d.querySelector(".close").onclick = closeDetail;
    d.querySelector("[data-copy]").onclick = (e) => { e.preventDefault(); navigator.clipboard && navigator.clipboard.writeText(location.href); e.currentTarget.querySelector("small").textContent = "copied"; };
    window.RigWeather && RigWeather.render($("#wx"), p.lat, p.lon, false);
    if (!commons && p.wiki) {      // the plant's own Wikipedia article usually has a photo
      fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(p.wiki)}`).then((r) => (r.ok ? r.json() : null)).then((w) => {
        const src = w && (w.originalimage?.source || w.thumbnail?.source);
        const h = $("#e-hero");
        if (src && h && P[i] === p && !/map|locator|logo|\.svg/i.test(src)) {
          h.querySelector(".ph")?.remove();
          h.insertAdjacentHTML("afterbegin", photoHTML(w.thumbnail?.source || src, w.content_urls?.desktop?.page || "", "Wikipedia"));
        }
      }).catch(() => {});
    }
    if (fly) map.flyTo([p.lat, p.lon], Math.max(map.getZoom(), 9), { duration: 0.8 });
  }
  function closeDetail() { $("#detail").classList.remove("open"); history.replaceState(null, "", location.pathname); }
  function openFromHash() {
    const m = location.hash.match(/(plant|country)=([^&]+)/);
    if (!m) return;
    const v = decodeURIComponent(m[2]);
    if (m[1] === "plant") { const p = P.find((x) => x.id === v); if (p) openPlant(p.i, true); }
    else { F.country = v; $("#f-country").value = v; render(); fit(); drawOwners(); }
  }
})();
