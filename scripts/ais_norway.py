"""Collect live AIS positions for rigs from the Norwegian Coastal Administration
(Kystverket) open AIS stream and write data/ais.json.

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
import csv, json, re, socket, sys, time, pathlib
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


frags = {}
stats = {"lines": 0, "decoded": 0, "names": 0, "positions": 0, "errors": 0}
end = time.time() + DURATION
buf = b""
sock = socket.create_connection((HOST, PORT), timeout=30)
sock.settimeout(30)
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

            mmsi = str(d.get("mmsi", ""))
            mt = d.get("msg_type")
            if mt in (5, 24, 19) and d.get("shipname"):
                rid = match_name(d["shipname"])
                if rid and mmsi not in mmsi_map:
                    mmsi_map[mmsi] = rid
                    cache[mmsi] = {"id": rid, "ais_name": d["shipname"].strip(), "learned": now_iso()}
                    stats["names"] += 1
                    print(f"learned {mmsi} = {d['shipname'].strip()} -> {rid}")
            if mt in (1, 2, 3, 18, 19) and mmsi in mmsi_map:
                lat, lon = d.get("lat"), d.get("lon")
                if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
                    continue
                rid = mmsi_map[mmsi]
                ais["positions"][rid] = {
                    "lat": round(lat, 5), "lon": round(lon, 5), "mmsi": mmsi,
                    "sog": d.get("speed"), "cog": d.get("course"), "heading": d.get("heading"),
                    "ts": now_iso(), "source": "Kystverket AIS (Norway)",
                }
                stats["positions"] += 1
finally:
    sock.close()

ais["updated"] = now_iso()
ais["stats"] = stats
ais_path.write_text(json.dumps(ais, indent=1, sort_keys=True))
cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True))
print(json.dumps(stats), f"{len(ais['positions'])} rigs with AIS positions")
