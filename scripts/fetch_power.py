"""Build the energy map dataset: data/power_plants.json

Sources, merged into one list (each optional — a failing source is skipped):
  0  WRI Global Power Plant Database v1.3 (CC BY 4.0) — ~35,000 operating plants, data to 2021.
  1  Wikidata power stations (CC0) — current; includes plants under construction and retired, with Wikipedia links.
  2  OpenStreetMap power plants with a stated MW output, and plants tagged as under construction (ODbL).
  3  US EIA-860M monthly generator inventory (public domain) — operating, under construction, planned and retired.
  4  UK Renewable Energy Planning Database (Open Government Licence) — operational, under construction and consented.
  5  Global Energy Monitor trackers (CC BY 4.0) — read from data/gem/*.xlsx|csv if someone has added the download.

Points from later sources that sit within ~2 km of an earlier plant of the same fuel are treated as the same plant:
they only add what's missing (Wikipedia link, newer status). Everything else is added as a new plant.

Compact format (keeps the file small enough for phones): repeated strings are stored once in lookup tables.
Row: [lat, lon, name, fuel_i, mw, owner_i, year, country_i, gen_gwh, gen_year, url_i, id, other_fuels, status, src, wiki, image]
  image = Wikimedia Commons file name (from Wikidata P18), shown with credit on the energy map.
  wiki = English Wikipedia article title; source links for Wikidata / OSM / EIA records are built from the id in the browser.
  status = o operating | c under construction | p planned / consented | r retired
"""
import csv, glob, io, json, math, pathlib, re, time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}
SOURCES = [
    {"name": "WRI Global Power Plant Database v1.3", "license": "CC BY 4.0", "url": "https://datasets.wri.org/dataset/globalpowerplantdatabase"},
    {"name": "Wikidata", "license": "CC0", "url": "https://www.wikidata.org/"},
    {"name": "OpenStreetMap", "license": "ODbL — © OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright"},
    {"name": "US EIA-860M (monthly generator inventory)", "license": "Public domain", "url": "https://www.eia.gov/electricity/data/eia860m/"},
    {"name": "UK Renewable Energy Planning Database", "license": "Open Government Licence", "url": "https://www.gov.uk/government/publications/renewable-energy-planning-database-monthly-extract"},
    {"name": "Global Energy Monitor — power trackers", "license": "CC BY 4.0", "url": "https://globalenergymonitor.org/projects/global-integrated-power-tracker/"},
]
FUELS = ["Coal", "Gas", "Oil", "Hydro", "Nuclear", "Geothermal", "Solar", "Wind", "Biomass", "Waste", "Wave and Tidal", "Storage", "Cogeneration", "Petcoke", "Other"]


def fuel_of(text):
    t = (text or "").lower()
    for pat, f in [(r"nuclear", "Nuclear"), (r"geotherm", "Geothermal"), (r"solar|photovolt|\bpv\b", "Solar"), (r"wind", "Wind"),
                   (r"hydro|pumped|run.of.river|dam\b", "Hydro"), (r"tidal|wave", "Wave and Tidal"),
                   (r"coal|lignite|anthracite", "Coal"), (r"petcoke|petroleum coke", "Petcoke"), (r"biomass|bio.?gas|wood|landfill|bagasse", "Biomass"),
                   (r"waste|refuse|incinerat", "Waste"), (r"natural gas|\bgas\b|ccgt|ocgt|combined cycle|lng", "Gas"), (r"oil|diesel|fuel oil|distillate", "Oil"),
                   (r"batter|storage|bess", "Storage")]:
        if re.search(pat, t):
            return f
    return "Other"


T = {"fuels": {f: i for i, f in enumerate(FUELS)}, "owners": {"": 0}, "countries": {("", ""): 0}, "urls": {"": 0}}
def ix(table, key):
    d = T[table]
    if key not in d:
        d[key] = len(d)
    return d[key]


rows = []
grid = {}
def cell(lat, lon):
    return (round(lat / 0.02), round(lon / 0.02))
STOP = set("power station plant wind farm solar park pv energy project offshore onshore hydro hydroelectric electric generating facility centre center "
           "ltd limited the of and de la del phase extension unit units gas ccgt ocgt combined cycle storage battery bess substation site community".split())
def toks(name):
    return {t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(t) > 2 and t not in STOP}
