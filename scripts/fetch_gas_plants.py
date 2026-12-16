"""Onshore gas processing plants and oil & gas production facilities: data/gas_plants.json

Sources (each optional — a failing source keeps its rows from the previous file):
  0. USA — EIA "Natural Gas Processing Plants" (EIA-757), public domain, ArcGIS FeatureServer
     (falls back to the HIFLD Open copy of the same layer).
  1. Canada & Mexico — "Natural Gas Processing Plants", North American Cooperation on Energy Information (NACEI),
     Natural Resources Canada, Open Government Licence – Canada. US rows from NACEI are used only if EIA fails.
  2. OpenStreetMap — named gas plants, production / processing facilities in small boxes where the official
     registers are thin (Alaska North Slope and Cook Inlet, Papua New Guinea, Indonesia's LNG feed areas, Kitimat),
     via the Overpass API. © OpenStreetMap contributors, ODbL.
Rows within 2 km of a hand-curated facility (data/countries/) or of an earlier source are dropped (curated wins).

Row format: [lat, lon, name, operator, status, capacity, country, state, source_index, ref, kind]
  status = producing | idle | decommissioned | unknown ;  kind = gas_plant | cpf | compressor | terminal | refinery | platform
"""
import csv, json, math, pathlib, re, sys, time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data/gas_plants.json"
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}
SOURCES = [
    {"name": "US EIA — Natural Gas Processing Plants", "license": "Public domain (US Government)", "url": "https://atlas.eia.gov/datasets/eia::natural-gas-processing-plants"},
    {"name": "NACEI / Natural Resources Canada — Natural Gas Processing Plants", "license": "Open Government Licence – Canada",
     "url": "https://open.canada.ca/data/en/dataset/636b9550-3700-4e66-8259-5cfc8159a784"},
    {"name": "OpenStreetMap — oil & gas facilities", "license": "ODbL — © OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright"},
]
# EIA's ArcGIS FeatureServer for this layer now answers "Token Required" — we don't work around that; the public
# shapefile download from EIA's map-data page is used instead (skipped if EIA refuses it too).
EIA_ZIP = ["https://www.eia.gov/maps/map_data/NaturalGas_ProcessingPlants_US_EIA.zip"]
NACEI = ["https://geoappext.nrcan.gc.ca/arcgis/rest/services/NACEI/energy_infrastructure_of_north_america_en/MapServer/4"]
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter")
# small boxes (S,W,N,E) where official registers don't cover production facilities
BOXES = {
    "Alaska North Slope": "69.9,-152.6,70.6,-146.4",
    "Alaska Cook Inlet": "59.6,-152.2,61.4,-150.6",
    "PNG Highlands": "-7.2,142.4,-5.6,144.2",
    "PNG Gulf and Port Moresby": "-9.7,144.0,-7.6,147.4",
    "Indonesia Bontang-Mahakam": "-1.4,116.7,0.4,117.9",
    "Indonesia Tangguh": "-2.7,132.7,-2.0,133.6",
    "Indonesia Cepu": "-7.4,111.4,-6.9,112.1",
    "Indonesia Rokan": "0.4,100.8,2.2,102.0",
    "Indonesia Natuna": "3.0,105.5,5.0,108.5",
    "Indonesia Senoro": "-1.6,122.2,-0.8,123.2",
    "Indonesia Arun-Lhokseumawe": "4.9,96.8,5.4,97.4",
    "Indonesia South Sumatra": "-3.8,103.4,-2.0,104.6",
    "Kitimat": "53.8,-129.0,54.2,-128.4",
}
OVERPASS_BUDGET = 14 * 60
COUNTRY_OF = lambda label: ("United States" if label.startswith("Alaska") else "Papua New Guinea" if label.startswith("PNG")
                            else "Indonesia" if label.startswith("Indonesia") else "Canada")
T0 = time.time()

prev = json.loads(OUT.read_text()) if OUT.exists() else {"rows": []}
rows, ok = [], {0: False, 1: False}


