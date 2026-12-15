"""Build the open-data oil & gas well layers: data/wells/<key>.json + data/wells/index.json

One file per register so the map only downloads the countries in view. Each source is
optional — a failing source is skipped and the rest still build.

  nz   New Zealand  — NZ Petroleum & Minerals petroleum wells (NIWA-hosted ArcGIS service), Crown copyright
  no   Norway       — Norwegian Offshore Directorate (Sodir) wellbores, NLOD
  usgom USA (Gulf)  — BOEM OCS oil & gas wells, public domain
  au   Australia    — Geoscience Australia boreholes (all Commonwealth offshore wells + selected onshore), CC BY 4.0
  auvic Australia (Victoria) — Geological Survey of Victoria petroleum wells, CC BY 3.0 AU
  aunsw Australia (NSW)      — Geological Survey of NSW petroleum drillholes, CC BY 3.0 AU
  nl   Netherlands  — NLOG (TNO) wells, public

Row format: [lat, lon, name, status, content, operator, year]
  content is normalised to oil | gas | oil/gas | dry | other | "" for colouring.
"""
import csv, io, json, math, pathlib, re, time, zipfile
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data/wells"; OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}
index = json.loads((OUT / "index.json").read_text()) if (OUT / "index.json").exists() else {"sets": {}}


def get(url, **kw):
    r = requests.get(url, headers=UA, timeout=600, **kw)
    r.raise_for_status()
    return r


def pick(p, *keys):
    low = {str(k).lower(): v for k, v in p.items()}
    for k in keys:
        v = low.get(k.lower())
        if v not in (None, "", "None", "null"):
            return str(v).strip()
    return ""


def content(*texts):
    t = " ".join(texts).lower()
    oil, gas = bool(re.search(r"\boil|petroleum|crude", t)), bool(re.search(r"\bgas|condensate|cbm|csg|coal seam", t))
    if re.search(r"\bdry\b|no shows|abandoned dry|p&a dry", t) and not (oil or gas):
        return "dry"
    if oil and gas:
        return "oil/gas"
    if oil:
        return "oil"
    if gas:
        return "gas"
    if re.search(r"water|inject|observ|storage|geotherm|strat|core|mineral|disposal", t):
        return "other"
    return ""


def year(s):
    m = re.search(r"(19|20)\d\d", s or "")
    return m.group(0) if m else ""


def save(key, meta, rows):
    rows = [r for r in rows if isinstance(r[0], float) and isinstance(r[1], float) and abs(r[0]) <= 90 and abs(r[1]) <= 180 and (r[0] or r[1])]
    if not rows:
        print(key, "— no rows, keeping previous file if any")
        return
    lats, lons = [r[0] for r in rows], [r[1] for r in rows]
    (OUT / f"{key}.json").write_text(json.dumps({"rows": rows}, separators=(",", ":"), ensure_ascii=False))
    index["sets"][key] = {**meta, "count": len(rows), "bbox": [min(lats), min(lons), max(lats), max(lons)], "updated": time.strftime("%Y-%m-%d")}
    print(key, len(rows), "wells")


def arcgis_query(url, where="1=1", page=2000):
    """Page through an ArcGIS MapServer/FeatureServer layer as GeoJSON in WGS84."""
    off = 0
    while True:
        r = get(url + "/query", params={"where": where, "outFields": "*", "f": "geojson", "outSR": 4326,
                                        "resultOffset": off, "resultRecordCount": page, "returnGeometry": "true"})
        fs = r.json().get("features", [])
        if not fs:
            break
        yield from fs
        off += len(fs)
        if len(fs) < page and not r.json().get("exceededTransferLimit"):
            break