def find_near(lat, lon, fuel, name="", km=2.0, name_km=20.0):
    """Same plant if: same fuel within 2 km, or same fuel within 20 km and the names share their distinctive words
    (offshore wind farms and big hydro schemes are often placed kilometres apart by different registers)."""
    fi = T["fuels"].get(fuel, 14)
    nt = toks(name)
    cx, cy = cell(lat, lon)
    reach = int(name_km / 2.2) + 1 if nt else 1
    best, bd = None, 1e9
    for dx in range(-reach, reach + 1):
        for dy in range(-reach, reach + 1):
            for r in grid.get((cx + dx, cy + dy), []):
                d = math.hypot((r[0] - lat) * 111, (r[1] - lon) * 111 * math.cos(math.radians(lat)))
                if d > name_km:
                    continue
                o = toks(r[2]) if nt else set()
                same_name = bool(nt and o and len(nt & o) / len(nt | o) >= 0.5)
                if r[3] != fi and not (same_name and d <= 8):     # different fuel: only the same name close by counts
                    continue
                if d <= km or same_name:
                    if d < bd:
                        best, bd = r, d
    return best
def add(lat, lon, name, fuel, mw, owner, year, iso3, country, gen, gy, url, pid, other, status, src, wiki="", img=""):
    try:
        mw = round(float(mw or 0), 1)
    except ValueError:
        mw = 0
    r = [round(lat, 3), round(lon, 3), name, ix("fuels", fuel if fuel in FUELS else "Other"), mw, ix("owners", owner or ""),
         str(year or ""), ix("countries", (iso3 or "", country or "")), gen, gy, ix("urls", url or ""), pid, other, status, src, wiki, img]
    rows.append(r)
    grid.setdefault(cell(lat, lon), []).append(r)
    return r
def merge_or_add(lat, lon, name, fuel, mw, owner, year, iso3, country, url, pid, status, src, wiki="", img=""):
    hit = find_near(lat, lon, fuel, name)
    if hit:
        if img and not hit[16]:
            hit[16] = img
        if wiki and not hit[15]:
            hit[15] = wiki.replace("https://en.wikipedia.org/wiki/", "")
        if status in ("r", "c") and hit[13] == "o" and src in (3, 4, 5):     # official registers may update status
            hit[13] = status
        try:
            if not hit[4] and mw:
                hit[4] = round(float(mw), 1)
        except ValueError:
            pass
        if hit[5] == 0 and owner:
            hit[5] = ix("owners", owner)
        return False
    add(lat, lon, name, fuel, mw, owner, year, iso3, country, "", "", url, pid, "", status, src, wiki, img)
    return True


PREV = None
def reuse_previous(src):
    """A source was unreachable this run: carry its plants over from the last published file instead of dropping them."""
    global PREV
    try:
        PREV = PREV or json.loads((ROOT / "data/power_plants.json").read_text())
    except Exception:
        return
    n = 0
    for r in PREV.get("rows", []):
        if len(r) > 14 and r[14] == src:
            fuel = PREV["fuels"][r[3]]; owner = PREV["owners"][r[5]]; iso, cname = PREV["countries"][r[7]]
            if merge_or_add(r[0], r[1], r[2], fuel, r[4], owner, r[6], iso, cname, "", r[11], r[13], src, r[15], r[16] if len(r) > 16 else ""):
                n += 1
    print(f"source {src}: unreachable — reused {n} plants from the previous file")


# ---------- 0. WRI GPPD ----------
try:
    text = requests.get("https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv",
                        headers=UA, timeout=300).text
    n = 0
    for r in csv.DictReader(io.StringIO(text)):
        try:
            lat, lon, mw = float(r["latitude"]), float(r["longitude"]), float(r["capacity_mw"] or 0)
        except ValueError:
            continue
        gen, gy = "", ""
        for y in range(2019, 2012, -1):
            v = r.get(f"generation_gwh_{y}")
            if v:
                gen, gy = round(float(v)), str(y); break
        if not gen:
            for y in range(2017, 2012, -1):
                v = r.get(f"estimated_generation_gwh_{y}")
                if v:
                    gen, gy = round(float(v)), f"{y} est."; break
        yr = r["commissioning_year"]
        add(lat, lon, r["name"], r["primary_fuel"], mw, r["owner"], str(int(float(yr))) if yr else "", r["country"], r["country_long"], gen, gy,
            r["url"], r["gppd_idnr"], "/".join(x for x in (r["other_fuel1"], r["other_fuel2"], r["other_fuel3"]) if x), "o", 0)
        n += 1
    print("gppd:", n)
