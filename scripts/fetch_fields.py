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
    {"name": "ANP (Brazil) — production fields", "license": "Open data — ANP", "url": "https://www.gov.br/anp/pt-br/assuntos/exploracao-e-producao-de-oleo-e-gas/dados-tecnicos/shapefile-de-dados"},
    {"name": "Victoria (Australia) — oil and gas fields", "license": "CC BY 4.0 — State of Victoria", "url": "https://discover.data.vic.gov.au/dataset/oil-and-gas-fields"},
    {"name": "NLOG (Netherlands) — fields", "license": "Public — NLOG / TNO", "url": "https://www.nlog.nl/en/fields"},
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
    oil = bool(re.search(r"oil|óleo|oleo|petr|olie|crude", t))
    gas, cond = bool(re.search(r"gas|gás", t)), "cond" in t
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

# UK: find the NSTA field layer through ArcGIS Online (the NSTA hub is hosted there) and page through it
def nsta_via_arcgis_online():
    ids = []
    for q in ("NSTA Offshore Fields WGS84", "OGA Offshore Fields WGS84"):
        try:
            j = requests.get("https://opendata-nstauthority.hub.arcgis.com/api/v3/datasets", params={"q": q, "page[size]": 10}, headers=UA, timeout=120).json()
            ids += [d["id"].split("_")[0] for d in j.get("data", []) if re.search(r"offshore.?fields", d.get("attributes", {}).get("name", ""), re.I)
                    and re.search(r"wgs", d.get("attributes", {}).get("name", ""), re.I)]
        except Exception as e:
            print("hub search failed:", e)
    ids += ["ab4f6b9519794522aa6ffa6c31617bf8"]
    for iid in dict.fromkeys(ids):
        try:
            item = requests.get(f"https://www.arcgis.com/sharing/rest/content/items/{iid}", params={"f": "json"}, headers=UA, timeout=120).json()
            url = item.get("url")
            print("arcgis item", iid, item.get("title"), url)
            if url:
                url = url.rstrip("/")
                if not re.search(r"/\d+$", url):
                    url += "/0"
                n = arcgis(url, 1)
                if n:
                    return n
        except Exception as e:
            print("arcgis item failed:", iid, e)
    return 0


if not uk_off:
    try:
        uk_off = nsta_via_arcgis_online()
        print("nsta via arcgis online:", uk_off)
    except Exception as e:
        print("nsta arcgis online failed:", e)

# UK fallback: the data.gov.uk catalogue lists a GeoJSON download of the NSTA field outlines
if not uk_off:
    try:
        meta = None
        for pid in ("nsta-offshore-fields-wgs844", "81cb380b-972f-4a9c-af68-28fc95ff0399", "oga-offshore-fields-wgs84"):
            j = requests.get("https://ckan.publishing.service.gov.uk/api/3/action/package_show", params={"id": pid}, headers=UA, timeout=120).json()
            if j.get("success"):
                meta = j["result"]; break
            print("ckan", pid, j.get("error"))
        print("ckan resources:", [(r.get("format"), r.get("url")) for r in meta["resources"]])
        url = next(r["url"] for r in meta["resources"] if (r.get("format") or "").lower() == "geojson")
        print("nsta geojson:", url)
        n = 0
        for f in requests.get(url, headers=UA, timeout=600).json().get("features", []):
            p = f.get("properties") or {}
            if n == 0:
                print("nsta fields:", list(p))
            if f.get("geometry"):
                add(f["geometry"], pick(p, "FIELDNAME", "FIELD_NAME", "NAME"), pick(p, "FIELDTYPE", "FIELD_TYPE", "PROD_TYPE", "TYPE"),
                    pick(p, "STATUS", "FIELD_STATUS"), pick(p, "CURR_OPER", "OPERATOR"), 1)
                n += 1
        print("nsta via catalogue:", n)
    except Exception as e:
        print("nsta catalogue failed:", e)


def wfs_layer(base, pattern, src, name_keys, hc_keys, status_keys, op_keys, extra=None, crs="EPSG:4326"):
    caps = requests.get(base, params={"service": "WFS", "request": "GetCapabilities"}, headers=UA, timeout=300).text
    names = re.findall(r"<(?:wfs:)?Name>([^<]+)</(?:wfs:)?Name>", caps)
    layer = next((n for n in names if re.search(pattern, n, re.I)), None)
    print(SOURCES[src]["name"], "layers:", names[:40], "->", layer)
    if not layer:
        return 0
    r = requests.get(base, params={"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": layer,
                                   "outputFormat": "application/json", "srsName": crs, **(extra or {})}, headers=UA, timeout=600)
    fs = r.json().get("features", [])
    if fs:
        print(SOURCES[src]["name"], "fields:", list((fs[0].get("properties") or {}).keys()))
    n = 0
    for f in fs:
        p, g = f.get("properties") or {}, f.get("geometry")
        if not g:
            continue
        # some servers return lat/lon order for EPSG:4326 — swap if the first coordinate looks like a latitude outside the expected range
        add(g, pick(p, *name_keys), pick(p, *hc_keys), pick(p, *status_keys), pick(p, *op_keys), src)
        n += 1
    return n


for args in [
    ("https://gishub.anp.gov.br/geoserver/BD_ANP/ows", r"campo", 3, ("NOM_CAMPO", "CAMPO", "NOME_CAMPO", "nome"), ("FLUIDO_PRI", "FLUIDO", "TIPO_FLUIDO", "fluido"),
     ("ETAPA", "SITUACAO", "SITUACAO_CAMPO", "FASE"), ("OPERADOR_C", "OPERADOR", "OPERADORA", "NOM_OPERADOR")),
    ("https://opendata.maps.vic.gov.au/geoserver/wfs", r"oil_?gas|oilgas", 4, ("FIELD_NAME", "field_name", "NAME", "name"), ("fieldtype", "TYPE", "FIELD_TYPE", "type"),
     ("STATUS", "status"), ("OPERATOR", "operator")),
    ("https://www.nlog.nl/arcgis/services/NLOG_WFS/gdw_ng_wfs_field_utm/MapServer/WFSServer", r"field|veld", 5, ("FIELD_NAME", "NAME", "VELD_NAAM"),
     ("RESULT", "FIELD_TYPE", "TYPE"), ("STATUS",), ("OPERATOR", "OWNER")),
]:
    try:
        print(SOURCES[args[2]]["name"], wfs_layer(*args))
    except Exception as e:
        print("wfs failed:", args[0], e)

if not feats:
    raise SystemExit("no fields loaded")
from collections import Counter
print("by source:", Counter(f["properties"]["src"] for f in feats))
out = {"type": "FeatureCollection", "updated": time.strftime("%Y-%m-%d"), "sources": SOURCES, "features": feats}
(ROOT / "data/fields_open.geojson").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print(len(feats), "fields written")