def wfs_geojson(base, typename, extra=None, count=5000):
    """Page through a WFS 2.0 layer as GeoJSON (EPSG:4326, lat/lon order handled by caller)."""
    start = 0
    while True:
        params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": typename, "outputFormat": "application/json",
                  "srsName": "EPSG:4326", "count": count, "startIndex": start, **(extra or {})}
        fs = get(base, params=params).json().get("features", [])
        if not fs:
            break
        yield from fs
        start += len(fs)
        if len(fs) < count:
            break


def pt(f, latlon_order=False):
    g = f.get("geometry") or {}
    c = g.get("coordinates")
    if not c:
        return None
    while isinstance(c[0], list):
        c = c[0]
    x, y = float(c[0]), float(c[1])
    if latlon_order or abs(x) <= 90 < abs(y):
        x, y = y, x
    return round(y, 5), round(x, 5)


def run(key, fn):
    try:
        fn()
    except Exception as e:
        print(key, "failed:", e)


# ---------- New Zealand ----------
def nz():
    rows, first = [], True
    for f in arcgis_query("https://gis.niwa.co.nz/server/rest/services/Petroleum_Wells/MapServer/18"):
        p = f.get("properties") or {}
        if first:
            print("nz fields:", list(p)); first = False
        c = pt(f)
        if not c:
            continue
        rows.append([c[0], c[1], pick(p, "FullName", "WELL_NAME", "Name"), pick(p, "Status", "WELL_STATUS", "WellStatus", "Result"),
                     content(pick(p, "Status", "WELL_STATUS", "Result", "Outcome", "Classification", "Type", "Purpose")),
                     pick(p, "Operator", "OPERATOR", "Company"), year(pick(p, "SpudDate", "Spud_Date", "Spudded", "CompletionDate", "Year"))])
    save("nz", {"name": "New Zealand — petroleum wells", "country": "New Zealand", "license": "Crown copyright: New Zealand Petroleum and Minerals",
                "url": "https://www.nzpam.govt.nz/maps-geoscience/petroleum-webmaps"}, rows)


# ---------- Norway ----------
def no():
    import shapefile
    z = zipfile.ZipFile(io.BytesIO(get("https://factpages.sodir.no/downloads/shape/wlbPoint.zip").content))
    base = [n for n in z.namelist() if n.lower().endswith(".shp")][0][:-4]
    sf = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")))
    print("no fields:", [f[0] for f in sf.fields[1:]])
    rows = []
    for sr in sf.iterShapeRecords():
        if sr.shape.shapeType == 0 or not sr.shape.points:
            continue
        x, y = sr.shape.points[0]
        p = sr.record.as_dict()
        rows.append([round(float(y), 5), round(float(x), 5), pick(p, "wbName", "wlbName", "well_name"),
                     " · ".join(v for v in (pick(p, "purpose", "wlbPurpose"), pick(p, "status", "wlbStatus"), pick(p, "field")) if v).lower(),
                     content(pick(p, "content", "wlbContent")), pick(p, "drilOperat", "wlbDrillOper"),
                     pick(p, "entryYear") or year(pick(p, "EntryDate", "cmplDate"))])
    save("no", {"name": "Norway — wellbores (Sodir)", "country": "Norway", "license": "NLOD", "url": "https://factpages.sodir.no/en/wellbore"}, rows)


