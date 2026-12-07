"""Collect AIS for Norwegian waters and write:
  data/ais.json        — positions of rigs and production facilities we can match
  data/mmsi_cache.json — learned MMSI -> asset id (rigs and facilities)
  data/offloading.json — tankers / LNG carriers seen at FPSOs, FSOs, FLNGs,
                         FSRUs, LNG plants and terminals, with inferred status

Sources (first that works):
  A. BarentsWatch Live AIS API (HTTPS, free registration) — env BW_CLIENT_ID /
     BW_CLIENT_SECRET (GitHub repo secrets). Same Kystverket data.
  B. Kystverket open TCP stream 153.44.253.27:5631 (no registration; may be
     unreachable from cloud runners).

Offloading inference (transparent, rule-based — every record keeps the raw
observations and the app shows verification links):
  * a vessel counts as "at" a facility if it is a tanker/LNG carrier (AIS ship
    type 80-89, or name hints) within RADIUS km and moving < 1.5 kn; radius is
    2 km when the facility position is live AIS, 8 km when only approximate.
  * loading vs discharging comes from the change in reported draught between
    first and latest observation of the visit (AIS draught is entered by crew,
    so it is a hint, not proof).

Usage: python scripts/ais_norway.py [seconds]   (default 720, TCP mode only)
"""
import csv, json, math, os, re, socket, sys, time, pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOST, PORT = "153.44.253.27", 5631
DURATION = int(sys.argv[1]) if len(sys.argv) > 1 else 720
LOAD_TYPES = {"fpso", "fso", "flng", "lng_plant", "terminal"}
DISCHARGE_TYPES = {"fsru"}


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper().replace("@", ""))


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def load_csv(name):
    p = ROOT / "data" / name
    return list(csv.DictReader(open(p))) if p.exists() else []


rigs, facs = load_csv("rigs.csv"), load_csv("facilities.csv")
assets = rigs + facs
by_norm = {}
for a in assets:
    by_norm.setdefault(norm(a["name"]), a["id"])
mmsi_map = {a["mmsi"]: a["id"] for a in assets if a.get("mmsi")}
cache_path = ROOT / "data/mmsi_cache.json"
cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
mmsi_map.update({k: v["id"] for k, v in cache.items()})

ais_path = ROOT / "data/ais.json"
ais = json.loads(ais_path.read_text()) if ais_path.exists() else {"positions": {}}
off_path = ROOT / "data/offloading.json"
off = json.loads(off_path.read_text()) if off_path.exists() else {}

vessels = {}   # mmsi -> latest record (all vessels seen this run)
stats = {"decoded": 0, "names": 0, "positions": 0, "errors": 0, "vessels": 0, "source": None}
SOURCE = ""


def match_name(name):
    n = norm(name)
    if len(n) < 4:
        return None
    if n in by_norm:
        return by_norm[n]
    if len(n) >= 12:  # AIS names are truncated at 20 chars
        hits = {rid for rn, rid in by_norm.items() if rn.startswith(n)}
        if len(hits) == 1:
            return hits.pop()
    return None


def update(mmsi, **kw):
    mmsi = str(mmsi or "")
    if not mmsi:
        return
    v = vessels.setdefault(mmsi, {"mmsi": mmsi})
    for k, val in kw.items():
        if val not in (None, "") or k == "sog":
            v[k] = val
    name = kw.get("name")
    if name and mmsi not in mmsi_map:
        rid = match_name(name)
        if rid:
            mmsi_map[mmsi] = rid
            cache[mmsi] = {"id": rid, "ais_name": name.strip(), "learned": now_iso()}
            stats["names"] += 1
            print(f"learned {mmsi} = {name.strip()} -> {rid}")


def collect_barentswatch(cid, secret):
    import requests
    global SOURCE
    tok = requests.post("https://id.barentswatch.no/connect/token", timeout=30, data={
        "grant_type": "client_credentials", "client_id": cid, "client_secret": secret, "scope": "ais"}).json()["access_token"]
    r = requests.get("https://live.ais.barentswatch.no/v1/latest/combined", timeout=180,
                     headers={"Authorization": f"Bearer {tok}"})
    r.raise_for_status()
    for v in r.json():
        stats["decoded"] += 1
        update(v.get("mmsi"), name=v.get("name"), lat=v.get("latitude"), lon=v.get("longitude"),
               sog=v.get("speedOverGround"), cog=v.get("courseOverGround"), heading=v.get("trueHeading"),
               ts=v.get("msgtime") or now_iso(), ship_type=v.get("shipType"), draught=v.get("draught"),
               destination=v.get("destination"), imo=v.get("imoNumber"), callsign=v.get("callSign"))
    stats["source"] = "barentswatch"
    SOURCE = "BarentsWatch Live AIS (Kystverket data)"


