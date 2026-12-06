"""Collect live AIS positions for rigs in Norwegian waters and write data/ais.json.

Sources (first that works):
  A. BarentsWatch Live AIS API (HTTPS, free registration) — set env BW_CLIENT_ID
     and BW_CLIENT_SECRET (GitHub repo secrets). Same Kystverket data.
  B. Kystverket open TCP stream 153.44.253.27:5631 (no registration, but may
     be unreachable from cloud runners).

Coverage: Norwegian coast and the Norwegian Continental Shelf (North Sea,
Norwegian Sea, Barents Sea) — terrestrial receivers only.

How rigs are matched:
  1. Rigs with an `mmsi` in data/rigs.csv are matched directly.
  2. Otherwise, static/voyage messages (types 5 and 24) give vessel names; a
     name is matched to a rig (AIS names are max 20 chars, so prefix match).
     Learned MMSI -> rig mappings are cached in data/mmsi_cache.json.

Positions persist in ais.json with their timestamp, so a rig keeps its last
known fix even if it is not heard on a given run.

Usage: python scripts/ais_norway.py [seconds]   (default 720)
"""
import csv, json, os, re, socket, sys, time, pathlib
from datetime import datetime, timezone

from pyais import decode

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOST, PORT = "153.44.253.27", 5631
DURATION = int(sys.argv[1]) if len(sys.argv) > 1 else 720


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper().replace("@", ""))


rigs = list(csv.DictReader(open(ROOT / "data/rigs.csv")))
by_norm = {norm(r["name"]): r["id"] for r in rigs}
mmsi_map = {r["mmsi"]: r["id"] for r in rigs if r.get("mmsi")}
cache_path = ROOT / "data/mmsi_cache.json"
cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
mmsi_map.update({k: v["id"] for k, v in cache.items()})

ais_path = ROOT / "data/ais.json"
ais = json.loads(ais_path.read_text()) if ais_path.exists() else {"positions": {}}


def match_name(name):
    n = norm(name)
    if len(n) < 4:
        return None
    if n in by_norm:
        return by_norm[n]
    if len(n) >= 12:  # truncated 20-char AIS names
        hits = [rid for rn, rid in by_norm.items() if rn.startswith(n)]
        if len(hits) == 1:
            return hits[0]
    return None


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


stats = {"lines": 0, "decoded": 0, "names": 0, "positions": 0, "errors": 0, "source": None}


def handle(mmsi, name, lat, lon, sog=None, cog=None, heading=None, ts=None, source=""):
    mmsi = str(mmsi or "")
    if name and mmsi and mmsi not in mmsi_map:
        rid = match_name(name)
        if rid:
            mmsi_map[mmsi] = rid
            cache[mmsi] = {"id": rid, "ais_name": name.strip(), "learned": now_iso()}
            stats["names"] += 1
            print(f"learned {mmsi} = {name.strip()} -> {rid}")
    if mmsi in mmsi_map and lat is not None and lon is not None and abs(lat) <= 90 and abs(lon) <= 180:
        ais["positions"][mmsi_map[mmsi]] = {"lat": round(lat, 5), "lon": round(lon, 5), "mmsi": mmsi,
            "sog": sog, "cog": cog, "heading": heading, "ts": ts or now_iso(), "source": source}
        stats["positions"] += 1


def collect_barentswatch(cid, secret):
    import requests
    tok = requests.post("https://id.barentswatch.no/connect/token", timeout=30, data={
        "grant_type": "client_credentials", "client_id": cid, "client_secret": secret, "scope": "ais"}).json()["access_token"]
    r = requests.get("https://live.ais.barentswatch.no/v1/latest/combined", timeout=120,
                     headers={"Authorization": f"Bearer {tok}"})
    r.raise_for_status()
    for v in r.json():
        stats["decoded"] += 1
        handle(v.get("mmsi"), v.get("name"), v.get("latitude"), v.get("longitude"),
               v.get("speedOverGround"), v.get("courseOverGround"), v.get("trueHeading"),
               v.get("msgtime"), "BarentsWatch / Kystverket AIS (Norway)")
    stats["source"] = "barentswatch"


def collect_tcp():
    frags, buf = {}, b""
    end = time.time() + DURATION
    sock = socket.create_connection((HOST, PORT), timeout=60)
    sock.settimeout(30)
    stats["source"] = "kystverket-tcp"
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
                stats["lines"] += 1
                line = raw.strip()
                i = line.find(b"!")
                if i < 0:
                    continue
                line = line[i:]  # strip tag block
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
                name = d.get("shipname") if mt in (5, 19, 24) else None
                pos = mt in (1, 2, 3, 18, 19)
                handle(d.get("mmsi"), name, d.get("lat") if pos else None, d.get("lon") if pos else None,
                       d.get("speed"), d.get("course"), d.get("heading"), None, "Kystverket AIS (Norway)")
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
    sys.exit(0)  # keep last-known positions; do not fail the workflow
ais["updated"] = now_iso()
ais["stats"] = stats
ais_path.write_text(json.dumps(ais, indent=1, sort_keys=True))
cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True))
print(json.dumps(stats), f"{len(ais['positions'])} rigs with AIS positions")