# ---------- USA, Gulf (BOEM) ----------
def usgom():
    t = get("https://boem-metaport-boem.hub.arcgis.com/api/download/v1/items/2d83fbec6ac74a579dd5f2f3ca115fa0/csv?layers=0").text
    rd = csv.DictReader(io.StringIO(t))
    print("usgom fields:", rd.fieldnames)
    rows = []
    for p in rd:
        try:
            lat = float(pick(p, "SURF_LAT", "Surface_Latitude", "LATITUDE", "Y", "y"))
            lon = float(pick(p, "SURF_LON", "Surface_Longitude", "LONGITUDE", "X", "x"))
        except ValueError:
            continue
        st = pick(p, "STATUS_DES", "STATUS", "BOREHOLE_STAT_CD")
        rows.append([round(lat, 5), round(lon, 5), " ".join(v for v in (pick(p, "WELL_NAME", "Well_Name"), pick(p, "API_WELL_NUM", "API", "API_NUMBER")) if v),
                     st, content(pick(p, "TYPE_CODE", "WELL_TYPE", "TYPE", "Well_Type"), st), pick(p, "COMPANY_NAME", "OPERATOR", "BUS_ASC_NAME"),
                     year(pick(p, "SPUD_DATE", "Spud_Date", "SPUD_DT"))])
    save("usgom", {"name": "USA (Gulf) — offshore wells (BOEM)", "country": "United States", "license": "Public domain",
                   "url": "https://boem-metaport-boem.hub.arcgis.com/datasets/BOEM::outer-continental-shelf-oil-and-natural-gas-wells-gulf-of-mexico-region-nad-27"}, rows)


# ---------- Australia (Geoscience Australia) ----------
def au():
    base = "https://services.ga.gov.au/gis/boreholes/ows"
    caps = get(base, params={"service": "WFS", "request": "GetCapabilities", "version": "2.0.0"}).text
    names = re.findall(r"<(?:wfs:)?Name>([^<]+)</(?:wfs:)?Name>", caps)
    print("au layers:", names[:20])
    layer = "bh:Boreholes" if "bh:Boreholes" in names else next((n for n in names if n.lower().endswith(":boreholes")), None)
    rows, first = [], True
    for f in wfs_geojson(base, layer):
        p = f.get("properties") or {}
        if first:
            print("au fields:", list(p)[:40]); first = False
        purpose = pick(p, "purpose", "boreholePurpose", "borehole_purpose", "BOREHOLE_PURPOSE", "BOREHOLE_TYPE", "type", "BOREHOLE_CLASS")
        if not re.match(r"\s*(petroleum|csg|coal seam|oil|gas)", purpose or "", re.I):
            continue   # keep petroleum wells, drop water bores / mineral holes
        try:
            c = (round(float(pick(p, "COLLAR_LAT_GDA94", "LATITUDE")), 5), round(float(pick(p, "COLLAR_LONG_GDA94", "LONGITUDE")), 5))
        except ValueError:
            c = pt(f, latlon_order=True)
        if not c:
            continue
        rows.append([c[0], c[1], pick(p, "BOREHOLE_NAME", "name", "boreholeName", "WELL_NAME"), " · ".join(v for v in (purpose, pick(p, "BOREHOLE_STATUS", "status")) if v).lower(),
                     ("gas" if re.match(r"\s*csg", purpose, re.I) else content(pick(p, "BOREHOLE_STATUS", "result", "status"))), pick(p, "OPERATOR", "operator", "BOREHOLE_OPERATOR", "driller"),
                     year(pick(p, "DRILLING_START_DATE", "SPUD_DATE", "drillStartDate", "start_date", "COMPLETION_DATE"))])
    save("au", {"name": "Australia — boreholes (Geoscience Australia)", "country": "Australia", "license": "CC BY 4.0 — Geoscience Australia",
                "url": "https://data.gov.au/data/dataset/663a8538-b8ac-42b3-87b1-2a6146e17bce"}, rows)


