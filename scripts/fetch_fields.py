"""Build the open-data oil & gas field outline layer: data/fields_open.geojson

Sources (each optional — a failing source is skipped):
  1. Norway — Norwegian Offshore Directorate (Sodir) field areas, NLOD.
     https://factpages.sodir.no/downloads/shape/fldArea.zip
  2. UK — North Sea Transition Authority (NSTA) offshore field outlines (WGS84),
     Open Government Licence. ArcGIS REST service, paged.
  3. UK — NSTA onshore field outlines (WGS84), same licence.

Each feature: properties {name, hc ("oil"|"gas"|"condensate"|"oil/gas"|""), status, operator, src}.
Geometry is simplified (~100 m) to keep the file small for the web map.
"""
import io, json, pathlib, re, time, zipfile
import requests
from shapely.geometry import shape, mapping

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}
SOURCES = [
    {"name": "Norwegian Offshore Directorate (Sodir) — field areas", "license": "NLOD", "url": "https://factpages.sodir.no/en/field"},
    {"name": "North Sea Transition Authority — offshore fields", "license": "Open Government Licence", "url": "https://opendata-nstauthority.hub.arcgis.com/datasets/NSTAUTHORITY::nsta-offshore-fields-wgs84"},
    {"name": "North Sea Transition Authority — onshore fields", "license": "Open Government Licence", "url": "https://www.data.gov.uk/dataset/oga-onshore-fields-wgs84"},
]
feats = []


def pick(p, *keys):
    low = {k.lower(): v for k, v in p.items()}
    for k in keys:
        v = low.get(k.lower())
        if v not in (None, ""):
            return str(v).strip()
    return ""


def hc(text):
    t = (text or "").lower()
    oil, gas, cond = "oil" in t, "gas" in t, "cond" in t
    if oil and (gas or cond):
        return "oil/gas"
    if oil:
        return "oil"
    if cond:
        return "condensate"
    if gas:
        return "gas"
    return ""


def add(geom, name, hctext, status, operator, src):
    try:
        g = shape(geom)
        if g.is_empty:
            return
        g = g.simplify(0.001, preserve_topology=True)
        gj = json.loads(json.dumps(mapping(g)), parse_float=lambda x: round(float(x), 4))
        feats.append({"type": "Feature", "geometry": gj,
                      "properties": {"name": name.title() if name.isupper() else name, "hc": hc(hctext), "status": status.lower(), "operator": operator, "src": src}})
    except Exception as e:
        print("skip geometry:", name, e)


# 1. Norway
try:
    import shapefile
    z = zipfile.ZipFile(io.BytesIO(requests.get("https://factpages.sodir.no/downloads/shape/fldArea.zip", headers=UA, timeout=300).content))
    base = [n for n in z.namelist() if n.lower().endswith(".shp")][0][:-4]
    sf = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")))
    print("sodir fields:", [f[0] for f in sf.fields[1:]])
    n = 0
    for sr in sf.iterShapeRecords():
        if sr.shape.shapeType == 0 or not sr.shape.points:
            continue   # NULL shape
        p = sr.record.as_dict()
        add(sr.shape.__geo_interface__, pick(p, "fieldName", "fldName", "FIELDNAME", "name"), pick(p, "Dctype", "fldHcType", "hcType"),
            pick(p, "curActStat", "fldCurrentActivitySatus", "status"), pick(p, "OpLongName", "cmpLongName", "fldOperator"), 0)
        n += 1
    print("sodir fields:", n)
except Exception as e:
    print("sodir failed:", e)


# 2/3. UK (NSTA ArcGIS REST, geojson, paged)
def arcgis(url, src):
    off, n = 0, 0
    while True:
        r = requests.get(url + "/query", params={"where": "1=1", "outFields": "*", "f": "geojson", "outSR": 4326,
                                                 "resultOffset": off, "resultRecordCount": 1000}, headers=UA, timeout=300)
        r.raise_for_status()
        fs = r.json().get("features", [])
        if not fs:
            break
        if off == 0:
            print(src, "fields:", list((fs[0].get("properties") or {}).keys()))
        for f in fs:
            p = f.get("properties") or {}
            if f.get("geometry"):
                add(f["geometry"], pick(p, "FIELDNAME", "FIELD_NAME", "NAME"), pick(p, "FIELDTYPE", "FIELD_TYPE", "PROD_TYPE", "HYDROCARBON", "TYPE"),
                    pick(p, "STATUS", "FIELD_STATUS", "CURR_STATUS"), pick(p, "CURR_OPER", "OPERATOR", "OPERATOR_NAME"), src)
                n += 1
        off += len(fs)
        if len(fs) < 1000:
            break
    return n


def nsta_zip():
    """Fallback: NSTA's zipped offshore shapefiles (blob storage) — take the field outlines layer."""
    import shapefile
    z = zipfile.ZipFile(io.BytesIO(requests.get("https://datanstauthority.blob.core.windows.net/external/OpenDataZips/UKCS_OFF_WGS84.zip",
                                                 headers=UA, timeout=600).content))
    shps = [n[:-4] for n in z.namelist() if n.lower().endswith(".shp") and re.search(r"field", n, re.I) and not re.search(r"det", n, re.I)]
    print("nsta zip field layers:", shps)
    n = 0
    for base in shps[:1]:
        sf = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")))
        print("nsta zip fields:", [f[0] for f in sf.fields[1:]])
        for sr in sf.iterShapeRecords():
            if sr.shape.shapeType == 0 or not sr.shape.points:
                continue
            p = sr.record.as_dict()
            add(sr.shape.__geo_interface__, pick(p, "FIELDNAME", "FIELD_NAME", "NAME"), pick(p, "FIELDTYPE", "FIELD_TYPE", "PROD_TYPE", "TYPE"),
                pick(p, "STATUS", "FIELD_STATUS"), pick(p, "CURR_OPER", "OPERATOR"), 1)
            n += 1
    return n


uk_off = 0
for src, url in [(1, "https://data.nstauthority.co.uk/arcgis/rest/services/Public_WGS84/UKCS_Offshore_Fields_WGS84/FeatureServer/0"),
                 (2, "https://data.nstauthority.co.uk/arcgis/rest/services/Public_WGS84/UKCS_Onshore_Fields_WGS84/FeatureServer/0")]:
    try:
        k = arcgis(url, src)
        print(SOURCES[src]["name"], k)
        if src == 1:
            uk_off = k
    except Exception as e:
        print("nsta failed:", url, e)
if not uk_off:
    try:
        print("nsta zip:", nsta_zip())
    except Exception as e:
        print("nsta zip failed:", e)

if not feats:
    raise SystemExit("no fields loaded")
out = {"type": "FeatureCollection", "updated": time.strftime("%Y-%m-%d"), "sources": SOURCES, "features": feats}
(ROOT / "data/fields_open.geojson").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print(len(feats), "fields written")