except Exception as e:
    print("gppd failed:", e)
COUNTRY = {name: iso for (iso, name) in T["countries"] if name}


# ---------- 1. Wikidata ----------
def sparql(q):
    for attempt in range(3):
        try:
            r = requests.get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"},
                             headers={**UA, "Accept": "application/sparql-results+json"}, timeout=300)
            r.raise_for_status()
            return json.loads(r.text, strict=False)["results"]["bindings"]   # tolerate stray control characters in labels
        except Exception as e:
            print("sparql attempt failed:", e); time.sleep(20)
    return []
try:
    q = """
SELECT ?item ?itemLabel ?coord ?cap ?unitLabel ?img ?ownLabel ?opLabel ?start ?end ?stateLabel ?typeLabel ?countryLabel ?article WHERE {
  ?item wdt:P31/wdt:P279* wd:Q159719; wdt:P625 ?coord; p:P625/psv:P625/wikibase:geoLongitude ?lon.
  FILTER(?lon >= LON0 && ?lon < LON1)
  OPTIONAL { ?item p:P2109/psv:P2109 [wikibase:quantityAmount ?cap; wikibase:quantityUnit ?unit]. ?unit rdfs:label ?unitLabel. FILTER(LANG(?unitLabel) = "en") }
  OPTIONAL { ?item wdt:P18 ?img. }
  OPTIONAL { ?item wdt:P127 ?own. }
  OPTIONAL { ?item wdt:P137 ?op. }
  OPTIONAL { ?item wdt:P571|wdt:P729 ?start. }
  OPTIONAL { ?item wdt:P576|wdt:P730|wdt:P3999 ?end. }
  OPTIONAL { ?item wdt:P5817 ?state. }
  OPTIONAL { ?item wdt:P31 ?type. }
  OPTIONAL { ?item wdt:P17 ?country. }
  OPTIONAL { ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul,es,fr,de,pt,ru,zh,ja". }
}"""
    seen, added, merged = {}, 0, 0
    res, ok = [], True
    for lon0 in range(-180, 180, 30):          # in longitude bands — one big query gets cut off mid-response
        part = sparql(q.replace("LON0", str(lon0)).replace("LON1", str(lon0 + 30)))
        print(f"wikidata band {lon0}..{lon0 + 30}: {len(part)} rows")
        if not part and lon0 in (-120, -90, 0, 90, 120):   # bands that always have plants
            ok = False
        res += part
        time.sleep(3)
    if not ok:
        res = []
        reuse_previous(1)
    for b in res:
        qid = b["item"]["value"].rsplit("/", 1)[-1]
        rec = seen.setdefault(qid, {"types": set()})
        for k in ("itemLabel", "coord", "cap", "unitLabel", "img", "ownLabel", "opLabel", "start", "end", "stateLabel", "countryLabel", "article"):
            if k in b and k not in rec:
                rec[k] = b[k]["value"]
        if "typeLabel" in b:
            rec["types"].add(b["typeLabel"]["value"])
    for qid, rec in seen.items():
        try:
            lon, lat = map(float, rec["coord"].replace("Point(", "").rstrip(")").split())
        except Exception:
            continue
        name = rec.get("itemLabel", qid)
        if name == qid:
            continue
        fuel = fuel_of(" ".join(rec["types"]) + " " + name)
        state = (rec.get("stateLabel") or "").lower()
        status = "r" if rec.get("end") or re.search(r"decommission|demolish|closed|retired|abandon", state) else \
                 "c" if re.search(r"construction", state) else "p" if re.search(r"plan|propos", state) else "o"
        try:
            mw = float(rec.get("cap", 0) or 0)
            unit = (rec.get("unitLabel") or "").lower()
            mw *= {"watt": 1e-6, "kilowatt": 1e-3, "megawatt": 1, "gigawatt": 1e3, "watt peak": 1e-6, "kilowatt peak": 1e-3, "megawatt peak": 1}.get(unit, 0 if unit else 1)
        except ValueError:
            mw = 0
        country = rec.get("countryLabel", "")
        if merge_or_add(lat, lon, name, fuel, mw, rec.get("ownLabel") or rec.get("opLabel", ""), (rec.get("start") or "")[:4], COUNTRY.get(country, ""),
                        country, "", qid, status, 1, rec.get("article", "").replace("https://en.wikipedia.org/wiki/", ""),
                        requests.utils.unquote(rec.get("img", "").rsplit("/", 1)[-1])):
            added += 1
        else:
            merged += 1
    print(f"wikidata: {len(seen)} items, {added} new, {merged} matched existing")
