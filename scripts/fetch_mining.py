"""Build the mining map dataset: data/mining.json and data/mining_rail.geojson

Sources (each optional — a source that fails is carried over from the previous data/mining.json):
  0  Wikidata mines (CC0) — items that are a mine (Q820477) or a subclass of one, with coordinates.
  1  OpenStreetMap mines (ODbL) — named quarries / mine shafts / industrial=mine with a non-aggregate `resource` tag.
  2  OpenStreetMap workers' accommodation / FIFO camps (ODbL) — Australia, Canada, Chile/Peru.
  3  OurAirports (public domain) — airports with an IATA code or scheduled service, plus Australian mine airstrips.
  4  OpenStreetMap mining & heavy-haul railways (ODbL).
  5  Curated mining ports / export terminals (approximate positions).

Compact format (repeated strings stored once in lookup tables):
  mines:    [lat, lon, name, comm_i, products, status, country_i, operator_i, owner_i, start, end, id, wiki, image, src, airport_i, airport_km]
  camps:    [lat, lon, name, operator_i, capacity, id, country_i, airport_i, airport_km]
  airports: [lat, lon, name, iata, icao, type, scheduled, country_i, town]
  ports:    [lat, lon, name, commodities, approx]
"""
import csv, io, json, math, pathlib, re, time
from collections import Counter, defaultdict
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data/mining.json"
RAIL_OUT = ROOT / "data/mining_rail.geojson"
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter")
SOURCES = [
    {"name": "Wikidata", "license": "CC0", "url": "https://www.wikidata.org/"},
    {"name": "OpenStreetMap", "license": "ODbL — © OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright"},
    {"name": "OpenStreetMap (camps)", "license": "ODbL — © OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright"},
    {"name": "OurAirports", "license": "Public domain", "url": "https://ourairports.com/data/"},
    {"name": "OpenStreetMap (railways)", "license": "ODbL — © OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright"},
    {"name": "RigMap curated ports (approximate)", "license": "CC0", "url": "https://github.com/tandarra/rigmap"},
    {"name": "RigMap curated mines (data/mines_curated.csv)", "license": "CC0", "url": "https://github.com/tandarra/rigmap/blob/main/data/mines_curated.csv"},
    {"name": "Global Energy Monitor — Global Iron Ore Mines Tracker and Global Coal Mine Tracker", "license": "CC BY 4.0", "url": "https://globalenergymonitor.org/"},
]
COMMS = ["Iron ore", "Coal", "Gold", "Copper", "Lithium", "Nickel", "Bauxite", "Uranium", "Rare earths", "Zinc / lead", "Silver", "Diamonds", "Mineral sands", "Other"]
# order matters: first match wins for the primary commodity
COMM_RX = [
    ("Iron ore", r"iron|hematite|haematite|magnetite|taconite|eisen|minerai de fer|ferro"),
    ("Coal", r"coal|lignite|anthracite|kohle|charbon|carv[aã]o|carb[oó]n|bituminous|coking"),
    ("Lithium", r"lithium|spodumene|petalite|lepidolite"),
    ("Diamonds", r"diamond"),
    ("Mineral sands", r"mineral.?sand|ilmenite|rutile|zircon|leucoxene|titanium|heavy.?mineral"),
    ("Bauxite", r"bauxite|alumin"),
    ("Copper", r"copper|chalcopyrite|cuivre|cobre|kupfer"),
    ("Nickel", r"nickel|laterite|pentlandite|cobalt"),
    ("Uranium", r"uranium|uraninite|pitchblende"),
    ("Rare earths", r"rare.?earth|\bree\b|neodymium|monazite|bastn[aä]site|xenotime|yttrium|lanthan"),
    ("Gold", r"gold|\boro\b|ouro"),
    ("Zinc / lead", r"zinc|\blead\b|galena|sphalerite|blei|plomb|plomo"),
    ("Silver", r"silver|argent|plata|prata|silber"),
]
AGGREGATE = {"sand", "gravel", "stone", "limestone", "clay", "aggregate", "aggregates", "rock", "chalk", "granite", "dolomite", "sandstone", "basalt",
             "marble", "slate", "gypsum", "peat", "soil", "dirt", "earth", "fill", "shale", "building_stone", "dimension_stone", "crushed_stone", "lime",
             "quartzite", "gneiss", "porphyry_stone", "loam", "kaolin", "pumice", "scoria", "tuff", "andesite", "diabase", "greywacke", "travertine", "cement"}


def commodity(text):
    t = (text or "").lower().replace("_", " ")
    for k, rx in COMM_RX:
        if re.search(rx, t):
            return k
    return "Other"


T = {k: {} for k in ("comms", "countries", "companies")}
for c in COMMS:
    T["comms"].setdefault(c, len(T["comms"]))
def ix(table, key):
    key = (key or "").strip()
    if table != "comms" and not key:
        return -1
    if key not in T[table]:
        T[table][key] = len(T[table])
    return T[table][key]


def km(a_lat, a_lon, b_lat, b_lon):
    p = math.pi / 180
    h = math.sin((b_lat - a_lat) * p / 2) ** 2 + math.cos(a_lat * p) * math.cos(b_lat * p) * math.sin((b_lon - a_lon) * p / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(h)))


class Grid:
    """1-degree grid for nearest-neighbour lookups."""
    def __init__(self, pts):          # pts: list of (lat, lon, payload)
        self.g = defaultdict(list)
        for p in pts:
            self.g[(math.floor(p[0]), math.floor(p[1]))].append(p)
    def near(self, lat, lon, max_km=1500, k=1):
        cx, cy = math.floor(lat), math.floor(lon)
        found = []
        for ring in range(0, 25):
            for dx in range(-ring, ring + 1):
                for dy in range(-ring, ring + 1):
                    if max(abs(dx), abs(dy)) != ring:
                        continue
                    for p in self.g.get((cx + dx, (cy + dy + 180) % 360 - 180), []):
                        d = km(lat, lon, p[0], p[1])
                        if d <= max_km:
                            found.append((d, p))
            # anything further than `ring` cells away is at least (ring)*~111*cos km away; stop once we have k closer than that
            if len(found) >= k:
                found.sort(key=lambda x: x[0])
                lim = ring * 111 * max(0.2, math.cos(math.radians(min(abs(lat) + ring, 89))))
                if found[k - 1][0] <= lim:
                    return found[:k]
            if ring * 111 * max(0.2, math.cos(math.radians(min(abs(lat), 85)))) > max_km * 1.5:
                break
        found.sort(key=lambda x: x[0])
        return found[:k]


