"""Turn the Global Energy Monitor oil & gas trackers (CC BY 4.0) into map data.

Input (committed in data/gem-oilgas/, refreshed by hand from https://globalenergymonitor.org):
  gem-lng-terminals.xlsx       Global Gas Infrastructure Tracker — LNG Terminals (every export and import terminal, by unit)
  gem-oil-gas-extraction.xlsx  Global Oil and Gas Extraction Tracker (GOGET) — fields and projects, outlines, production

Output (used by the Production map, and the field layer on the Drilling map):
  data/gem_lng.json             one point per terminal per status (trains / units rolled up), plus GEM details for the
                                hand-curated LNG rows they match (curated rows win; GEM adds the wiki link and unit list)
  data/gem_fields.json          oil & gas field points (compact rows)
  data/gem_field_outlines.json  simplified field outlines, keyed by row index in gem_fields.json (lazy-loaded)

Attribution: "Global Energy Monitor (CC BY 4.0)".
Usage: python scripts/fetch_gem_oilgas.py      (needs pandas, openpyxl, shapely)
"""
import csv, json, math, pathlib, re, datetime, warnings
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "data/gem-oilgas"
WIKI = "https://www.gem.wiki/"
TODAY = datetime.date.today().isoformat()


def s(v):
    v = "" if v is None else str(v).strip()
    return "" if v.lower() in ("nan", "none", "nat") else v


def num(v):
    try:
        f = float(s(v))
        return f if math.isfinite(f) else None
    except ValueError:
        return None


def year(v):
    f = num(v)
    return str(int(f)) if f else ""


def wiki_slug(u):
    u = s(u)
    return u[len(WIKI):] if u.startswith(WIKI) else u


# ============================================================ LNG terminals
STATUS = {"operating": "producing", "construction": "construction", "proposed": "planned", "idled": "idle", "mothballed": "idle",
          "retired": "decommissioned", "cancelled": "cancelled", "shelved": "cancelled"}
GENERIC = {"lng", "terminal", "plant", "project", "floating", "fsru", "flng", "the", "and", "of", "import", "export", "gas", "station",
           "facility", "regasification", "liquefaction", "island", "lng-plant", "train", "trains", "phase"}
# curated row id -> GEM terminal name(s), where position or naming alone would not match them
ALIAS = {
    "karratha-gas-plant": ["North West Shelf LNG Terminal"],
    "ichthys-lng-plant": ["Ichthys FLNG Terminal", "Ichthys LNG Terminal"],
    "glng-plant": ["Gladstone LNG Terminal"],
    "aplng-plant": ["Australia Pacific LNG Terminal"],
    "qclng-plant": ["Queensland Curtis LNG Terminal"],
    "prigorodnoye-lng-sakhalin-2": ["Sakhalin II LNG Terminal"],
    "coral-sul-flng": ["Coral South FLNG Terminal"],
    "coral-norte-flng": ["Coral North FLNG Terminal"],
    "arctic-lng-2": ["Arctic LNG 2 Terminal"],
    "h-egh-esperanza-wilhelmshaven": ["Wilhelmshaven FSRU"],
    "mozambique-lng-afungi": ["Mozambique LNG Terminal"],
    "yamal-lng": ["Yamal LNG Terminal"],
    "pflng-satu": ["Satu FLNG Terminal"],
    "pflng-dua": ["Dua FLNG Terminal"],
    "gimi-flng": ["Greater Tortue Ahmeyim FLNG Terminal"],
    "tango-flng": ["Congo FLNG Terminal"],
    "taranaki-lng-import": ["Taranaki LNG Terminal"],
}


def tokens(t):
    return {w for w in re.findall(r"[a-z0-9]+", t.lower().replace("&", " ")) if w not in GENERIC and len(w) > 1}


def km(a, b, c, d):
    p = math.pi / 180
    x = (d - b) * p * math.cos((a + c) / 2 * p)
    return 6371 * math.hypot(x, (c - a) * p)


def curated_rows():
    out = []
    for f in sorted((ROOT / "data/countries").glob("*/facilities.csv")):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r.get("type") in ("lng_plant", "flng", "fsru"):
                try:
                    r["_lat"], r["_lon"] = float(r["lat"]), float(r["lon"])
                except (TypeError, ValueError):
                    continue
                out.append(r)
    return out