except Exception as e:
    print("wikidata failed:", e)


# ---------- 2. OpenStreetMap ----------
try:
    q = ('[out:json][timeout:900];('
         'nwr["power"="plant"]["plant:output:electricity"~"[0-9.]+ ?(MW|GW)"];'
         'nwr["construction:power"="plant"];nwr["power"="construction"]["construction"="plant"];);out center tags;')
    data = None
    for ep in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter"):
        try:
            data = requests.post(ep, data={"data": q}, headers=UA, timeout=1000).json()
            print("overpass ok:", ep, len(data.get("elements", [])))
            break
        except Exception as e:
            print("overpass failed:", ep, e); time.sleep(20)
    if not data:
        reuse_previous(2)
    added = merged = 0
    for el in (data or {}).get("elements", []):
        c = el if el["type"] == "node" else el.get("center")
        t = el.get("tags", {})
        if not c or not t.get("name"):
            continue
        m = re.match(r"([0-9.]+)\s*(MW|GW)", t.get("plant:output:electricity", ""))
        try:
            mw = float(m.group(1)) * (1000 if m.group(2) == "GW" else 1) if m else 0
        except ValueError:
            mw = 0
        status = "c" if t.get("construction:power") == "plant" or t.get("power") == "construction" else "o"
        fuel = fuel_of(" ".join(t.get(k, "") for k in ("plant:source", "generator:source", "plant:method", "name")))
        wp = t.get("wikipedia", "")
        if merge_or_add(c["lat"], c["lon"], t["name"], fuel, mw, t.get("operator", ""), (t.get("start_date") or "")[:4], "", "",
                        "", f"osm-{el['type'][0]}{el['id']}", status, 2, wp.split(':', 1)[-1].replace(' ', '_') if wp.startswith("en:") else ""):
            added += 1
        else:
            merged += 1
    print(f"osm: {added} new, {merged} matched existing")
except Exception as e:
    print("osm failed:", e)


# ---------- 3. US EIA-860M ----------
def eia_sheet(ws):
    it = ws.iter_rows(values_only=True)
    hdr = None
    for row in it:
        if row and "Plant ID" in [str(x).strip() if x else "" for x in row]:
            hdr = [str(x).strip() if x else "" for x in row]; break
    if not hdr:
        return []
    return [dict(zip(hdr, row)) for row in it if row and any(row)]
try:
    import openpyxl
    months = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
    now = time.gmtime(); wb = None
    for back in range(0, 6):
        y, mi = now.tm_year, now.tm_mon - 1 - back
        while mi < 0:
            mi += 12; y -= 1
        url = f"https://www.eia.gov/electricity/data/eia860m/xls/{months[mi]}_generator{y}.xlsx"
        r = requests.get(url, headers=UA, timeout=300)
        if r.ok and r.content[:2] == b"PK":
            wb = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True); print("eia:", url); break
    if wb:
        print("eia sheets:", wb.sheetnames)
        plants = {}
        for sheet, status in [("Operating", "o"), ("Planned", "p"), ("Retired", "r")]:
            if sheet not in wb.sheetnames:
                continue
            for g in eia_sheet(wb[sheet]):
                try:
                    lat, lon = float(g.get("Latitude")), float(g.get("Longitude"))
                except (TypeError, ValueError):
                    continue
                st = status
                if sheet == "Planned" and str(g.get("Status", "")).strip()[:1] in ("U", "V", "T"):   # U/V/T = under construction / testing
                    st = "c"
                if sheet == "Retired" and str(g.get("Retirement Year") or "0")[:4] < "2015":
                    continue
                key = (g.get("Plant ID"), st)
                p = plants.setdefault(key, {"lat": lat, "lon": lon, "name": g.get("Plant Name", ""), "owner": g.get("Entity Name", ""), "mw": 0, "tech": {},
                                            "year": "", "st": st, "pid": g.get("Plant ID")})
                try:
                    mw = float(g.get("Nameplate Capacity (MW)") or 0)
                except ValueError:
                    mw = 0
                p["mw"] += mw
                tech = str(g.get("Technology", ""))
                p["tech"][tech] = p["tech"].get(tech, 0) + mw
                yr = str(g.get("Operating Year") or g.get("Planned Operation Year") or "")[:4]
                p["year"] = min(p["year"], yr) if p["year"] and yr else (p["year"] or yr)
        added = merged = 0
        for p in plants.values():
            tech = max(p["tech"], key=p["tech"].get) if p["tech"] else ""
            if merge_or_add(p["lat"], p["lon"], p["name"], fuel_of(tech), p["mw"], p["owner"], p["year"], "USA", "United States of America",
                            "", f"eia-{p['pid']}-{p['st']}", p["st"], 3):
                added += 1
            else:
                merged += 1
        print(f"eia: {len(plants)} plants, {added} new, {merged} matched existing")