PREV = None
def prev():
    global PREV
    if PREV is None:
        try:
            PREV = json.loads(OUT.read_text())
        except Exception:
            PREV = {}
    return PREV


OFFLINE = bool(__import__("os").environ.get("MINING_OFFLINE"))   # local testing: skip Wikidata / Overpass


T0 = time.time()
OVERPASS_BUDGET = 75 * 60   # stop asking Overpass after this long; failed tiles fall back to the previous file


def overpass(q, label, tries=2, force=False):
    """POST a query; on failure try the next mirror, then go round once more after a pause. None if every attempt failed."""
    if OFFLINE:
        return None
    if not force and time.time() - T0 > OVERPASS_BUDGET:
        print(f"overpass {label}: skipped (time budget used)")
        return None
    for attempt in range(tries):
        for ep in OVERPASS:
            try:
                r = requests.post(ep, data={"data": q}, headers=UA, timeout=200)
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:160]!r}")
                try:
                    data = r.json()
                except ValueError:
                    raise RuntimeError(f"not JSON ({r.headers.get('content-type')}): {r.text[:160]!r}")
                els = data.get("elements", [])
                rem = data.get("remark", "")
                if rem and ("runtime error" in rem or "timed out" in rem) and not els:
                    raise RuntimeError(rem[:200])
                print(f"overpass {label}: ok {ep.split('/')[2]} — {len(els)} elements{'; remark: ' + rem[:160] if rem else ''}")
                return els
            except Exception as e:
                print(f"overpass {label}: failed {ep.split('/')[2]}: {str(e)[:260]}")
                time.sleep(10)
        time.sleep(60)
    return None


def overpass_tiles(body, tiles, label, out="out center tags;", head="[out:json][timeout:180]", force=False):
    """Run the same query over several bounding boxes. Returns (elements, failed_tiles)."""
    found, failed, keys = {}, [], Counter()
    for t in tiles:
        els = overpass(f"{head}[bbox:{t}];({body});{out}", f"{label} {t}", force=force)
        if els is None:
            failed.append(t)
            continue
        for e in els:
            found[(e["type"], e["id"])] = e
            keys.update(e.get("tags", {}).keys())
        time.sleep(3)
    if keys:
        print(f"  {label} tag keys:", [k for k, _ in keys.most_common(30)])
    print(f"{label}: {len(found)} elements from {len(tiles) - len(failed)}/{len(tiles)} tiles")
    return list(found.values()), failed


def in_tiles(lat, lon, tiles):
    for t in tiles:
        s_, w_, n_, e_ = map(float, t.split(","))
        if s_ <= lat <= n_ and w_ <= lon <= e_:
            return True
    return False


WORLD_TILES = [f"{la},{lo},{la + 30},{lo + 45}" for la in (-60, -30, 0, 30, 60) for lo in range(-180, 180, 45)]


# ---------- 3. airports (first: used for nearest airport + countries of OSM points) ----------
CC = {}
AIR_ALL = []        # (lat, lon, iso2) every open airport — used to work out countries
AIRPORTS = []       # kept rows
def load_csv(urls):
    for u in urls:
        try:
            r = requests.get(u, headers=UA, timeout=180)
            r.raise_for_status()
            rows = list(csv.DictReader(io.StringIO(r.text)))
            print(f"csv ok {u}: {len(rows)} rows; fields {list(rows[0].keys()) if rows else []}")
            return rows
        except Exception as e:
            print("csv failed", u, e)
    return []

for r in load_csv(["https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/countries.csv",
                   "https://davidmegginson.github.io/ourairports-data/countries.csv", "https://ourairports.com/data/countries.csv"]):
    CC[r.get("code", "")] = r.get("name", "")
CC.update({"US": "United States", "GB": "United Kingdom", "KR": "South Korea", "KP": "North Korea", "RU": "Russia", "CD": "DR Congo", "CG": "Republic of the Congo"})
COUNTRY_ALIAS = {"United States of America": "United States", "People's Republic of China": "China", "Kingdom of the Netherlands": "Netherlands",
                 "Democratic Republic of the Congo": "DR Congo", "Congo (Kinshasa)": "DR Congo", "Congo (Brazzaville)": "Republic of the Congo",
                 "Russian Federation": "Russia", "Czech Republic": "Czechia", "Republic of Ireland": "Ireland", "Kingdom of Denmark": "Denmark",
                 "Ivory Coast": "Côte d'Ivoire", "Cote d'Ivoire": "Côte d'Ivoire", "State of Palestine": "Palestine", "Türkiye": "Turkey",
                 "Republic of the Congo": "Republic of the Congo", "The Gambia": "Gambia", "Federated States of Micronesia": "Micronesia",
                 "Soviet Union": "Russia", "German Democratic Republic": "Germany", "West Germany": "Germany", "Czechoslovakia": "Czechia",
                 "Kingdom of Great Britain": "United Kingdom", "Kingdom of England": "United Kingdom", "Taiwan, Province of China": "Taiwan"}
def country_name(n):
    n = (n or "").strip()
    return COUNTRY_ALIAS.get(n, n)

AIR_ROWS = load_csv(["https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv",
                     "https://davidmegginson.github.io/ourairports-data/airports.csv", "https://ourairports.com/data/airports.csv"])