def pick(rec, *keys):
    low = {k.lower(): v for k, v in rec.items()}
    for k in keys:
        v = low.get(k.lower())
        if v not in (None, "", " ") and str(v).strip().upper() not in ("NOT AVAILABLE", "NULL", "N/A"):
            return str(v).strip()
    return ""


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def arcgis(url):
    """Every feature of an ArcGIS layer as (lat, lon, attributes)."""
    meta = requests.get(url, params={"f": "json"}, headers=UA, timeout=120).json()
    if "error" in meta:
        raise RuntimeError(meta["error"])
    print(" layer:", meta.get("name"), "| fields:", [f["name"] for f in meta.get("fields", [])])
    step = min(int(meta.get("maxRecordCount") or 1000), 2000)
    off, out = 0, []
    while True:
        r = requests.get(url + "/query", params={"where": "1=1", "outFields": "*", "f": "json", "outSR": 4326, "returnGeometry": "true",
                                                 "resultOffset": off, "resultRecordCount": step}, headers=UA, timeout=300)
        r.raise_for_status()
        j = r.json()
        if "error" in j:
            raise RuntimeError(j["error"])
        fs = j.get("features", [])
        for f in fs:
            g = f.get("geometry") or {}
            if g.get("x") is not None and g.get("y") is not None:
                out.append((g["y"], g["x"], f.get("attributes") or {}))
        off += len(fs)
        if not fs or not j.get("exceededTransferLimit") and len(fs) < step:
            break
    if out:
        print(" sample:", {k: v for k, v in list(out[0][2].items())[:30]})
    return out


def km(a, b, c, d):
    p = math.pi / 180
    return 6371 * math.hypot((d - b) * p * math.cos((a + c) / 2 * p), (c - a) * p)


def cap_text(v, unit="MMcf/d"):
    n = num(v)
    return f"{n:,.0f} {unit}" if n else ""


# ---------------- 0. EIA (USA) — shapefile from EIA's map-data page
def eia_rows(zbytes):
    import io, zipfile, shapefile
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    base = [n for n in z.namelist() if n.lower().endswith(".shp")][0][:-4]
    prj = z.read(base + ".prj").decode(errors="ignore") if base + ".prj" in z.namelist() else ""
    sf = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")))
    tf = None
    if prj and "PROJCS" in prj:
        from pyproj import CRS, Transformer
        tf = Transformer.from_crs(CRS.from_wkt(prj), "EPSG:4326", always_xy=True)
    print(" EIA fields:", [f[0] for f in sf.fields[1:]], "| projected:", bool(tf))
    for sr in sf.iterShapeRecords():
        if not sr.shape.points:
            continue
        x, y = sr.shape.points[0]
        if tf:
            x, y = tf.transform(x, y)
        yield y, x, sr.record.as_dict()


for url in EIA_ZIP:
    try:
        print("EIA:", url)
        r = requests.get(url, headers=UA, timeout=300)
        r.raise_for_status()
        n = 0
        for lat, lon, a in eia_rows(r.content):
            if n == 0:
                print(" sample:", a)
            name = pick(a, "Plant_Name", "PLANT_NAME", "NAME", "Plant")
            if not name or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            cap = pick(a, "Plant_Capa", "PLANT_CAPA", "CAPACITY", "Capacity_MMcfd", "PLANTCAP", "Capacity")
            flow = pick(a, "Plant_Flow", "PLANT_FLOW", "FLOW", "AVG_FLOW")
            status = pick(a, "STATUS", "Status").lower()
            rows.append([round(lat, 5), round(lon, 5), name.title() if name.isupper() else name, pick(a, "Company", "COMPANY", "OPERATOR", "Owner", "OWNER"),
                         "idle" if re.search(r"idle|inactive|shut", status) else "producing",
                         " · ".join(x for x in (cap_text(cap) and f"capacity {cap_text(cap)}", cap_text(flow) and f"avg flow {cap_text(flow)}") if x),
                         "United States", pick(a, "State", "STATE"), 0, " ".join(x for x in (pick(a, "Source", "SOURCE"), pick(a, "Period", "SOURCEDATE", "Source_Dat")) if x), "gas_plant"])
            n += 1
        print(f"EIA rows: {n}")
        if n:
            ok[0] = True
            break
    except Exception as e:
        print("EIA failed:", str(e)[:300])

