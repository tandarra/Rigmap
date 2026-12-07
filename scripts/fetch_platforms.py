"""Build the worldwide open-data platform layer: data/platforms_open.json

Sources (each optional — a failing source is skipped, the rest still load):
  1. Norway — Norwegian Offshore Directorate (Sodir) surface facilities,
     NLOD licence. https://factpages.sodir.no/downloads/shape/fclPoint.zip
  2. USA — BOEM/BSEE offshore platform structures (US Gulf + Pacific federal
     waters), public domain. https://www.data.boem.gov/Mapping/Files/platform.zip
  3. World — OpenStreetMap man_made=offshore_platform via the Overpass API,
     © OpenStreetMap contributors, ODbL.
Official registers win: OSM points within 400 m of an official point are dropped.

Row format: [lat, lon, name, operator, status, source_index, ref]
  ref = official page URL, or "n123"/"w123" OSM element id.
"""
import io, json, math, os, pathlib, re, sys, time, zipfile
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}
SOURCES = [
    {"name": "Norwegian Offshore Directorate (Sodir) — surface facilities", "license": "NLOD", "url": "https://factpages.sodir.no/en/facility"},
    {"name": "BOEM / BSEE — US offshore platform structures", "license": "Public domain", "url": "https://www.data.boem.gov/Main/Platform.aspx"},
    {"name": "OpenStreetMap — offshore platforms", "license": "ODbL — © OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright"},
]
rows = []


def read_shp(zbytes):
    import shapefile
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    names = z.namelist()
    shp = [n for n in names if n.lower().endswith(".shp")][0][:-4]
    sf = shapefile.Reader(shp=io.BytesIO(z.read(shp + ".shp")), dbf=io.BytesIO(z.read(shp + ".dbf")))
    prj = z.read(shp + ".prj").decode(errors="ignore") if shp + ".prj" in names else ""
    tf = None
    if prj and not re.search(r"WGS[_ ]?(19)?84", prj) or (len(sf) and abs(sf.shape(0).points[0][0]) > 180):
        from pyproj import CRS, Transformer
        tf = Transformer.from_crs(CRS.from_wkt(prj), "EPSG:4326", always_xy=True)
    fields = [f[0] for f in sf.fields[1:]]
    for sr in sf.iterShapeRecords():
        if not sr.shape.points:
            continue
        x, y = sr.shape.points[0]
        if tf:
            x, y = tf.transform(x, y)
        if not (math.isfinite(x) and math.isfinite(y)) or abs(y) > 90 or abs(x) > 180:
            continue
        yield y, x, sr.record.as_dict(), fields


def get(url, **kw):
    r = requests.get(url, headers=UA, timeout=300, **kw)
    r.raise_for_status()
    return r


def pick(rec, *keys):
    for k in keys:
        for kk in rec:
            if kk.lower() == k.lower() and rec[kk] not in (None, ""):
                return str(rec[kk]).strip()
    return ""


# 1. Norway (Sodir)
try:
    n = 0
    for lat, lon, rec, fields in read_shp(get("https://factpages.sodir.no/downloads/shape/fclPoint.zip").content):
        if n == 0:
            print("sodir fields:", fields)
        if pick(rec, "FixMov").upper().startswith("MOV"):
            continue   # moveable units (drilling rigs etc.) are tracked on the drilling map
        status = pick(rec, "phaseName", "statusName", "fclPhase")
        kind = pick(rec, "facKind")
        fid = pick(rec, "idFacility")
        rows.append([round(lat, 5), round(lon, 5), pick(rec, "facName", "fclName", "name"), pick(rec, "curOperNam", "fclCurrentOperatorName"),
                     f"{status} · {kind}".strip(" ·").lower(), 0,
                     f"https://factpages.sodir.no/en/facility/PageView/Fixed/All/{fid}" if fid else "https://factpages.sodir.no/en/facility"])
        n += 1
    print("sodir:", n)
except Exception as e:
    print("sodir failed:", e)

# 2. USA (BOEM)
try:
    n = 0
    for lat, lon, rec, fields in read_shp(get("https://www.data.boem.gov/Mapping/Files/platform.zip").content):
        if n == 0:
            print("boem fields:", fields)
        removed = pick(rec, "REMOVAL_DA", "REMOVAL_DATE", "Removal_Da", "SITE_CLEAR")
        status = "removed" if removed else (f"installed {pick(rec, 'INSTALL_DA')[:10]}".strip())
        if status == "removed":
            continue
        name = pick(rec, "STRUCTURE_", "STR_NAME", "STRUC_NAME", "Name", "STRUCTURE_NAME")
        cid = pick(rec, "COMPLEX_ID", "COMPLEX_ID_NUM")
        name = f"{name} (complex {cid})" if name and cid else name or f"Complex {cid}"
        rows.append([round(lat, 5), round(lon, 5), name, pick(rec, "BUS_ASC_NA", "OPERATOR", "COMPANY_NA"), status, 1,
                     "https://www.data.boem.gov/Platform/PlatformStructures/Default.aspx"])
        n += 1
    print("boem (installed):", n)
except Exception as e:
    print("boem failed:", e)

# 3. World (OpenStreetMap)
OVERPASS = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")
q = '[out:json][timeout:900];nwr["man_made"="offshore_platform"];out center tags;'
osm = []
for attempt in range(3):
    try:
        data = requests.post(OVERPASS, data={"data": q}, headers=UA, timeout=1000).json()
        for el in data.get("elements", []):
            c = el if el["type"] == "node" else el.get("center")
            if not c:
                continue
            t = el.get("tags", {})
            status = "disused" if any(k.startswith(("disused", "abandoned")) for k in t) else t.get("operational_status", "")
            osm.append([round(c["lat"], 5), round(c["lon"], 5), t.get("name") or t.get("ref") or "", t.get("operator", ""), status, 2,
                        el["type"][0] + str(el["id"])])
        print("osm:", len(osm)); break
    except Exception as e:
        print("overpass attempt failed:", e); time.sleep(30)

# de-duplicate OSM against official registers (~400 m grid)
cell = lambda la, lo: (round(la / 0.004), round(lo / 0.004))
official = {}
for r in rows:
    official.setdefault(cell(r[0], r[1]), []).append(r)
def near_official(la, lo):
    cx, cy = cell(la, lo)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for r in official.get((cx + dx, cy + dy), []):
                if abs(r[0] - la) < 0.004 and abs(r[1] - lo) < 0.004 / max(math.cos(math.radians(la)), 0.2):
                    if not r[3] and osm_op.get((la, lo)):
                        r[3] = osm_op[(la, lo)]
                    return True
    return False
osm_op = {(o[0], o[1]): o[3] for o in osm}
kept = [o for o in osm if not near_official(o[0], o[1])]
print("osm after de-dup:", len(kept))
rows += kept

if not rows:
    sys.exit("no platforms loaded")
out = {"updated": time.strftime("%Y-%m-%d"), "sources": SOURCES, "columns": ["lat", "lon", "name", "operator", "status", "source", "ref"], "platforms": rows}
(ROOT / "data/platforms_open.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print(len(rows), "platforms written")
