"""Worldwide AIS via MyShipTracking (credit-metered API) — positions + tanker
activity at production facilities outside Norway (e.g. Prelude, Ichthys,
Curtis Island berths, Guyana/Brazil FPSOs).

Env (GitHub Actions secrets):
  MST_API_KEY       — MyShipTracking API key (required)
  MST_SECRET_KEY    — MyShipTracking secret key (sent as x-api-secret if set)
  MST_CREDIT_BUDGET — max credits to spend per run (default 150)
  MST_EXTENDED      — "1" to request extended responses (draught/type; 3 credits per vessel)

Strategy (keeps credit use low; empty results cost nothing):
  * one small bounding-box /vessel/zone query (~±8 km) around each
    loading/discharging facility (FPSO, FSO, FLNG, FSRU, LNG plant, terminal)
    that is NOT in Norwegian waters (BarentsWatch covers those for free);
  * the facility's own AIS (matched by name) gives its live position and MMSI;
  * tankers/LNG carriers stopped nearby are recorded in data/offloading.json
    with the same rules as scripts/ais_norway.py.
API reference: https://api.myshiptracking.com (v2). Field names are read
defensively; check the workflow log after the first run.
"""
import csv, json, math, os, re, sys, time, pathlib
from datetime import datetime, timezone
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://api.myshiptracking.com/api/v2"
KEY, SECRET = os.environ.get("MST_API_KEY", "").strip(), os.environ.get("MST_SECRET_KEY", "").strip()
BUDGET = int(os.environ.get("MST_CREDIT_BUDGET", "150"))
EXTENDED = os.environ.get("MST_EXTENDED", "1") == "1"
LOAD_TYPES, DISCHARGE_TYPES = {"fpso", "fso", "flng", "lng_plant", "terminal"}, {"fsru"}
SOURCE = "MyShipTracking API"
if not KEY:
    print("MST_API_KEY not set — skipping"); sys.exit(0)

H = {"Authorization": f"Bearer {KEY}", "x-api-key": KEY, "Accept": "application/json", "User-Agent": "tandarra-rigmap/1.0"}
if SECRET:
    H["x-api-secret"] = SECRET