# ---------------- 1. NACEI (Canada, Mexico; USA if EIA failed)
try:
    for url in NACEI:
        print("NACEI:", url)
        n = 0
        for lat, lon, a in arcgis(url):
            country = pick(a, "Country", "COUNTRY", "Country_EN", "Pays")
            if re.search(r"united states|usa|^us$", country, re.I) and ok[0]:
                continue
            name = pick(a, "Facility", "Facility_Name", "FacilityName", "Plant_Name", "Name", "NAME")
            if not name:
                continue
            cap = pick(a, "Capa_MMcfd", "Capacity_Mmcfd", "Capacity_MMcfd", "Capacity", "Total_Capacity", "Capacity_mmcf_d")
            rows.append([round(lat, 5), round(lon, 5), name, pick(a, "Owner", "Operator", "Company", "OWNER", "Owner_Name", "Operator_Name"), "producing",
                         cap_text(cap) and f"capacity {cap_text(cap)}", {"USA": "United States", "US": "United States"}.get(country, country) or "Canada",
                         pick(a, "StateProv", "State_Prov", "Province", "State", "StateProvince", "Prov_State"), 1,
                         " ".join(x for x in (pick(a, "Source", "Data_Source"), re.sub(r"^(\d{4})(\d{2})$", r"\1-\2", pick(a, "Period", "Year"))) if x), "gas_plant"])
            n += 1
        print(f"NACEI rows: {n}")
        ok[1] = n > 0
except Exception as e:
    print("NACEI failed:", str(e)[:300])

for si in (0, 1):
    if not ok[si]:
        old = [r for r in prev.get("rows", []) if r[8] == si]
        print(f"source {si} failed — keeping {len(old)} rows from the previous file")
        rows += old


# ---------------- 2. OpenStreetMap
NAME_RX = r"(gas|lng|plant|processing|production|facility|flow ?station|gathering|cpf|central|compress|conditioning|treat|separat|manifold|terminal|oil|kilang|stasiun|pengumpul|blok|lapangan)"
# light query (no regex on the server — the public mirrors are overloaded); names are filtered here instead
BODY = ('nwr["man_made"~"^(works|petroleum_well_cluster|compressor_station|pumping_station)$"]["name"];'
        'nwr["industrial"]["name"];'
        'way["landuse"="industrial"]["name"];'
        'nwr["power"="plant"]["name"];')


def overpass(q, label):
    for attempt in range(2):
        for ep in OVERPASS:
            if time.time() - T0 > OVERPASS_BUDGET:
                print(f"overpass {label}: skipped (time budget used)")
                return None
            try:
                r = requests.post(ep, data={"data": q}, headers=UA, timeout=150)
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}")
                d = r.json()
                rem = d.get("remark", "")
                if rem and not d.get("elements"):
                    raise RuntimeError(rem[:160])
                print(f"overpass {label}: {len(d.get('elements', []))} elements via {ep.split('/')[2]}")
                return d.get("elements", [])
            except Exception as e:
                print(f"overpass {label}: {ep.split('/')[2]} failed: {str(e)[:200]}")
                time.sleep(8)
        time.sleep(30)
    return None


def osm_kind(name, tags):
    t = (name + " " + " ".join(f"{k}={v}" for k, v in tags.items())).lower()
    if tags.get("seamark:type") == "platform" or tags.get("man_made") == "offshore_platform":
        return "platform"
    if re.search(r"refiner|kilang", t):
        return "refinery"
    if re.search(r"compress|pump(ing)? station", t):
        return "compressor"
    if re.search(r"terminal|tank farm|storage", t):
        return "terminal"
    if re.search(r"gas (plant|processing|conditioning|treat)|lng|central gas", t):
        return "gas_plant"
    return "cpf"


# keep a feature only if it is clearly oil & gas: an oil/gas industrial tag, or an unambiguous name
OILGAS_TAG = re.compile(r"^(oil|gas|oil_gas|oil_and_gas|natural_gas|petroleum|lng|gas_processing|wellsite|refinery)$", re.I)
STRONG = re.compile(r"gas (plant|processing|conditioning|treatment|facilit)|\blng\b|production facilit|processing facilit|central (processing|production|gas|facilit)|"
                    r"\bcpf\b|gathering (station|center|centre)|flow ?station|oil ?field|ladang minyak|pump(ing)? station|compressor station|oil terminal|"
                    r"crude|refiner|kilang|terminal bbm|fuel terminal|tank farm", re.I)
SKIP = re.compile(r"\b(school|camp|airport|airstrip|hotel|office|warehouse|yard|workshop|power station|substation|water|waste|landfill|recycl|cement|sawmill|"
                  r"timber|palm|rubber|sugar|brick|quarry|fish|food|garment|textile|rice|coffee|church|clinic|police|market|shop|plaza|container|cargo|"
                  r"peti kemas|pelindo|banjir|bisnis|agrindustri|samator|emporium|sgs|marine terminal|petro marine)\b", re.I)