for a in AIR_ROWS:
    try:
        lat, lon = round(float(a["latitude_deg"]), 4), round(float(a["longitude_deg"]), 4)
    except (KeyError, ValueError):
        continue
    typ, iso = a.get("type", ""), a.get("iso_country", "")
    if typ == "closed":
        continue
    AIR_ALL.append((lat, lon, iso))
    iata = (a.get("iata_code") or "").strip()
    icao = (a.get("icao_code") or a.get("gps_code") or a.get("ident") or "").strip()
    sched = a.get("scheduled_service") == "yes"
    name = a.get("name", "")
    keep = typ in ("large_airport", "medium_airport", "small_airport") and (iata or sched)
    if not keep and iso == "AU" and typ in ("small_airport", "medium_airport") and re.search(r"mine|minesite|airstrip|aerodrome", name, re.I):
        keep = True
    if keep:
        AIRPORTS.append([lat, lon, name, iata, icao, {"large_airport": "L", "medium_airport": "M"}.get(typ, "S"), 1 if sched else 0,
                         ix("countries", CC.get(iso, iso)), a.get("municipality", "")])
if not AIRPORTS and prev().get("airports"):
    p = prev()
    for r in p["airports"]:
        r = list(r); r[7] = ix("countries", p["countries"][r[7]] if r[7] >= 0 else ""); AIRPORTS.append(r)
    print("airports: reused", len(AIRPORTS), "from the previous file")
print("airports kept:", len(AIRPORTS), Counter(r[5] for r in AIRPORTS))
# airports FIFO workers can fly into: IATA code or scheduled service
FIFO_GRID = Grid([(r[0], r[1], i) for i, r in enumerate(AIRPORTS) if r[3] or r[6]])
CTRY_GRID = Grid([(p[0], p[1], p[2]) for p in AIR_ALL]) if AIR_ALL else None
def nearest_airport(lat, lon):
    h = FIFO_GRID.near(lat, lon, max_km=1500)
    return (h[0][1][2], round(h[0][0])) if h else (-1, None)
def country_at(lat, lon):
    if not CTRY_GRID:
        return ""
    h = CTRY_GRID.near(lat, lon, max_km=300)
    return CC.get(h[0][1][2], h[0][1][2]) if h else ""


# ---------- 4. mining railways (run early, before the slow mine queries, so the time budget never squeezes them out) ----------
RAIL_OPS = "Rio Tinto|BHP|Fortescue|^FMG|Roy Hill|Aurizon|^Vale|^VLI|QNS|Quebec North Shore|Québec North Shore|SNIM|Anglo American|Pilbara|Arc Infrastructure|Hancock|Iron Ore Company|Cartier|ArcelorMittal|Kumba|LKAB|Malmbanan|Sishen|Mineral Resources|Atlas Iron|Whitehaven|Glencore"
AU_TILES = AU_TILES_ALL = ["-26,114,-19,124", "-19,114,-12,130", "-36,113,-26,124", "-36,124,-26,140", "-26,124,-10,140", "-30,140,-20,154", "-20,140,-10,154", "-44,140,-30,154"]   # Pilbara first
RAIL_AU_BODY = ('way["railway"~"^(rail|narrow_gauge)$"]["usage"~"industrial|freight"];'
                'way["railway"~"^(rail|narrow_gauge)$"]["usage"="main"]["operator"~"Aurizon|Arc Infrastructure|ARTC|Australian Rail Track|BHP|Rio Tinto|Fortescue|Roy Hill|Pacific National|Watco|One Rail",i];'
                f'way["railway"~"^(rail|narrow_gauge)$"]["operator"~"{RAIL_OPS}",i];')
RAIL_WORLD_BODY = (f'way["railway"="rail"]["operator"~"{RAIL_OPS}",i];'
                   'way["railway"="rail"]["name"~"Carajás|Vitória a Minas|Sishen|Saldanha|Ofotbanen|Malmbanan|Ore Line|Mauritania|QNS|Chemin de fer Cartier|Bauxite",i];')
rail_feats = []
ways = {}
import os
SKIP_RAIL = bool(os.environ.get("SKIP_RAIL"))   # the main mining job leaves railways to the separate rail job
if SKIP_RAIL:
    AU_TILES = []
RAIL_REGION = os.environ.get("RAIL_REGION", "")   # "au" or "world": the rail job runs them as separate steps, committing after each
W_TILES = [t for t in WORLD_TILES if not in_tiles(-20, 120, [t])] + ["-30,90,0,135"]
if RAIL_REGION == "world":
    AU_TILES = []
# Australia: Geoscience Australia's Foundation Rail Infrastructure (CC BY 4.0) — authoritative and far more reliable than Overpass
GA_RAIL = "https://services.ga.gov.au/gis/rest/services/Foundation_Rail_Infrastructure/MapServer/1/query"
MINING_RAIL_RX = re.compile(r"rio tinto|hamersley|robe river|pilbara|bhp|mt newman|mount newman|goldsworthy|fortescue|\bfmg\b|roy hill|hancock|aurizon|"
                            r"arc infrastructure|brookfield|goonyella|blackwater|moura|newlands|goonyella|hunter valley|coal|\\bore\\b|\\bmines?\\b|mining|bauxite|"
                            r"alcoa|south32|glencore|whitehaven|yancoal|anglo|peabody|mineral resources|atlas iron|one rail|genesee", re.I)
ga_ok = False
if not SKIP_RAIL and RAIL_REGION != "world":
    try:
        off, n_ga, kept = 0, 0, 0
        while True:
            r = requests.get(GA_RAIL, params={"where": "operational_status='Operational'", "outFields": "objectid,name,owner,operator,featuresubtype,alternative_name",
                                              "outSR": 4326, "maxAllowableOffset": 0.0005, "f": "geojson", "resultOffset": off, "resultRecordCount": 2000,
                                              "orderByFields": "objectid"}, headers=UA, timeout=180)
            r.raise_for_status()
            feats = r.json().get("features", [])
            for f in feats:
                pr = f.get("properties") or {}
                if (pr.get("featuresubtype") or "").lower().startswith("tram"):
                    continue
                txt = " ".join(str(pr.get(k) or "") for k in ("name", "owner", "operator", "alternative_name"))
                if not MINING_RAIL_RX.search(txt):
                    continue
                g = f.get("geometry") or {}
                paths = [g["coordinates"]] if g.get("type") == "LineString" else g.get("coordinates", []) if g.get("type") == "MultiLineString" else []
                for i, path in enumerate(paths):
                    ways[f"ga-{pr.get('objectid')}-{i}"] = {"type": "way", "id": f"ga-{pr.get('objectid')}-{i}",
                        "tags": {"name": pr.get("name") or "", "operator": pr.get("operator") or "", "owner": pr.get("owner") or "", "usage": "freight"},
                        "geometry": [{"lon": x, "lat": y} for x, y, *_ in path]}
                    kept += 1
            n_ga += len(feats)
            if len(feats) < 2000:
                break
            off += 2000
        print(f"rail Australia (Geoscience Australia): {n_ga} operational segments, {kept} mining/heavy-haul lines kept")
        ga_ok = kept > 0
    except Exception as e:
        print("rail Australia (Geoscience Australia) failed, falling back to Overpass:", str(e)[:300])