def au_state(key, base, typename_re, meta):
    caps = get(base, params={"service": "WFS", "request": "GetCapabilities", "version": "2.0.0"}).text
    names = re.findall(r"<(?:wfs:)?Name>([^<]+)</(?:wfs:)?Name>", caps)
    layer = next((n for n in names if re.search(typename_re, n, re.I)), None)
    print(key, "layers:", [n for n in names if re.search(r"well|drill|bore", n, re.I)][:30], "->", layer)
    if not layer:
        return
    rows, first = [], True
    for f in wfs_geojson(base, layer):
        p = f.get("properties") or {}
        if first:
            print(key, "fields:", list(p)[:40]); first = False
        c = pt(f)
        if not c:
            continue
        st = pick(p, "current_status", "STATUS", "WELL_STATUS", "status", "RESULT", "symbol_desc")
        rows.append([c[0], c[1], pick(p, "well_name", "WELL_NAME", "NAME", "name", "HOLE_NAME", "BOREHOLE_NAME"), " · ".join(v for v in (pick(p, "current_class"), st) if v).lower(),
                     content(st, pick(p, "symbol_desc", "current_class", "PURPOSE", "TYPE", "WELL_TYPE", "CLASS")), pick(p, "operator", "OPERATOR", "COMPANY"),
                     year(pick(p, "spud_date", "SPUD_DATE", "COMPLETION_DATE", "DATE_DRILLED", "START_DATE", "YEAR"))])
    save(key, meta, rows)


# ---------- Netherlands (NLOG) ----------
def nl():
    base = "https://www.nlog.nl/arcgis/services/NLOG_WFS/gdw_ng_wfs_wll_utm/MapServer/WFSServer"
    caps = get(base, params={"service": "WFS", "request": "GetCapabilities"}).text
    names = re.findall(r"<(?:wfs:)?Name>([^<]+)</(?:wfs:)?Name>", caps)
    print("nl layers:", names)
    from pyproj import Transformer
    tf = Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True)
    rows, first = [], True
    for name in names[:1]:
        r = get(base, params={"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": name, "outputFormat": "GEOJSON"})
        try:
            fs = r.json().get("features", [])
        except Exception:
            print("nl: not geojson, first bytes:", r.text[:200]); fs = []
        for f in fs:
            p = f.get("properties") or {}
            if first:
                print("nl fields:", list(p)[:40]); first = False
            c = (f.get("geometry") or {}).get("coordinates")
            if not c:
                continue
            x, y = c[:2] if not isinstance(c[0], list) else c[0][:2]
            if abs(x) > 180:
                x, y = tf.transform(x, y)
            st = pick(p, "STATUS", "BOREHOLE_STATUS", "WELL_STATUS")
            rows.append([round(y, 5), round(x, 5), pick(p, "BOREHOLE_NAME", "NAME", "WELL_NAME", "BOREHOLE_CODE"), st.lower(),
                         content(pick(p, "RESULT", "BOREHOLE_RESULT", "PURPOSE", "BOREHOLE_PURPOSE"), st), pick(p, "OPERATOR", "OWNER", "COMPANY"),
                         year(pick(p, "START_DATE", "SPUD_DATE", "DATE_START", "END_DATE"))])
    save("nl", {"name": "Netherlands — wells (NLOG / TNO)", "country": "Netherlands", "license": "Public (NLOG)", "url": "https://www.nlog.nl/en/boreholes"}, rows)


run("nz", nz)
run("no", no)
run("usgom", usgom)
run("au", au)
run("auvic", lambda: au_state("auvic", "https://opendata.maps.vic.gov.au/geoserver/wfs", r"pet_?wells",
     {"name": "Australia (Victoria) — petroleum wells", "country": "Australia", "license": "CC BY 3.0 AU — Geological Survey of Victoria",
      "url": "https://www.data.gov.au/data/dataset/petroleum-wells-from-geological-survey-of-victorias-dbmap-database"}))
run("aunsw", lambda: au_state("aunsw", "https://gs.geoscience.nsw.gov.au/geoserver/ows", r"drill.*petrol|petrol.*(drill|well)|petroleum_?drillhole",
     {"name": "Australia (NSW) — petroleum drillholes", "country": "Australia", "license": "CC BY 3.0 AU — Geological Survey of NSW",
      "url": "https://data.gov.au/data/en/dataset/nsw-nsw-drillholes-petroleum"}))
run("nl", nl)

index["updated"] = time.strftime("%Y-%m-%d")
(OUT / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False))
print("sets:", {k: v["count"] for k, v in index["sets"].items()})