def collect_tcp():
    from pyais import decode
    global SOURCE
    frags, buf = {}, b""
    end = time.time() + DURATION
    sock = socket.create_connection((HOST, PORT), timeout=60)
    sock.settimeout(30)
    stats["source"] = "kystverket-tcp"
    SOURCE = "Kystverket open AIS stream"
    print(f"connected to {HOST}:{PORT}, collecting for {DURATION}s")
    try:
        while time.time() < end:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                continue
            if not chunk:
                break
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for raw in lines:
                line = raw.strip()
                i = line.find(b"!")
                if i < 0:
                    continue
                line = line[i:]
                parts = line.split(b",")
                if len(parts) < 7:
                    continue
                try:
                    total, num, seq = int(parts[1]), int(parts[2]), parts[3]
                    if total > 1:
                        key = (seq, parts[4])
                        frags.setdefault(key, {})[num] = line
                        if len(frags[key]) < total:
                            continue
                        got = frags.pop(key)
                        msg = decode(*[got[k] for k in range(1, total + 1)])
                    else:
                        msg = decode(line)
                    d = msg.asdict()
                    stats["decoded"] += 1
                except Exception:
                    stats["errors"] += 1
                    continue
                mt = d.get("msg_type")
                if mt in (1, 2, 3, 18, 19):
                    lat, lon = d.get("lat"), d.get("lon")
                    if lat is not None and abs(lat) <= 90 and lon is not None and abs(lon) <= 180:
                        update(d.get("mmsi"), lat=lat, lon=lon, sog=d.get("speed"), cog=d.get("course"),
                               heading=d.get("heading"), ts=now_iso())
                if mt in (5, 19, 24):
                    st = d.get("ship_type")
                    update(d.get("mmsi"), name=(d.get("shipname") or "").strip() or None,
                           ship_type=int(st) if st not in (None, "") else None,
                           draught=d.get("draught"), destination=(d.get("destination") or "").strip() or None,
                           imo=d.get("imo") or None, callsign=(d.get("callsign") or "").strip() or None)
    finally:
        sock.close()


ok = False
if os.environ.get("BW_CLIENT_ID") and os.environ.get("BW_CLIENT_SECRET"):
    try:
        collect_barentswatch(os.environ["BW_CLIENT_ID"], os.environ["BW_CLIENT_SECRET"]); ok = True
    except Exception as e:
        print("BarentsWatch failed:", e)
if not ok:
    try:
        collect_tcp(); ok = True
    except OSError as e:
        print(f"Kystverket TCP stream unreachable ({e}). Add BW_CLIENT_ID/BW_CLIENT_SECRET secrets "
              "(free BarentsWatch API client) or run this script from a non-cloud host.")
if not ok:
    sys.exit(0)  # keep last-known data; don't fail the workflow

stats["vessels"] = len(vessels)

# ---- positions of our own assets ----
for mmsi, v in vessels.items():
    rid = mmsi_map.get(mmsi)
    if rid and "lat" in v:
        ais["positions"][rid] = {"lat": round(v["lat"], 5), "lon": round(v["lon"], 5), "mmsi": mmsi,
                                 "sog": v.get("sog"), "cog": v.get("cog"), "heading": v.get("heading"),
                                 "ts": v.get("ts", now_iso()), "source": SOURCE}
        stats["positions"] += 1


# ---- tanker activity at production facilities ----
def is_tanker(v):
    try:
        st = int(v.get("ship_type"))
    except (TypeError, ValueError):
        st = None
    if st is not None and 80 <= st <= 89:
        return True
    return bool(re.search(r"\b(LNG|TANKER|SPIRIT|NAVION|KNUTSEN|SCF)\b", (v.get("name") or "").upper()))


now = now_iso()
for fac in facs:
    if fac["type"] not in LOAD_TYPES | DISCHARGE_TYPES or not fac.get("lat"):
        continue
    live = ais["positions"].get(fac["id"])
    pos = (live["lat"], live["lon"]) if live else (float(fac["lat"]), float(fac["lon"]))
    radius = 2.0 if live else 8.0
    rec = off.setdefault(fac["id"], {"current": [], "history": []})
    seen_now = {}
    for mmsi, v in vessels.items():
        if mmsi_map.get(mmsi) == fac["id"] or "lat" not in v or not is_tanker(v):
            continue
        d = km(pos, (v["lat"], v["lon"]))
        if d <= radius and (v.get("sog") is None or v["sog"] < 1.5):
            seen_now[mmsi] = (v, d)
    prev = {c["mmsi"]: c for c in rec["current"]}
    current = []
    for mmsi, (v, d) in seen_now.items():
        c = prev.get(mmsi) or {"mmsi": mmsi, "first_seen": now, "first_draught": v.get("draught")}
        c.update({"name": v.get("name"), "imo": v.get("imo"), "ship_type": v.get("ship_type"), "destination": v.get("destination"),
                  "last_seen": v.get("ts", now), "last_draught": v.get("draught"), "distance_km": round(d, 2),
                  "lat": round(v["lat"], 5), "lon": round(v["lon"], 5), "sog": v.get("sog"),
                  "facility_position": "live AIS" if live else "approximate", "source": SOURCE})
        fd, ld = c.get("first_draught"), c.get("last_draught")
        delta = (ld - fd) if isinstance(fd, (int, float)) and isinstance(ld, (int, float)) else None
        c["draught_change_m"] = round(delta, 1) if delta is not None else None
        if fac["type"] in DISCHARGE_TYPES:
            c["status"] = "discharging (draught falling)" if delta is not None and delta <= -0.3 else "alongside — likely discharging"
        else:
            c["status"] = "loading (draught rising)" if delta is not None and delta >= 0.3 else "alongside — likely loading"
        current.append(c)
    for mmsi, c in prev.items():   # visits that ended become history
        if mmsi not in seen_now:
            c["ended"] = now
            rec["history"].insert(0, c)
    rec["history"] = rec["history"][:25]
    rec["current"] = current
    rec["checked"] = now
    rec["source"] = SOURCE
    if not rec["current"] and not rec["history"]:
        off.pop(fac["id"], None)

ais["updated"] = now
ais["stats"] = stats
ais_path.write_text(json.dumps(ais, indent=1, sort_keys=True))
cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True))
off_path.write_text(json.dumps(off, indent=1, sort_keys=True))
active = sum(len(v["current"]) for v in off.values())
print(json.dumps(stats), f"{len(ais['positions'])} assets with AIS positions; {active} tankers at facilities")