except Exception as e:
    print("eia failed:", e)


# ---------- 4. UK REPD ----------
try:
    from pyproj import Transformer
    tf = Transformer.from_crs("EPSG:27700", "EPSG:4326", always_xy=True)
    links = []
    for u in ("https://www.gov.uk/api/content/government/publications/renewable-energy-planning-database-monthly-extract",
              "https://www.gov.uk/government/publications/renewable-energy-planning-database-monthly-extract"):
        try:
            links = re.findall(r'(https://assets\.publishing\.service\.gov\.uk/[^"\'<>\s\\]+\.csv)', requests.get(u, headers=UA, timeout=120).text)
        except Exception as e:
            print("repd page failed:", u, e)
        if links:
            break
    print("repd csv:", links[:3])
    t = requests.get(links[0], headers=UA, timeout=300).content.decode("latin-1")
    rd = csv.DictReader(io.StringIO(t))
    print("repd fields:", rd.fieldnames[:30])
    added = merged = 0
    for r in rd:
        r = {k.strip(): v for k, v in r.items() if k}
        st = (r.get("Development Status (short)") or "").lower()
        status = "o" if "operational" in st else "c" if "under construction" in st else "r" if "decommission" in st else \
                 "p" if re.search(r"awaiting construction|permission granted|application submitted", st) else None
        if not status:
            continue
        try:
            x, y = float(r.get("X-coordinate") or ""), float(r.get("Y-coordinate") or "")
            lon, lat = tf.transform(x, y)
            mw = float(r.get("Installed Capacity (MWelec)") or 0)
        except ValueError:
            continue
        if merge_or_add(lat, lon, r.get("Site Name", ""), fuel_of(r.get("Technology Type", "")), mw, r.get("Operator (or Applicant)", ""),
                        (r.get("Operational") or "")[-4:], "GBR", "United Kingdom", SOURCES[4]["url"], "repd-" + (r.get("Ref ID") or r.get("Old Ref ID") or ""), status, 4):
            added += 1
        else:
            merged += 1
    print(f"repd: {added} new, {merged} matched existing")
except Exception as e:
    print("repd failed:", e)


# ---------- 5. Global Energy Monitor (if downloaded into data/gem/) ----------
def g(r, *ks):
    for k in ks:
        for kk in r:
            if kk.lower() == k.lower() and r[kk] not in (None, ""):
                return str(r[kk]).strip()
    return ""
