// Cloudflare Pages Function: GET /api/positions
//
// Optional live-position provider slot. Does nothing until you add a secret in
// Cloudflare (Pages project -> Settings -> Variables and Secrets):
//   VESSELFINDER_KEY  - VesselFinder API userkey (terrestrial + satellite AIS)
//   AISHUB_USER       - AISHub username (free if you contribute a receiver feed)
// Only rigs with an `imo` or `mmsi` in data/rigs.csv (or a learned MMSI in
// data/mmsi_cache.json) can be looked up. Responses are cached for 6 hours to
// keep credit use low (rigs rarely move).
// Check the provider's current API docs if a call fails — parameter names
// below follow their published docs at the time of writing.

const TTL = 6 * 3600;

function parseCSV(text) {
  const rows = []; let row = [], f = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c; }
    else if (c === '"') q = true;
    else if (c === ",") { row.push(f); f = ""; }
    else if (c === "\n") { row.push(f); rows.push(row); row = []; f = ""; }
    else if (c !== "\r") f += c;
  }
  if (f || row.length) { row.push(f); rows.push(row); }
  const [h, ...rest] = rows;
  return rest.filter(r => r.length > 1).map(r => Object.fromEntries(h.map((k, i) => [k, r[i] ?? ""])));
}

const json = (obj, extra = {}) => new Response(JSON.stringify(obj), {
  headers: { "content-type": "application/json", "cache-control": `public, max-age=${TTL}`, ...extra },
});

export async function onRequest({ request, env }) {
  if (!env.VESSELFINDER_KEY && !env.AISHUB_USER) return json({ provider: null, positions: {} });

  const cache = caches.default;
  const key = new Request(new URL("/api/positions?v=1", request.url));
  const hit = await cache.match(key);
  if (hit) return hit;

  const base = new URL(request.url);
  const rigs = parseCSV(await (await env.ASSETS.fetch(new URL("/data/rigs.csv", base))).text());
  let learned = {};
  try { learned = await (await env.ASSETS.fetch(new URL("/data/mmsi_cache.json", base))).json(); } catch {}
  const byMmsi = {}, byImo = {};
  for (const r of rigs) { if (r.mmsi) byMmsi[r.mmsi] = r.id; if (r.imo) byImo[r.imo] = r.id; }
  for (const [m, v] of Object.entries(learned)) byMmsi[m] ??= v.id;

  const positions = {}; const now = new Date().toISOString();
  const put = (id, lat, lon, extra) => { if (id && isFinite(lat) && isFinite(lon)) positions[id] = { lat: +lat, lon: +lon, ...extra }; };

  try {
    if (env.VESSELFINDER_KEY && (Object.keys(byImo).length || Object.keys(byMmsi).length)) {
      const u = new URL("https://api.vesselfinder.com/vessels");
      u.searchParams.set("userkey", env.VESSELFINDER_KEY);
      if (Object.keys(byImo).length) u.searchParams.set("imo", Object.keys(byImo).join(","));
      if (Object.keys(byMmsi).length) u.searchParams.set("mmsi", Object.keys(byMmsi).join(","));
      const data = await (await fetch(u)).json();
      for (const v of Array.isArray(data) ? data : []) {
        const a = v.AIS || v; const id = byImo[String(a.IMO)] || byMmsi[String(a.MMSI)];
        put(id, a.LATITUDE, a.LONGITUDE, { mmsi: String(a.MMSI), sog: a.SPEED, cog: a.COURSE, ts: a.TIMESTAMP || now, source: "VesselFinder" });
      }
    }
    if (env.AISHUB_USER && Object.keys(byMmsi).length) {
      const u = new URL("https://data.aishub.net/ws.php");
      for (const [k, v] of Object.entries({ username: env.AISHUB_USER, format: "1", output: "json", compress: "0", mmsi: Object.keys(byMmsi).join(",") })) u.searchParams.set(k, v);
      const data = await (await fetch(u)).json();
      for (const a of (Array.isArray(data) && Array.isArray(data[1]) ? data[1] : [])) {
        const id = byMmsi[String(a.MMSI)]; if (id && !positions[id])
          put(id, a.LATITUDE, a.LONGITUDE, { mmsi: String(a.MMSI), sog: a.SOG, cog: a.COG, ts: a.TIME || now, source: "AISHub" });
      }
    }
  } catch (e) {
    return json({ provider: "error", error: String(e), positions }, { "cache-control": "no-store" });
  }

  const res = json({ provider: [env.VESSELFINDER_KEY && "vesselfinder", env.AISHUB_USER && "aishub"].filter(Boolean), updated: now, positions });
  await cache.put(key, res.clone());
  return res;
}