prev_osm = {}
for r in prev.get("rows", []):
    if r[8] == 2:
        prev_osm.setdefault(r[7], []).append(r)
for label, box in BOXES.items():
    els = overpass(f"[out:json][timeout:60][bbox:{box}];({BODY});out center tags;", label)
    if els is None:
        old = [r for r in prev_osm.get(label, []) if not SKIP.search(r[2])]
        rows += old
        print(f"  {label}: kept {len(old)} rows from the previous file")
        continue
    n = 0
    for e in els:
        tg = e.get("tags", {})
        name = tg.get("name:en") or tg.get("name") or ""
        c = e.get("center") or e
        if not name or c.get("lat") is None or SKIP.search(name):
            continue
        tagged = bool(OILGAS_TAG.match(tg.get("industrial", ""))) or bool(re.search(r"oil|gas|petrol", tg.get("product", "") + tg.get("substance", ""), re.I))
        if not (tagged or STRONG.search(name)):
            continue
        status = "decommissioned" if re.search(r"disused|abandoned|demolished", " ".join(tg.keys()) + " " + tg.get("operational_status", ""), re.I) else "producing"
        rows.append([round(c["lat"], 5), round(c["lon"], 5), name, tg.get("operator", ""), status, tg.get("capacity", ""),
                     COUNTRY_OF(label), label, 2, f"{e['type'][0]}{e['id']}", osm_kind(name, tg)])
        n += 1
    print(f"  {label}: {n} named facilities")
    time.sleep(3)

# ---------------- de-duplicate: curated facilities win, then earlier sources
cur = []
for f in sorted((ROOT / "data/countries").glob("*/facilities.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8")):
        try:
            cur.append((float(r["lat"]), float(r["lon"])))
        except (TypeError, ValueError):
            pass
gem = []   # GEM LNG terminals (data/gem_lng.json) — an OSM "LNG plant" there is the same site
try:
    g = json.loads((ROOT / "data/gem_lng.json").read_text())
    ix = {c: i for i, c in enumerate(g["columns"])}
    gem = [(x[ix["lat"]], x[ix["lon"]]) for x in g["rows"]]
except Exception as e:
    print("no gem_lng.json:", e)
plat = []   # offshore platforms already on the "All platforms (open data)" layer — an OSM platform tagged industrial=oil is not a plant
try:
    plat = [(x[0], x[1]) for x in json.loads((ROOT / "data/platforms_open.json").read_text())["platforms"]]
except Exception as e:
    print("no platforms_open.json:", e)
kept = []
for r in rows:
    if r[8] == 2 and any(abs(r[0] - la) < 0.01 and km(r[0], r[1], la, lo) < 0.8 for la, lo in plat):
        continue
    if any(abs(r[0] - la) < 0.03 and km(r[0], r[1], la, lo) < 2 for la, lo in cur):
        continue
    if r[8] == 2 and any(abs(r[0] - la) < 0.05 and km(r[0], r[1], la, lo) < 4 for la, lo in gem):
        continue
    if any(abs(r[0] - k[0]) < 0.03 and km(r[0], r[1], k[0], k[1]) < (2 if r[8] == 2 else 0.3) and (r[8] == 2 or k[2] == r[2]) for k in kept):
        continue
    kept.append(r)
from collections import Counter
print("rows:", len(kept), "by source", dict(Counter(r[8] for r in kept)), "by country", dict(Counter(r[6] or r[7] for r in kept).most_common(25)))
print("Alaska:", [r[2] for r in kept if r[7] in ("AK", "Alaska") or r[7].startswith("Alaska")][:60])
if len(kept) < 0.5 * len(prev.get("rows", [])):
    sys.exit(f"only {len(kept)} rows vs {len(prev['rows'])} before — not overwriting")
OUT.write_text(json.dumps({"updated": time.strftime("%Y-%m-%d"), "sources": SOURCES,
                           "columns": ["lat", "lon", "name", "operator", "status", "capacity", "country", "state", "source", "ref", "kind"],
                           "rows": kept}, separators=(",", ":"), ensure_ascii=False))
print("wrote", OUT, f"{OUT.stat().st_size / 1e3:,.0f} kB")