def lng():
    df = pd.read_excel(SRC / "gem-lng-terminals.xlsx", sheet_name="LNG Terminals", dtype=str).fillna("")
    about = pd.read_excel(SRC / "gem-lng-terminals.xlsx", sheet_name=0, header=None, dtype=str).fillna("")
    release = s(about.iloc[0, 0]) or "Global Gas Infrastructure Tracker — LNG Terminals"
    print(f"LNG: {len(df)} units, {df.ProjectID.nunique()} terminals — {release}")
    terms = {}
    for _, u in df.iterrows():
        lat, lon = num(u.Latitude), num(u.Longitude)
        if lat is None or lon is None:
            continue
        exp = s(u.FacilityType).lower() == "export"
        flo = s(u.Floating).lower() == "true"
        kind = ("flng" if flo else "lng_plant") if exp else ("fsru" if flo else "regas")
        st = STATUS.get(s(u.Status).lower(), "unknown")
        t = terms.setdefault(s(u.ProjectID), {"name": s(u.TerminalName), "lat": lat, "lon": lon, "groups": {}, "wiki": wiki_slug(u.Wiki),
                                              "country": s(u["Country/Area"]), "state": s(u["State/Province"]), "acc": s(u.Accuracy),
                                              "location": s(u.Location), "other": s(u.OtherNames)})
        g = t["groups"].setdefault((kind, st), {"units": [], "cap": 0.0, "owner": [], "parent": [], "operator": [], "start": [], "vessel": [],
                                                "gem_status": set(), "fid": [], "cost": 0.0, "offshore": False})
        cap = num(u.CapacityinMtpa)
        g["units"].append([s(u.UnitName) or "—", s(u.Status), round(cap, 2) if cap else None,
                           year(u.ActualStartYear) or year(u.LatestPlannedStartYear)])
        g["cap"] += cap or 0
        for k, col in (("owner", "Owner"), ("parent", "Parent"), ("operator", "Operator"), ("vessel", "FloatingVesselName"), ("fid", "FIDStatus")):
            v = s(u[col])
            if v and v not in g[k]:
                g[k].append(v)
        sy = year(u.ActualStartYear) if st == "producing" else (year(u.LatestPlannedStartYear) or year(u.ActualStartYear))
        if sy:
            g["start"].append(sy)
        g["gem_status"].add(s(u.Status))
        g["offshore"] |= s(u.Offshore).lower() == "true"
        g["cost"] += num(u.CostUSD) or 0

    # ---- match curated LNG rows (curated wins) ----
    cur = curated_rows()
    by_name = {t["name"].lower(): pid for pid, t in terms.items()}
    match = {}   # terminal id -> curated row
    for r in cur:
        for nm in ALIAS.get(r["id"], []):
            if nm.lower() in by_name:
                match[by_name[nm.lower()]] = r
    for pid, t in terms.items():
        if pid in match:
            continue
        kinds = {k for k, _ in t["groups"]}
        best, bs = None, None
        for r in cur:
            if r["id"] in ALIAS:
                continue
            d = km(t["lat"], t["lon"], r["_lat"], r["_lon"])
            if d > 40:
                continue
            want = {"lng_plant", "flng"} if r["type"] in ("lng_plant", "flng") else {"fsru", "regas"}
            if not kinds & want:
                continue
            ov = len(tokens(t["name"] + " " + t["other"]) & tokens(r["name"] + " " + r.get("field", "")))
            if not ov and d > 6:
                continue
            sc = (ov, -d)
            if bs is None or sc > bs:
                best, bs = r, sc
        if best is not None:
            match[pid] = best
    print("curated matches:")
    for pid, r in sorted(match.items(), key=lambda x: x[1]["id"]):
        print(f"  {r['id']:38} <- {terms[pid]['name']}")

    cols = ["id", "name", "kind", "status", "lat", "lon", "country", "state", "cap_mtpa", "operator", "owner", "parent", "start",
            "wiki", "units", "gem_status", "vessel", "fid", "cost_usd", "accuracy", "location", "other_names"]
    rows, curated = [], {}
    for pid, t in terms.items():
        r = match.get(pid)
        groups = sorted(t["groups"].items(), key=lambda kv: ["producing", "construction", "idle", "planned", "decommissioned", "cancelled", "unknown"].index(kv[0][1]))
        if r is not None:
            c = curated.setdefault(r["id"], {"wiki": [], "terminals": [], "units": [], "cap_mtpa": 0.0})
            c["wiki"].append(t["wiki"]); c["terminals"].append(t["name"])
            for (kind, st), g in groups:
                c["units"] += g["units"]
                if st == "producing":
                    c["cap_mtpa"] = round(c["cap_mtpa"] + g["cap"], 2)
        n = len(groups)
        for i, ((kind, st), g) in enumerate(groups):
            # curated row stands for the existing plant: keep only GEM expansions / proposals that differ from its status
            if r is not None and (st not in ("construction", "planned", "cancelled") or st == r["status"]):
                continue
            lat, lon = t["lat"], t["lon"]
            if i:   # same terminal, other status: nudge so both markers stay clickable
                a = 2 * math.pi * i / max(n, 3)
                lat, lon = lat + 0.006 * math.sin(a), lon + 0.006 * math.cos(a) / max(0.2, math.cos(math.radians(lat)))
            label = t["name"]
            if n > 1 or (r is not None):
                un = [x[0] for x in g["units"] if x[0] != "—"]
                if un:
                    label += f" ({', '.join(un[:4])}{'…' if len(un) > 4 else ''})"
            if kind in ("fsru", "flng") and g["vessel"]:
                label += f" — {g['vessel'][0]}"
            op = g["operator"][0] if g["operator"] else (re.sub(r"\s*\[.*?\]", "", g["parent"][0].split(";")[0]) if g["parent"] else "")
            rows.append([f"gem-{pid.lower()}-{kind}-{st}", label, kind, st, round(lat, 5), round(lon, 5), t["country"], t["state"],
                         round(g["cap"], 2) or None, op, "; ".join(g["owner"]), "; ".join(g["parent"]), min(g["start"]) if g["start"] else "",
                         t["wiki"], g["units"], ", ".join(sorted(g["gem_status"])), ", ".join(g["vessel"]), ", ".join(g["fid"]),
                         int(g["cost"]) or None, t["acc"], t["location"], t["other"]])
    from collections import Counter
    print("LNG rows:", len(rows), dict(Counter(r[2] for r in rows)), dict(Counter(r[3] for r in rows)))
    for c in ("Papua New Guinea", "Indonesia", "United States", "Canada", "Australia"):
        rs = [r for r in rows if r[6] == c]
        print(f"  {c}: {len(rs)} points ({sum(1 for r in rs if r[3] != 'cancelled')} not cancelled)"
              + (f", Alaska {sum(1 for r in rs if r[7] == 'Alaska')}" if c == "United States" else ""))
    out = {"updated": TODAY, "release": release,
           "source": {"name": "Global Energy Monitor — Global Gas Infrastructure Tracker (LNG Terminals)", "license": "CC BY 4.0",
                      "url": "https://globalenergymonitor.org/projects/global-gas-infrastructure-tracker/", "wiki": WIKI},
           "columns": cols, "rows": rows, "curated": curated}
    (ROOT / "data/gem_lng.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


# ============================================================ GOGET fields
FUEL = {"oil": "o", "gas": "g", "oil and gas": "og", "gas and condensate": "gc"}


def prod_text(df, key):
    """Latest year's production per fuel, in GEM's converted units."""
    out = {}
    df = df.copy()
    df["_y"] = pd.to_numeric(df["Data Year"], errors="coerce").fillna(0) if "Data Year" in df else 0
    df["_q"] = pd.to_numeric(df["Quantity (converted)"], errors="coerce")
    df = df[df._q.notna()]
    for uid, g in df.groupby(key):
        y = g._y.max()
        g = g[g._y == y]
        parts = []
        for _, r in g.iterrows():
            q = r._q
            unit = s(r["Units (converted)"]).replace("million bbl/y", "MMbbl/y").replace("million m³/y", "MMm³/y").replace("million boe/y", "MMboe/y")
            parts.append(f"{s(r['Fuel description'])} {q:,.3g} {unit}")
        out[uid] = "; ".join(parts[:4]) + (f" ({int(y)})" if y else "")
    return out


def fields():
    from shapely import wkt as W
    from shapely.geometry import mapping
    x = SRC / "gem-oil-gas-extraction.xlsx"
    about = pd.read_excel(x, sheet_name=0, header=None, dtype=str).fillna("")
    release = s(about.iloc[0, 0]) or "Global Oil and Gas Extraction Tracker"
    f = pd.read_excel(x, sheet_name="Field-level main data", dtype=str).fillna("")
    p = pd.read_excel(x, sheet_name="Project-level main data", dtype=str).fillna("")
    fp = prod_text(pd.read_excel(x, sheet_name="Field-level production data", dtype=str).fillna(""), "Unit ID")
    pp = prod_text(pd.read_excel(x, sheet_name="Project-level production data", dtype=str).fillna(""), "Project ID")
    print(f"GOGET: {len(f)} fields, {len(p)} projects — {release}")
    rows, outlines = [], []
    have = set()
    sfx = re.compile(r"\s*\((?:[^()]*)\)\s*$")

    def add(lat, lon, name, fuel, status, onoff, op, start, country, sub, prod, wiki, uid, wk, kind):
        i = len(rows)
        rows.append([round(lat, 4), round(lon, 4), sfx.sub("", name), FUEL.get(fuel, fuel), status, {"onshore": "on", "offshore": "off"}.get(onoff, ""),
                     op, start, country, sub, prod, wiki, kind])
        if wk:
            try:
                g = W.loads(wk)
                g = g.simplify(0.004, preserve_topology=True)
                if not g.is_empty:
                    gj = mapping(g)
                    polys = gj["coordinates"] if gj["type"] == "MultiPolygon" else [gj["coordinates"]] if gj["type"] == "Polygon" else []
                    enc = [[[[round(c[1], 3), round(c[0], 3)] for c in ring] for ring in poly[:1]] for poly in polys]   # outer rings, lat/lon
                    enc = [pg for pg in enc if len(pg[0]) >= 4]
                    if enc:
                        outlines.append([i, enc])
            except Exception as e:
                print("bad WKT:", name, e)

    for _, r in f.iterrows():
        lat, lon = num(r.Latitude), num(r.Longitude)
        wk = s(r["Field outline (WKT)"])
        if (lat is None or lon is None) and wk:
            try:
                c = W.loads(wk).representative_point(); lat, lon = c.y, c.x
            except Exception:
                pass
        if lat is None or lon is None:
            continue
        have.add(s(r["Unit ID"]))
        add(lat, lon, s(r["Unit Name"]), s(r["Fuel type"]), s(r.Status), s(r["Onshore/Offshore"]), s(r.Operator),
            year(r["Production start year"]), s(r["Country/Area"]), s(r["Subnational unit"]), fp.get(s(r["Unit ID"]), ""),
            wiki_slug(r["Wiki URL (field)"]) or wiki_slug(r["Wiki URL (project)"]), s(r["Unit ID"]), wk, "f")
    np_ = 0
    for _, r in p.iterrows():
        lat, lon = num(r.Latitude), num(r.Longitude)
        if lat is None or lon is None:
            continue
        units = [u.strip() for u in s(r["Units (list of IDs)"]).split(",") if u.strip()]
        if units and all(u in have for u in units):
            continue   # every field of the project is already on the map
        np_ += 1
        add(lat, lon, s(r["Project Name"]), s(r["Fuel type"]), s(r.Status), s(r["Onshore/Offshore"]), s(r.Operator),
            year(r["Production start year"]), s(r["Country/Area"]), s(r["Subnational unit"]), pp.get(s(r["Project ID"]), ""),
            wiki_slug(r["Wiki URL (project)"]), s(r["Project ID"]), s(r["Project outline (WKT)"]), "p")
    from collections import Counter
    print(f"field rows {len(rows)} (projects {np_}), outlines {len(outlines)}")
    for c in ("Papua New Guinea", "Indonesia", "United States", "Canada", "Malaysia", "Brunei", "Timor-Leste"):
        rs = [r for r in rows if r[8] == c]
        print(f"  {c}: {len(rs)}" + (f" (Alaska {sum(1 for r in rs if r[9] == 'Alaska')})" if c == "United States" else ""), dict(Counter(r[4] for r in rs)))
    src = {"name": "Global Energy Monitor — Global Oil and Gas Extraction Tracker", "license": "CC BY 4.0",
           "url": "https://globalenergymonitor.org/projects/global-oil-gas-extraction-tracker/", "wiki": WIKI}
    cols = ["lat", "lon", "name", "fuel", "status", "onoff", "operator", "start", "country", "subnational", "production", "wiki", "kind"]
    (ROOT / "data/gem_fields.json").write_text(json.dumps({"updated": TODAY, "release": release, "source": src, "columns": cols, "rows": rows},
                                                          separators=(",", ":"), ensure_ascii=False))
    (ROOT / "data/gem_field_outlines.json").write_text(json.dumps({"updated": TODAY, "source": src, "note": "[row index in gem_fields.json, [[[lat,lon],...] outer rings]]",
                                                                   "outlines": outlines}, separators=(",", ":")))


if __name__ == "__main__":
    lng()
    fields()
    for n in ("gem_lng.json", "gem_fields.json", "gem_field_outlines.json"):
        print(n, f"{(ROOT / 'data' / n).stat().st_size / 1e3:,.0f} kB")