if ga_ok:
    AU_TILES = []
els_au, fail_au = overpass_tiles(RAIL_AU_BODY, AU_TILES, "rail Australia", out="out geom tags;", force=True)
els_w, fail_w = overpass_tiles(RAIL_WORLD_BODY, [] if SKIP_RAIL or RAIL_REGION == "au" else W_TILES, "rail world", out="out geom tags;", force=True)
rail_failed = fail_au + fail_w
# areas not queried this run keep their lines from the previous file
queried_ok = [t for t in AU_TILES + ([] if SKIP_RAIL or RAIL_REGION == "au" else W_TILES) if t not in rail_failed] + (AU_TILES_ALL if ga_ok else [])
rail_failed += {"au": W_TILES, "world": AU_TILES_ALL}.get(RAIL_REGION, [])
rail_failed = [t for t in rail_failed if not (ga_ok and t in AU_TILES_ALL)]
for el in els_au + els_w:
    if el.get("type") == "way" and el.get("geometry"):
        ways[el["id"]] = el
print("rail ways:", len(ways))
try:
    from shapely.geometry import LineString, MultiLineString
    from shapely.ops import linemerge
    HAVE_SHAPELY = True
except Exception as e:
    print("shapely unavailable:", e); HAVE_SHAPELY = False

def norm_op(o):
    o = (o or "").strip()
    for k, rx in (("Rio Tinto", r"rio tinto|hamersley|robe river|pilbara rail"), ("BHP", r"bhp|mt newman|mount newman"), ("Fortescue", r"fortescue|fmg|the pilbara infrastructure"),
                  ("Roy Hill", r"roy hill|hancock"), ("Aurizon", r"aurizon|queensland rail national|qr national"), ("Arc Infrastructure", r"arc infrastructure|brookfield rail|westnet"),
                  ("ARTC", r"artc|australian rail track"), ("Vale", r"^vale|vli|carajás|carajas|vitória a minas"), ("QNS&L", r"qns|quebec north shore|québec north shore"),
                  ("SNIM", r"snim|mauritan"), ("Cartier", r"cartier|arcelormittal"), ("LKAB", r"lkab"), ("Transnet", r"transnet|sishen|saldanha")):
        if re.search(rx, o, re.I):
            return k
    return o
total_km = 0.0
if ways:
    groups = defaultdict(list)
    for w in ways.values():
        t = w.get("tags", {})
        op = norm_op(t.get("operator", "")) or norm_op(t.get("owner", "")) or norm_op(t.get("name", ""))
        name = t.get("name", "")
        groups[(op, name, t.get("usage", ""))].append([(round(p["lon"], 5), round(p["lat"], 5)) for p in w["geometry"]])
    for (op, name, usage), lines in groups.items():
        lines = [l for l in lines if len(l) >= 2]
        if not lines:
            continue
        if HAVE_SHAPELY:
            merged = linemerge(MultiLineString(lines))
            geoms = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
            geoms = [g.simplify(0.0005, preserve_topology=False) for g in geoms]
            parts = [[(round(x, 4), round(y, 4)) for x, y in g.coords] for g in geoms if not g.is_empty]
        else:
            parts = [[(round(x, 4), round(y, 4)) for x, y in l] for l in lines]
        for pts in parts:
            dedup = [pts[0]] + [p for a, p in zip(pts, pts[1:]) if p != a]
            if len(dedup) < 2:
                continue
            seg = sum(km(a[1], a[0], b[1], b[0]) for a, b in zip(dedup, dedup[1:]))
            if seg < 0.3:
                continue
            total_km += seg
            props = {"o": op}
            if name: props["n"] = name
            if usage: props["u"] = usage
            rail_feats.append({"type": "Feature", "properties": props, "geometry": {"type": "LineString", "coordinates": dedup}})
    print(f"rail: {len(rail_feats)} lines, {round(total_km):,} km; by operator", Counter(f['properties']['o'] for f in rail_feats).most_common(20))
if rail_failed:
    try:
        old = json.loads(RAIL_OUT.read_text())
        back = [f for f in old.get("features", []) if in_tiles(f["geometry"]["coordinates"][0][1], f["geometry"]["coordinates"][0][0], rail_failed)
                and not in_tiles(f["geometry"]["coordinates"][0][1], f["geometry"]["coordinates"][0][0], queried_ok)]
        rail_feats += back
        print("rail: reused", len(back), "lines from the previous file for tiles that failed")
    except Exception:
        pass


if SKIP_RAIL:
    try:
        rail_feats = json.loads(RAIL_OUT.read_text()).get("features", [])
    except Exception:
        rail_feats = []
    print("rail: kept", len(rail_feats), "lines from data/mining_rail.geojson (railways job)")
if os.environ.get("RAIL_ONLY"):
    if rail_feats:
        RAIL_OUT.write_text(json.dumps({"type": "FeatureCollection", "features": rail_feats}, separators=(",", ":"), ensure_ascii=False))
    print("rail only: wrote", len(rail_feats), "lines"); raise SystemExit(0)


# ---------- 0. Wikidata mines ----------
mines = {}      # key -> record dict
def sparql(q):
    if OFFLINE:
        return None
    for attempt in range(3):
        try:
            r = requests.get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"},
                             headers={**UA, "Accept": "application/sparql-results+json"}, timeout=300)
            r.raise_for_status()
            return json.loads(r.text, strict=False)["results"]["bindings"]
        except Exception as e:
            print("sparql attempt failed:", str(e)[:300]); time.sleep(20)
    return None