for path in sorted(glob.glob(str(ROOT / "data/gem/*.xlsx")) + glob.glob(str(ROOT / "data/gem/*.csv"))):
    try:
        if path.endswith(".csv"):
            recs = list(csv.DictReader(open(path, encoding="utf-8-sig")))
        else:
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            recs = []
            for ws in wb.worksheets:
                it = ws.iter_rows(values_only=True)
                hdr = next(it, None)
                if not hdr or not any(h and re.search(r"latitude", str(h), re.I) for h in hdr):
                    continue
                hdr = [str(h or "").strip() for h in hdr]
                recs += [dict(zip(hdr, row)) for row in it if row and any(row)]
        print("gem", pathlib.Path(path).name, len(recs), "rows; columns:", list(recs[0].keys())[:40] if recs else [])
        stem_fuel = fuel_of(re.sub(r"oil.?(and|&)?.?gas", "gas", pathlib.Path(path).stem.replace("bioenergy", "biomass")))
        # GEM lists units/phases: roll them up to one point per site and status, so a plant isn't drawn once per unit
        groups = {}
        for r in recs:
            try:
                lat, lon = float(g(r, "Latitude")), float(g(r, "Longitude"))
            except ValueError:
                continue
            st = g(r, "Status").lower()
            status = "p" if re.search(r"pre-construction|pre-permit|permitted|announced|planned|proposed", st) else "c" if "construction" in st else \
                     "o" if st.startswith("operat") else "r" if re.search(r"retired|mothball", st) else None
            if not status:
                continue   # cancelled / shelved
            ft = g(r, "Fuel", "Type", "Technology Type", "Technology", "Fuel type")
            fuel = fuel_of(ft) if ft and fuel_of(ft) != "Other" else stem_fuel
            name = g(r, "Plant name", "Project Name", "Plant / Project name", "Name")
            loc = g(r, "GEM location ID") or f"{name}|{lat:.3f}|{lon:.3f}"
            k = (loc, status, fuel)
            try:
                mw = float(g(r, "Capacity (MW)", "Unit Capacity (MW)", "Capacity") or 0)
            except ValueError:
                mw = 0
            grp = groups.setdefault(k, {"lat": lat, "lon": lon, "name": name, "fuel": fuel, "mw": 0.0, "status": status, "years": [],
                                        "owner": g(r, "Owner(s)", "Owner", "Parent(s)", "Parent", "Operator(s)", "Operator"),
                                        "country": g(r, "Country/Area", "Country/area", "Country/Area 1", "Country"), "wiki": g(r, "Wiki URL"), "id": loc})
            grp["mw"] += mw
            y = g(r, "Start year", "Start Year")[:4]
            if y.isdigit():
                grp["years"].append(y)
        added = merged = 0
        for grp in groups.values():
            mw = round(grp["mw"], 1) or ""
            year = min(grp["years"]) if grp["years"] else ""
            hit = find_near(grp["lat"], grp["lon"], grp["fuel"], grp["name"])
            if hit and not (grp["status"] in ("c", "p") and hit[13] == "o"):
                # GEM is newer than GPPD/Wikidata: take its capacity, status and owner for the matched plant
                if mw:
                    hit[4] = mw
                hit[13] = grp["status"]
                if grp["owner"]:
                    hit[5] = ix("owners", grp["owner"])
                if not hit[6] and year:
                    hit[6] = year
                merged += 1
                continue
            add(grp["lat"], grp["lon"], grp["name"], grp["fuel"], mw, grp["owner"], year, "", grp["country"], "", "", grp["wiki"], f"gem-{grp['id']}", "", grp["status"], 5, "", "")
            added += 1
        print(f"gem {pathlib.Path(path).name}: {added} new, {merged} matched existing")
    except Exception as e:
        print("gem failed:", path, e)

# countries for points that came without one: nearest plant that has one
with_c = {}
for r in rows:
    if r[7]:
        with_c.setdefault(cell(r[0], r[1]), r[7])
for r in rows:
    if not r[7]:
        cx, cy = cell(r[0], r[1])
        for d in range(0, 25):
            hit = next((with_c[(cx + dx, cy + dy)] for dx in range(-d, d + 1) for dy in (-d, d) if (cx + dx, cy + dy) in with_c), None) or \
                  next((with_c[(cx + dx, cy + dy)] for dy in range(-d, d + 1) for dx in (-d, d) if (cx + dx, cy + dy) in with_c), None)
            if hit:
                r[7] = hit; break

if not rows:
    raise SystemExit("no plants")
has_gem = any(r[14] == 5 for r in rows)
out = {"updated": time.strftime("%Y-%m-%d"), "sources": SOURCES,
       "source": {"name": "WRI Global Power Plant Database, Wikidata, OpenStreetMap, US EIA-860M and UK REPD" + (", Global Energy Monitor" if has_gem else ""),
                  "license": "CC BY 4.0 · CC0 · ODbL · public domain · OGL", "url": "https://github.com/tandarra/rigmap",
                  "note": "Each plant shows which source it came from. WRI data runs to 2021; the other sources add newer, under-construction and planned plants."},
       "columns": ["lat", "lon", "name", "fuel_i", "mw", "owner_i", "year", "country_i", "gen_gwh", "gen_year", "url_i", "id", "other_fuels", "status", "src", "wiki", "image"],
       "fuels": list(T["fuels"]), "owners": list(T["owners"]), "countries": [list(c) for c in T["countries"]], "urls": list(T["urls"]), "rows": rows}
(ROOT / "data/power_plants.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
from collections import Counter
print(len(rows), "plants; by source", Counter(r[14] for r in rows), "by status", Counter(r[13] for r in rows))