now_iso = lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
norm = lambda s: re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def g(d, *keys):
    for k in keys:
        for kk in (k, k.upper(), k.lower()):
            if kk in d and d[kk] not in (None, ""):
                return d[kk]
    return None


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def rows(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for k in ("data", "vessels", "result", "results", "items"):
            if isinstance(payload.get(k), list):
                return payload[k]
            if isinstance(payload.get(k), dict):
                return rows(payload[k])
    return []


spent, calls = 0, 0
def zone(lat, lon, d=0.075):
    global spent, calls
    params = {"minlat": round(lat - d, 4), "maxlat": round(lat + d, 4), "minlon": round(lon - d, 4), "maxlon": round(lon + d, 4)}
    if EXTENDED:
        params["response"] = "extended"
    r = requests.get(f"{BASE}/vessel/zone", headers=H, params=params, timeout=60)
    calls += 1
    if r.status_code in (401, 403):
        sys.exit(f"Auth failed ({r.status_code}): {r.text[:300]}")
    if r.status_code == 429:
        time.sleep(5); return []
    if r.status_code >= 400:
        print("zone error", r.status_code, r.text[:200]); return []
    out = []
    for v in rows(r.json()):
        out.append({"mmsi": str(g(v, "mmsi") or ""), "imo": g(v, "imo"), "name": (g(v, "vessel_name", "name", "shipname") or "").strip(),
                    "lat": num(g(v, "lat", "latitude")), "lon": num(g(v, "lng", "lon", "longitude")),
                    "sog": num(g(v, "speed", "sog")), "cog": num(g(v, "course", "cog")), "draught": num(g(v, "draught", "draft")),
                    "ship_type": g(v, "vessel_type", "type", "ais_type", "type_name"), "destination": g(v, "destination"),
                    "nav_status": g(v, "nav_status", "navigation_status", "status"), "ts": g(v, "received", "timestamp", "last_update") or now_iso()})
    spent += len(out) * (3 if EXTENDED else 1)
    time.sleep(0.8)   # stay well under 90 calls/min
    return [v for v in out if v["lat"] is not None and v["lon"] is not None]


def is_tanker(v):
    t = str(v.get("ship_type") or "")
    if re.fullmatch(r"8\d", t) or re.search(r"tanker|lng|lpg|gas carrier|oil", t, re.I):
        return True
    return bool(re.search(r"\b(LNG|TANKER|SPIRIT)\b", (v.get("name") or "").upper()))


facs = list(csv.DictReader(open(ROOT / "data/facilities.csv")))
ais_p, off_p, cache_p = ROOT / "data/ais.json", ROOT / "data/offloading.json", ROOT / "data/mmsi_cache.json"
ais = json.loads(ais_p.read_text()) if ais_p.exists() else {"positions": {}}
off = json.loads(off_p.read_text()) if off_p.exists() else {}
cache = json.loads(cache_p.read_text()) if cache_p.exists() else {}
known = {k: v["id"] for k, v in cache.items()}

targets = [f for f in facs if f["type"] in LOAD_TYPES | DISCHARGE_TYPES and f.get("lat") and f["country"] != "Norway"]
# floating units first (where tanker offloading happens at sea), then onshore plants
targets.sort(key=lambda f: (f["type"] in ("lng_plant", "terminal"), f["name"]))
now = now_iso()
done = 0
for fac in targets:
    if spent >= BUDGET:
        print(f"credit budget {BUDGET} reached; {len(targets) - done} facilities left for next run"); break
    live = ais["positions"].get(fac["id"])
    centre = (live["lat"], live["lon"]) if live else (float(fac["lat"]), float(fac["lon"]))
    vs = zone(*centre, d=0.04 if live else 0.075)
    done += 1
    # the facility's own AIS -> live position
    own = [v for v in vs if known.get(v["mmsi"]) == fac["id"] or (len(norm(fac["name"])) >= 5 and norm(v["name"]).startswith(norm(fac["name"])[:20]))]
    if own:
        o = own[0]
        ais["positions"][fac["id"]] = {"lat": o["lat"], "lon": o["lon"], "mmsi": o["mmsi"], "sog": o["sog"], "cog": o["cog"], "ts": o["ts"], "source": SOURCE}
        cache.setdefault(o["mmsi"], {"id": fac["id"], "ais_name": o["name"], "learned": now})
        centre, live = (o["lat"], o["lon"]), True
    radius = 2.0 if live else 8.0
    rec = off.setdefault(fac["id"], {"current": [], "history": []})
    prev = {c["mmsi"]: c for c in rec["current"]}
    seen = {}
    for v in vs:
        if v in own or not is_tanker(v):
            continue
        d = km(centre, (v["lat"], v["lon"]))
        if d <= radius and (v["sog"] is None or v["sog"] < 1.5):
            seen[v["mmsi"]] = (v, d)
    current = []
    for mmsi, (v, d) in seen.items():
        c = prev.get(mmsi) or {"mmsi": mmsi, "first_seen": now, "first_draught": v["draught"]}
        c.update({"name": v["name"], "imo": v["imo"], "ship_type": v["ship_type"], "destination": v["destination"], "nav_status": v["nav_status"],
                  "last_seen": v["ts"], "last_draught": v["draught"], "distance_km": round(d, 2), "lat": v["lat"], "lon": v["lon"], "sog": v["sog"],
                  "facility_position": "live AIS" if live else "approximate", "source": SOURCE})
        fd, ld = c.get("first_draught"), c.get("last_draught")
        delta = (ld - fd) if isinstance(fd, (int, float)) and isinstance(ld, (int, float)) else None
        c["draught_change_m"] = round(delta, 1) if delta is not None else None
        if fac["type"] in DISCHARGE_TYPES:
            c["status"] = "discharging (draught falling)" if delta is not None and delta <= -0.3 else "alongside — likely discharging"
        else:
            c["status"] = "loading (draught rising)" if delta is not None and delta >= 0.3 else "alongside — likely loading"
        current.append(c)
    for mmsi, c in prev.items():
        if mmsi not in seen and c.get("source") == SOURCE:
            c["ended"] = now; rec["history"].insert(0, c)
    rec["current"] = current + [c for m, c in prev.items() if m not in seen and c.get("source") != SOURCE]
    rec["history"] = rec["history"][:25]
    rec["checked"], rec["source"] = now, SOURCE
    if not rec["current"] and not rec["history"]:
        off.pop(fac["id"], None)
    print(f"{fac['name']}: {len(vs)} vessels in box, own={'yes' if own else 'no'}, tankers alongside={len(seen)}")

ais["updated"] = now
ais_p.write_text(json.dumps(ais, indent=1, sort_keys=True))
off_p.write_text(json.dumps(off, indent=1, sort_keys=True))
cache_p.write_text(json.dumps(cache, indent=1, sort_keys=True))
print(f"done: {done}/{len(targets)} facilities checked, {calls} API calls, ~{spent} credits")