WD_Q = """
SELECT ?item ?itemLabel ?coord ?prodLabel ?opLabel ?ownLabel ?countryLabel ?start ?end ?stateLabel ?typeLabel ?image ?article WHERE {
  ?item wdt:P31/wdt:P279* wd:Q820477; wdt:P625 ?coord; p:P625/psv:P625/wikibase:geoLongitude ?lon.
  FILTER(?lon >= LON0 && ?lon < LON1)
  OPTIONAL { ?item wdt:P1056 ?prod. }
  OPTIONAL { ?item wdt:P137 ?op. }
  OPTIONAL { ?item wdt:P127 ?own. }
  OPTIONAL { ?item wdt:P17 ?country. }
  OPTIONAL { ?item wdt:P571|wdt:P1619 ?start. }
  OPTIONAL { ?item wdt:P576|wdt:P3999|wdt:P730 ?end. }
  OPTIONAL { ?item wdt:P5817 ?state. }
  OPTIONAL { ?item wdt:P31 ?type. }
  OPTIONAL { ?item wdt:P18 ?image. }
  OPTIONAL { ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul,es,fr,de,pt,ru,zh,sv,pl,cs". }
}"""
def wd_band(lon0, lon1, depth=0):
    part = sparql(WD_Q.replace("LON0", str(lon0)).replace("LON1", str(lon1)))
    if part is None and depth < 2 and not OFFLINE:
        mid = (lon0 + lon1) / 2
        a, b = wd_band(lon0, mid, depth + 1), wd_band(mid, lon1, depth + 1)
        return None if a is None or b is None else a + b
    return part

wd_rows, wd_failed = [], []
for lon0 in range(-180, 180, 30):
    part = wd_band(lon0, lon0 + 30)
    print(f"wikidata band {lon0}..{lon0 + 30}: {'FAILED' if part is None else len(part)} rows")
    if part is None:
        wd_failed.append((lon0, lon0 + 30))
        continue
    if part and not wd_rows:
        print("  wikidata fields:", list(part[0].keys()))
    wd_rows += part
    time.sleep(3)
wd_ok = bool(wd_rows)

CLOSED_RX = re.compile(r"closed|abandon|disused|ruin|demolish|decommission|out of (use|service)|former|inactive|flooded|historic|museum|defunct|destroyed", re.I)
if wd_ok and wd_rows:
    agg = {}
    for b in wd_rows:
        v = lambda k: b.get(k, {}).get("value", "")
        qid = v("item").rsplit("/", 1)[-1]
        a = agg.setdefault(qid, {"prods": [], "ops": [], "owns": [], "types": set(), "starts": [], "ends": [], "states": set()})
        a.setdefault("name", v("itemLabel"))
        m = re.match(r"Point\(([-0-9.eE]+) ([-0-9.eE]+)\)", v("coord"))
        if m and "lat" not in a:
            a["lon"], a["lat"] = float(m.group(1)), float(m.group(2))
        for key, src in (("prods", "prodLabel"), ("ops", "opLabel"), ("owns", "ownLabel")):
            x = v(src)
            if x and not re.fullmatch(r"Q\d+", x) and x not in a[key]:
                a[key].append(x)
        if v("typeLabel"): a["types"].add(v("typeLabel"))
        if v("stateLabel"): a["states"].add(v("stateLabel"))
        if v("start"): a["starts"].append(v("start")[:4].lstrip("+"))
        if v("end"): a["ends"].append(v("end")[:4].lstrip("+"))
        if v("countryLabel") and "country" not in a: a["country"] = country_name(v("countryLabel"))
        if v("image") and "image" not in a: a["image"] = requests.utils.unquote(v("image").rsplit("/", 1)[-1]).replace("_", " ")
        if v("article") and "wiki" not in a: a["wiki"] = requests.utils.unquote(v("article").rsplit("/wiki/", 1)[-1])
    skipped = 0
    for qid, a in agg.items():
        if "lat" not in a or not a.get("name") or re.fullmatch(r"Q\d+", a["name"]):
            skipped += 1; continue
        types = " ".join(a["types"]).lower()
        prods = ", ".join(a["prods"])
        # quarries of building stone / gravel etc. are not mines for this map
        if not prods and re.search(r"quarr|gravel|sand pit|clay pit|chalk|limestone|stone", types + " " + a["name"].lower()):
            skipped += 1; continue
        comm = commodity(prods) if prods else commodity(types + " " + a["name"])
        if comm == "Other" and prods and all(p.lower() in AGGREGATE or re.search(r"sand|gravel|stone|clay|limestone|marble|granite", p, re.I) for p in a["prods"]):
            skipped += 1; continue
        # bare records (no commodity, company, article or photo) are mostly bulk imports of tiny historic US prospects — skip them
        if comm == "Other" and not prods and not a["ops"] and not a["owns"] and not a.get("wiki") and not a.get("image"):
            skipped += 1; continue
        closed = bool(a["ends"]) or any(CLOSED_RX.search(s) for s in a["states"]) or bool(re.search(r"former|historic|abandoned|disused|museum", types))
        starts = sorted(s for s in a["starts"] if s.isdigit())
        ends = sorted(s for s in a["ends"] if s.isdigit())
        mines[qid] = {"lat": round(a["lat"], 4), "lon": round(a["lon"], 4), "name": a["name"], "comm": comm, "prods": prods, "status": "c" if closed else "o",
                      "country": a.get("country", ""), "op": a["ops"][0] if a["ops"] else "", "own": a["owns"][0] if a["owns"] else "",
                      "start": starts[0] if starts else "", "end": ends[-1] if ends else "", "id": qid, "wiki": a.get("wiki", ""), "image": a.get("image", ""), "src": 0}
    print(f"wikidata: {len(mines)} mines kept, {skipped} skipped (no coords/label, aggregate quarry or bare record);",
          "by commodity", Counter(m["comm"] for m in mines.values()).most_common(), "by status", Counter(m["status"] for m in mines.values()))


