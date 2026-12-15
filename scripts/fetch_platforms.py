"""Build the worldwide open-data platform layer: data/platforms_open.json

Sources (each optional — a failing source is skipped, the rest still load):
  1. Norway — Norwegian Offshore Directorate (Sodir) surface facilities,
     NLOD licence. https://factpages.sodir.no/downloads/shape/fclPoint.zip
  2. USA — BOEM/BSEE offshore platform structures (US Gulf + Pacific federal
     waters), public domain. https://www.data.boem.gov/Mapping/Files/platform.zip
     Removed structures are kept as decommissioned (with their removal date).
  3. World — OpenStreetMap man_made=offshore_platform via the Overpass API,
     © OpenStreetMap contributors, ODbL.
  4. Europe — EMODnet Human Activities "platforms" layer (OSPAR inventory and
     national registers: UK, NL, DK, IE, DE, ES, IT, HR, RO, ...), CC BY 4.0.
Official registers win: OSM / EMODnet points within 400 m of an earlier official point are dropped.

Row format: [lat, lon, name, operator, status, source_index, ref, cls]
  ref = official page URL, or "n123"/"w123" OSM element id.
  cls = "o" operating / planned, "d" decommissioning / out of use, "x" decommissioned / removed.
"""
import io, json, math, os, pathlib, re, sys, time, zipfile
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}
SOURCES = [
    {"name": "Norwegian Offshore Directorate (Sodir) — surface facilities", "license": "NLOD", "url": "https://factpages.sodir.no/en/facility"},
    {"name": "BOEM / BSEE — US offshore platform structures", "license": "Public domain", "url": "https://www.data.boem.gov/Main/Platform.aspx"},
    {"name": "OpenStreetMap — offshore platforms", "license": "ODbL — © OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright"},
    {"name": "EMODnet Human Activities — offshore installations (incl. OSPAR inventory)", "license": "CC BY 4.0", "url": "https://emodnet.ec.europa.eu/en/human-activities"},
]


def classify(status):
    """Map any register's status text to o (operating), d (decommissioning / out of use) or x (decommissioned / removed)."""
    t = (status or "").lower()
    if re.search(r"remov|disposal complet|dismantl|decommissioned|abandoned|lying on seabed|toppled|reef|derogat|left in place|scrapp|sunk", t):
        return "x"
    if re.search(r"decommission|disused|shut.?in|shut.?down|cessation|out of (use|service)|not in use|non.?operational|idle|suspend|mothball|disposal|close", t):
        return "d"
    return "o"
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
                     f"https://factpages.sodir.no/en/facility/PageView/Fixed/All/{fid}" if fid else "https://factpages.sodir.no/en/facility", classify(status)])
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
        inst = pick(rec, "INSTALL_DA")[:10]
        status = f"removed {removed[:10]}" + (f" (installed {inst})" if inst else "") if removed else f"installed {inst}".strip()
        name = pick(rec, "STRUCTURE_", "STR_NAME", "STRUC_NAME", "Name", "STRUCTURE_NAME")
        cid = pick(rec, "COMPLEX_ID", "COMPLEX_ID_NUM")
        name = f"{name} (complex {cid})" if name and cid else name or f"Complex {cid}"
        rows.append([round(lat, 5), round(lon, 5), name, pick(rec, "BUS_ASC_NA", "OPERATOR", "COMPANY_NA"), status, 1,
                     "https://www.data.boem.gov/Platform/PlatformStructures/Default.aspx", "x" if removed else "o"])
        n += 1
    print("boem (installed + removed):", n)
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
                        el["type"][0] + str(el["id"]), "d" if status == "disused" else classify(status)])
        print("osm:", len(osm)); break
    except Exception as e:
        print("overpass attempt failed:", e); time.sleep(30)

# 4. Europe (EMODnet Human Activities — OSPAR inventory + national registers)
emod = []
try:
    url = ("https://ows.emodnet-humanactivities.eu/wfs?service=WFS&version=2.0.0&request=GetFeature"
           "&typeNames=emodnet:platforms&outputFormat=application/json&srsName=EPSG:4326")
    gj = get(url).json()
    for i, f in enumerate(gj.get("features", [])):
        g, p = f.get("geometry") or {}, f.get("properties") or {}
        if i == 0:
            print("emodnet fields:", list(p))
        if not g or g.get("type") not in ("Point", "MultiPoint"):
            continue
        x, y = g["coordinates"] if g["type"] == "Point" else g["coordinates"][0]
        if abs(y) > 90 or abs(x) > 180:
            x, y = y, x
        status = pick(p, "current_status", "status", "current_st", "remarks_status", "phase")
        kind = pick(p, "category", "type", "platform_type", "function")
        removal = pick(p, "removal", "removal_date", "decom_date", "year_removal")
        txt = " · ".join(v for v in (status, kind, f"removed {removal}" if removal else "") if v)
        country = pick(p, "country", "country_name")
        emod.append([round(y, 5), round(x, 5), pick(p, "name", "platform_name", "installation", "installation_name"),
                     pick(p, "operator", "current_operator", "company"), (txt + (f" · {country}" if country else "")).lower(), 3,
                     "https://emodnet.ec.europa.eu/geoviewer/", classify(txt + " " + removal)])
    print("emodnet:", len(emod))
except Exception as e:
    print("emodnet failed:", e)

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
emod_kept = [o for o in emod if not near_official(o[0], o[1])]   # Norway is already in from Sodir
print("emodnet after de-dup:", len(emod_kept))
rows += emod_kept
for r in emod_kept:
    official.setdefault(cell(r[0], r[1]), []).append(r)
kept = [o for o in osm if not near_official(o[0], o[1])]
print("osm after de-dup:", len(kept))
rows += kept
from collections import Counter
print("by class:", Counter(r[7] for r in rows))

if not rows:
    sys.exit("no platforms loaded")
out = {"updated": time.strftime("%Y-%m-%d"), "sources": SOURCES, "columns": ["lat", "lon", "name", "operator", "status", "source", "ref", "cls"], "platforms": rows}
(ROOT / "data/platforms_open.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print(len(rows), "platforms written")
