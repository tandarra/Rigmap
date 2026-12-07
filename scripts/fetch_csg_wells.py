"""Download Queensland coal seam gas (CSG) well locations and write a compact
data/wells_qld.json for the production map's "CSG wells" layer.

Source: Queensland Government (Geological Survey of Queensland) CSG well
locations, published via data.gov.au (Bioregional Assessment copy, 2018).
Override with env CSG_WELLS_URL to point at a newer zip (shapefile or CSV).
Runs in GitHub Actions (needs open internet).
"""
import csv, io, json, os, pathlib, re, sys, zipfile, time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = os.environ.get("CSG_WELLS_URL") or "https://data.gov.au/data/dataset/4f313e41-ae53-4006-b500-4bb8bbbced26/resource/a469c84d-3e99-4f12-a6c4-80c5b320d933/download/1d384da2-cf6a-46e9-b521-3c19d8072b63.zip"
LANDING = "https://data.gov.au/data/dataset/1d384da2-cf6a-46e9-b521-3c19d8072b63"

r = requests.get(URL, timeout=300, headers={"User-Agent": "tandarra-rigmap/1.0"})
r.raise_for_status()
z = zipfile.ZipFile(io.BytesIO(r.content))
names = z.namelist()
print("zip contents:", names[:30])

def pick(fields, *pats):
    for p in pats:
        for f in fields:
            if re.search(p, f, re.I):
                return f
    return None

rows = []
shp = [n for n in names if n.lower().endswith(".shp")]
if shp:
    import shapefile  # pyshp
    base = shp[0][:-4]
    sf = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")),
                          shx=io.BytesIO(z.read(base + ".shx")) if base + ".shx" in names else None)
    fields = [f[0] for f in sf.fields[1:]]
    print("fields:", fields)
    prj = z.read(base + ".prj").decode(errors="ignore") if base + ".prj" in names else ""
    tf = None
    first = sf.shape(0).points[0] if len(sf) else (0, 0)
    if abs(first[0]) > 180 and prj:
        from pyproj import CRS, Transformer
        tf = Transformer.from_crs(CRS.from_wkt(prj), "EPSG:4326", always_xy=True)
    fn, fs, fc = pick(fields, r"^BORE_NAME$", r"^WELL_?NAME$", r"NAME$"), pick(fields, r"^STATUS$", r"STATUS"), pick(fields, r"^OPERATOR_N", r"COMPANY|OPERATOR|HOLDER|OWNER")
    fd = pick(fields, r"^SPUD", r"DATE")
    for sr in sf.iterShapeRecords():
        if not sr.shape.points:
            continue
        x, y = sr.shape.points[0]
        if tf:
            x, y = tf.transform(x, y)
        rec = sr.record.as_dict()
        rows.append([round(y, 5), round(x, 5), str(rec.get(fn, "") or "")[:40], str(rec.get(fs, "") or "")[:24],
                     str(rec.get(fc, "") or "")[:40], str(rec.get(fd, "") or "")[:10]])
else:
    cs = [n for n in names if n.lower().endswith(".csv")]
    rd = csv.DictReader(io.TextIOWrapper(z.open(cs[0]), encoding="utf-8", errors="ignore"))
    fields = rd.fieldnames
    print("fields:", fields)
    flat, flon = pick(fields, r"LAT"), pick(fields, r"LON")
    fn, fs, fc, fd = pick(fields, r"NAME"), pick(fields, r"STATUS"), pick(fields, r"COMPANY|OPERATOR|HOLDER"), pick(fields, r"SPUD|DATE")
    for rec in rd:
        try:
            rows.append([round(float(rec[flat]), 5), round(float(rec[flon]), 5), rec.get(fn, "")[:40], rec.get(fs, "")[:24],
                         rec.get(fc, "")[:40], rec.get(fd, "")[:10]])
        except (TypeError, ValueError):
            pass

rows = [w for w in rows if -30 < w[0] < -9 and 137 < w[1] < 154]
out = {"source": "Queensland Government — Coal seam gas well locations, Feb 2015 snapshot (via data.gov.au)", "source_url": LANDING,
       "download_url": URL, "updated": time.strftime("%Y-%m-%d"), "columns": ["lat", "lon", "name", "status", "company", "date"],
       "wells": rows}
(ROOT / "data/wells_qld.json").write_text(json.dumps(out, separators=(",", ":")))
print(len(rows), "wells written")
if not rows:
    sys.exit("no wells parsed")