def reuse_mines(src, keep=None):
    """Carry a source's mines over from the previous file (optionally only those where keep(row) is true)."""
    p = prev()
    n = 0
    for r in p.get("mines", []):
        if r[14] != src or r[11] in mines or (keep and not keep(r)):
            continue
        g = lambda tbl, i: p[tbl][i] if i is not None and i >= 0 else ""
        mines[r[11]] = {"lat": r[0], "lon": r[1], "name": r[2], "comm": p["comms"][r[3]], "prods": r[4], "status": r[5], "country": g("countries", r[6]),
                        "op": g("companies", r[7]), "own": g("companies", r[8]), "start": r[9], "end": r[10], "id": r[11], "wiki": r[12], "image": r[13], "src": src}
        n += 1
    print(f"source {src}: unavailable{' (some areas)' if keep else ''} — reused {n} mines from the previous file")

if not mines:
    reuse_mines(0)
elif wd_failed:
    reuse_mines(0, lambda r: any(a <= r[1] < b for a, b in wd_failed))


# ---------- 1. OpenStreetMap mines ----------
STOP = set("mine mines mining minesite pit pits open cut opencut underground project operation operations quarry the and of de la mina mine's "
           "gold coal iron ore copper nickel lithium no hub site deposit complex colliery shaft north south east west upper lower new old mt mount".split())
def toks(name):
    return {t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(t) > 2 and t not in STOP}

agg_rx = "|".join(sorted(AGGREGATE))
OSM_MINES_BODY = (f'nwr["landuse"="quarry"]["name"]["resource"]["resource"!~"^({agg_rx})(;.*)?$",i];'
                  f'nwr["man_made"="mineshaft"]["name"]["resource"]["resource"!~"^({agg_rx})(;.*)?$",i];'
                  'nwr["industrial"="mine"]["name"];')
els, osm_failed = overpass_tiles(OSM_MINES_BODY, WORLD_TILES, "osm mines")
if len(osm_failed) == len(WORLD_TILES):
    els = None
if els is None:
    reuse_mines(1)
else:
    mgrid = defaultdict(list)
    for m in mines.values():
        mgrid[(round(m["lat"] / 0.03), round(m["lon"] / 0.03))].append(m)
    wd_ids = {m["id"] for m in mines.values() if m["src"] == 0}
    added = merged = skipped = 0
    for el in els:
        c = el if el["type"] == "node" else el.get("center")
        t = el.get("tags", {})
        if not c or not t.get("name"):
            continue
        res = t.get("resource", "").lower()
        if res and all(x.strip() in AGGREGATE for x in res.split(";")):
            skipped += 1; continue
        comm = commodity(res.replace(";", " ") + " " + t.get("product", "")) if res else commodity(t["name"] + " " + t.get("product", ""))
        if not res and comm == "Other" and re.search(r"quarr|gravel|sand|stone|clay|aggregate", t["name"], re.I):
            skipped += 1; continue
        lat, lon = round(c["lat"], 4), round(c["lon"], 4)
        if t.get("wikidata") in wd_ids:
            m = mines[t["wikidata"]]
            if m["comm"] == "Other" and comm != "Other": m["comm"] = comm
            merged += 1; continue
        nt = toks(t["name"])
        hit = None
        cx, cy = round(lat / 0.03), round(lon / 0.03)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for m in mgrid.get((cx + dx, cy + dy), []):
                    if km(lat, lon, m["lat"], m["lon"]) <= 3 and (m["name"].lower() == t["name"].lower() or (nt and nt & toks(m["name"]))):
                        hit = m; break
        if hit:
            if hit["comm"] == "Other" and comm != "Other": hit["comm"] = comm
            if not hit["op"] and t.get("operator"): hit["op"] = t["operator"]
            merged += 1; continue
        closed = bool(t.get("historic") or t.get("disused") in ("yes",) or t.get("abandoned") == "yes" or re.search(r"disused|abandoned|historic", t.get("end_date", "") + t.get("note", ""), re.I))
        wp = t.get("wikipedia", "")
        rec = {"lat": lat, "lon": lon, "name": t["name"], "comm": comm, "prods": res.replace(";", ", ").replace("_", " "), "status": "c" if closed else "o",
               "country": "", "op": t.get("operator", ""), "own": t.get("owner", ""), "start": (t.get("start_date") or "")[:4], "end": (t.get("end_date") or "")[:4],
               "id": f"osm-{el['type'][0]}{el['id']}", "wiki": wp.split(":", 1)[-1].replace(" ", "_") if wp.startswith("en:") else "",
               "image": (t.get("wikimedia_commons") or "").replace("File:", "") if (t.get("wikimedia_commons") or "").startswith("File:") else "", "src": 1}
        mines[rec["id"]] = rec
        mgrid[(cx, cy)].append(rec)
        added += 1
    print(f"osm mines: {added} added, {merged} merged into existing, {skipped} aggregate quarries skipped")
    if osm_failed:
        reuse_mines(1, lambda r: in_tiles(r[0], r[1], osm_failed))

for m in mines.values():
    if not m["country"]:
        m["country"] = country_at(m["lat"], m["lon"])


# ---------- 2. FIFO / workers' camps ----------
CAMP_TILES = ["-45,110,-25,130", "-25,110,-9,130", "-45,130,-25,155", "-25,130,-9,155",          # Australia
              "41,-141,60,-110", "41,-110,60,-80", "41,-80,60,-52", "60,-141,72,-52",               # Canada
              "-56,-82,-30,-64", "-30,-82,-3,-64"]                                                     # Chile / Peru / Andes
NEG = re.compile(r"retire|aged|senior|lifestyle|holiday|tourist|caravan|cabin park|tourist park|student|school|scout|guide|church|youth|bible|christian|"
                 r"camping|campground|camp ?site|campsite|summer camp|day camp|boot camp|army|military|barracks|prison|correctional|detention|refugee|vialidad|"
                 r"golf|resort|ski|olympic|athlete|shopping|retail|medical|hospital|nursing|care|over 50|over-50|manufactured home|mobile home|rv park|fishing|hunting", re.I)
STRONG = re.compile(r"mine|mining|minera|minesite|worker|workforce|fifo|construction|accommodation village|accommodation camp|civeo|\bess\b|sodexo|compass|"
                    r"ausco|atco|aramark|open cut|campamento|man ?camp|work ?camp|lodge.*(oil|mine)", re.I)
CAMP_BODY = ('nwr["name"~"(camp|village|accommodation|lodge|campamento)",i]["landuse"~"^(residential|construction|industrial)$"];'
             'nwr["residential"~"work_camp|workers_camp|workers_accommodation",i];'
             'nwr["building"="dormitory"]["name"];'
             'nwr["tourism"~"^(hostel|motel)$"]["name"~"(camp|village|campamento)",i];'
             'nwr["camp_type"~"work|workers",i]["name"];')
camps = []
els, camp_failed = overpass_tiles(CAMP_BODY, CAMP_TILES, "camps")
if True:
    for el in els:
        c = el if el["type"] == "node" else el.get("center")
        t = el.get("tags", {})
        name = t.get("name", "")
        if not c or not name:
            continue
        if t.get("tourism") in ("camp_site", "caravan_site") or NEG.search(name) or NEG.search(t.get("operator", "")):
            continue
        cap = t.get("beds") or t.get("capacity") or t.get("capacity:persons") or ""
        m = re.match(r"\d+", cap)
        camps.append({"lat": round(c["lat"], 4), "lon": round(c["lon"], 4), "name": name, "op": t.get("operator", "") or t.get("brand", ""),
                      "cap": int(m.group()) if m else 0, "id": f"osm-{el['type'][0]}{el['id']}", "strong": bool(STRONG.search(name + " " + t.get("operator", "") + " " + t.get("residential", "") + " " + t.get("building", ""))),
                      "country": ""})
# keep weak matches (a "village" or "lodge") only when an operating mine is close by
mine_grid = Grid([(m["lat"], m["lon"], m["id"]) for m in mines.values() if m["status"] == "o"])
kept, seen = [], set()
for c in camps:
    if c["id"] in seen:
        continue
    seen.add(c["id"])
    near = mine_grid.near(c["lat"], c["lon"], max_km=60)
    if c["strong"] or (near and near[0][0] <= 40):
        kept.append(c)
camps = kept
if camp_failed:
    p = prev()
    n = 0
    for r in p.get("camps", []):
        if in_tiles(r[0], r[1], camp_failed):
            camps.append({"lat": r[0], "lon": r[1], "name": r[2], "op": p["companies"][r[3]] if r[3] >= 0 else "", "cap": r[4], "id": r[5],
                          "country": p["countries"][r[6]] if r[6] >= 0 else ""})
            n += 1
    print("camps: reused", n, "from the previous file for tiles that failed")
for c in camps:
    if not c.get("country"):
        c["country"] = country_at(c["lat"], c["lon"])
print("camps kept:", len(camps), Counter(c["country"] for c in camps).most_common(8), "operators", Counter(c["op"] for c in camps if c["op"]).most_common(15))


# ---------- 5. curated ports ----------
PORTS = [
    (-20.31, 118.58, "Port Hedland", "Iron ore (BHP, Fortescue, Roy Hill), lithium, manganese"),
    (-20.66, 116.71, "Dampier (Parker Point / East Intercourse Island)", "Iron ore (Rio Tinto)"),
    (-20.59, 117.18, "Cape Lambert (Port Walcott)", "Iron ore (Rio Tinto)"),
    (-21.28, 149.30, "Hay Point / Dalrymple Bay", "Metallurgical coal"),
    (-19.86, 148.08, "Abbot Point", "Coal"),
    (-23.83, 151.25, "Gladstone", "Coal, alumina, bauxite, LNG"),
    (-32.92, 151.79, "Newcastle", "Thermal coal"),
    (-33.87, 121.90, "Esperance", "Iron ore, nickel, grain"),
    (-28.78, 114.60, "Geraldton", "Iron ore, mineral sands, grain"),
    (-12.20, 141.85, "Weipa", "Bauxite"),
    (-2.57, -44.37, "Ponta da Madeira (São Luís)", "Iron ore (Vale, Carajás)"),
    (-20.29, -40.24, "Tubarão (Vitória)", "Iron ore (Vale)"),
    (50.20, -66.38, "Sept-Îles", "Iron ore (IOC, Rio Tinto)"),
    (20.85, -17.04, "Nouadhibou (Point Central)", "Iron ore (SNIM)"),
    (-28.80, 32.08, "Richards Bay Coal Terminal", "Thermal coal"),
    (-33.03, 17.95, "Saldanha Bay", "Iron ore (Kumba)"),
    (68.43, 17.42, "Narvik", "Iron ore (LKAB)"),
    (-38.16, 174.68, "Taharoa offshore loading terminal", "Ironsand (Taharoa Ironsands)"),
]
ports = [[la, lo, n, c, 1] for la, lo, n, c in PORTS]


def _tok(n):
    return set(re.findall(r"[a-z]{3,}", (n or "").lower())) - {"mine", "mines", "mining", "the", "and", "project", "opencast", "pit", "coal", "iron", "ore"}


# ---------- 7. Global Energy Monitor mine trackers (data/gem-mining/*.xlsx; CC BY 4.0) ----------
def _gem_status(st):
    st = (st or "").lower()
    return "o" if st.startswith("operat") else "p" if re.search(r"propos|develop|construct|permit|explor", st) else "c" if re.search(r"mothball|retired|closed|idle", st) else None
def _owner(x):
    return re.sub(r"\s*\[[\d.]+%\]", "", (x or "").split(";")[0]).strip()
try:
    import openpyxl, glob
    gem_n = gem_m = 0
    for path in sorted(glob.glob(str(ROOT / "data/gem-mining/*.xlsx"))):
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for ws in wb.worksheets:
            it = ws.iter_rows(values_only=True)
            hdr = [str(h or "").strip() for h in (next(it, None) or [])]
            if not ({"Coordinates", "Latitude"} & set(hdr)):
                continue
            iron = "Coordinates" in hdr
            for row in it:
                r = dict(zip(hdr, row))
                try:
                    if iron:
                        la, lo = [float(x) for x in str(r["Coordinates"]).split(",")[:2]]
                    else:
                        la, lo = float(r["Latitude"]), float(r["Longitude"])
                except (TypeError, ValueError, KeyError):
                    continue
                st = _gem_status(r.get("Operating status") if iron else (r.get("Status") or ("closed" if ws.title.lower().startswith("closed") else "")))
                if not st:
                    continue
                name = (r.get("Asset name (English)") if iron else r.get("Mine Name")) or ""
                comm = "Iron ore" if iron else "Coal"
                prods = "" if iron else (r.get("Coal Type") or "")
                op = _owner(r.get("Owner (English)") if iron else r.get("Owners"))
                par = _owner(r.get("Parent (English)") if iron else r.get("Parent Company"))
                start = str(r.get("Start date") if iron else r.get("Opening Year") or "")[:4]
                end = str(r.get("Stop date") if iron else r.get("Closing Year") or "")[:4]
                gid = str(r.get("GEM asset ID") or r.get("GEM Mine ID") or name)
                wiki = r.get("GEM wiki page") or r.get("GEM Wiki Page (ENG)") or ""
                rec = {"lat": round(la, 4), "lon": round(lo, 4), "name": name, "comm": comm, "prods": prods, "status": st,
                       "country": r.get("Country/area") or r.get("Country / Area") or "", "op": op, "own": par if par != op else "",
                       "start": start if start.isdigit() else "", "end": end if end.isdigit() else "", "id": "gem-" + gid, "wiki": "", "image": "", "src": 7,
                       "note": wiki}
                # replace the same mine from Wikidata/OSM (same commodity within 3 km, or shared name words within 10 km); keep its article and photo
                for k in [k for k, m in mines.items() if m["src"] in (0, 1) and m["comm"] in (comm, "Other") and
                          (km(la, lo, m["lat"], m["lon"]) < 3 or (km(la, lo, m["lat"], m["lon"]) < 10 and _tok(m["name"]) & _tok(name)))]:
                    rec["wiki"] = rec["wiki"] or mines[k]["wiki"]; rec["image"] = rec["image"] or mines[k]["image"]
                    del mines[k]; gem_m += 1
                mines[rec["id"]] = rec
                gem_n += 1
    print(f"GEM mines: {gem_n} added, replacing {gem_m} Wikidata/OSM duplicates")
except Exception as e:
    print("GEM mines failed:", e)

# ---------- 6. curated mines (fills gaps in Wikidata/OSM; replaces near-duplicates) ----------
for c in csv.DictReader(open(ROOT / "data/mines_curated.csv", encoding="utf-8")):
    la, lo = float(c["lat"]), float(c["lon"])
    for k in [k for k, m in mines.items() if km(la, lo, m["lat"], m["lon"]) < 5 and _tok(m["name"]) & _tok(c["name"])]:
        print("curated", c["name"], "replaces", mines[k]["name"]); del mines[k]
    mines[c["id"]] = {"lat": la, "lon": lo, "name": c["name"], "comm": c["commodity"] if c["commodity"] in COMMS else "Other", "prods": c["products"],
                      "status": c["status"] or "o", "country": c["country"], "op": c["operator"], "own": c["owner"], "start": c["start"], "end": c["end"],
                      "id": c["id"], "wiki": c["wiki"], "image": "", "src": 6, "note": c.get("note", "")}
print("curated mines:", sum(1 for m in mines.values() if m["src"] == 6))

# ---------- write ----------
if not mines:
    raise SystemExit("no mines")
total_km = sum(km(a[1], a[0], b[1], b[0]) for f in rail_feats for a, b in zip(f["geometry"]["coordinates"], f["geometry"]["coordinates"][1:]))
mine_rows = []
for m in sorted(mines.values(), key=lambda m: (m["lat"], m["lon"])):
    ai, ak = nearest_airport(m["lat"], m["lon"])
    mine_rows.append([m["lat"], m["lon"], m["name"], T["comms"].get(m["comm"], 13), m["prods"] if m["prods"].lower() != m["comm"].lower() else "", m["status"],
                      ix("countries", m["country"]), ix("companies", m["op"]), ix("companies", m["own"]), m["start"], m["end"], m["id"], m["wiki"], m["image"],
                      m["src"], ai, ak] + ([m["note"]] if m.get("note") else []))
camp_rows = []
for c in camps:
    ai, ak = nearest_airport(c["lat"], c["lon"])
    camp_rows.append([c["lat"], c["lon"], c["name"], ix("companies", c["op"]), c["cap"], c["id"], ix("countries", c["country"]), ai, ak])
out = {"updated": time.strftime("%Y-%m-%d"), "sources": SOURCES,
       "columns": {"mines": ["lat", "lon", "name", "comm_i", "products", "status", "country_i", "operator_i", "owner_i", "start", "end", "id", "wiki", "image", "src", "airport_i", "airport_km"],
                   "camps": ["lat", "lon", "name", "operator_i", "capacity", "id", "country_i", "airport_i", "airport_km"],
                   "airports": ["lat", "lon", "name", "iata", "icao", "type", "scheduled", "country_i", "town"],
                   "ports": ["lat", "lon", "name", "commodities", "approx"]},
       "comms": list(T["comms"]), "countries": list(T["countries"]), "companies": list(T["companies"]),
       "mines": mine_rows, "camps": camp_rows, "airports": AIRPORTS, "ports": ports, "rail_km": round(total_km)}
OUT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
RAIL_OUT.write_text(json.dumps({"type": "FeatureCollection", "features": rail_feats}, separators=(",", ":"), ensure_ascii=False))
print(f"wrote {OUT.name}: {len(mine_rows)} mines (by source {Counter(r[14] for r in mine_rows)}), {len(camp_rows)} camps, {len(AIRPORTS)} airports, {len(ports)} ports; "
      f"{OUT.stat().st_size / 1e6:.2f} MB; rail {len(rail_feats)} lines {RAIL_OUT.stat().st_size / 1e6:.2f} MB")
