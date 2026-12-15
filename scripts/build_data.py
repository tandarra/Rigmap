"""Merge and validate the per-country working folders.

  data/countries/<country>/facilities.csv    one row per facility (see CONTRIBUTING.md)
  data/countries/<country>/projects.json     project cards for that country
  data/countries/<country>/pipelines.geojson pipelines (schematic LineStrings)
  data/countries/<country>/README.md         notes + generated status table

Writes (generated — do not edit by hand):
  data/facilities.csv, data/projects.json, data/pipelines.geojson   (used by the maps)
  data/atlas.json                                                   (per-country summary)
  COUNTRIES.md                                                      (progress by country)
and refreshes the stats block in every country README.

Exit code 1 if validation fails (used by the GitHub check on pull requests).
Usage: python scripts/build_data.py [--check]
"""
import csv, json, re, sys, pathlib, datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
CDIR = ROOT / "data/countries"
CHECK_ONLY = "--check" in sys.argv
FIELDS = ["id", "name", "type", "status", "project", "operator", "owner", "field", "country", "lat", "lon", "pos_source",
          "start_year", "water_depth_m", "capacity", "notes", "sources", "url", "imo", "mmsi"]
TYPES = {"fpso", "fso", "flng", "fsru", "cpf", "semi", "tlp", "spar", "platform", "lng_plant", "gas_plant", "cpp", "terminal", "hub", "petrochem", "storage"}
STATUSES = ["producing", "construction", "planned", "decommissioning", "decommissioned", "idle", "unknown"]
STATUS_LABEL = {"producing": "Operating", "construction": "Construction", "planned": "Planned", "decommissioning": "Decommissioning",
                "decommissioned": "Decommissioned", "idle": "Idle / mothballed", "unknown": "Unverified"}
SITE = "https://tandarra.github.io/Rigmap"
errors, facs, projects, pipes, meta = [], [], [], [], {}


def documented(r, proj_sources):
    """A facility counts as documented when someone could verify its key facts."""
    has_src = bool(r.get("sources")) or bool(proj_sources.get(r.get("project")))
    has_date = bool(r.get("start_year")) or r.get("status") in ("planned", "construction")
    return bool(r.get("operator") and has_date and (r.get("capacity") or r.get("water_depth_m") or r.get("notes")) and has_src
                and r.get("status") != "unknown")


for d in sorted(p for p in CDIR.iterdir() if p.is_dir()):
    slug = d.name
    info = json.loads((d / "country.json").read_text()) if (d / "country.json").exists() else {"name": slug.replace("-", " ").title()}
    meta[slug] = info
    f = d / "facilities.csv"
    if f.exists():
        rd = csv.DictReader(open(f, encoding="utf-8"))
        missing = [c for c in ("id", "name", "type", "status", "lat", "lon") if c not in (rd.fieldnames or [])]
        if missing:
            errors.append(f"{f}: missing columns {missing}")
            continue
        for i, r in enumerate(rd, start=2):
            where = f"{d.name}/facilities.csv line {i} ({r.get('name')})"
            r = {k: (r.get(k) or "").strip() for k in FIELDS}
            r["country"] = r["country"] or info["name"]
            if not r["id"]:
                r["id"] = re.sub(r"[^a-z0-9]+", "-", r["name"].lower()).strip("-")
            if r["type"] not in TYPES:
                errors.append(f"{where}: type '{r['type']}' not one of {sorted(TYPES)}")
            if r["status"] not in STATUSES:
                errors.append(f"{where}: status '{r['status']}' not one of {STATUSES}")
            try:
                la, lo = float(r["lat"]), float(r["lon"])
                if not (-90 <= la <= 90 and -180 <= lo <= 180):
                    raise ValueError
            except ValueError:
                errors.append(f"{where}: lat/lon '{r['lat']},{r['lon']}' invalid")
            r["_folder"] = slug
            facs.append(r)
    pj = d / "projects.json"
    if pj.exists():
        for p in json.loads(pj.read_text() or "[]"):
            p["_folder"] = slug
            projects.append(p)
    pl = d / "pipelines.geojson"
    if pl.exists():
        for ft in json.loads(pl.read_text() or '{"features":[]}').get("features", []):
            ft["properties"]["country"] = ft["properties"].get("country") or info["name"]
            pipes.append(ft)

ids = {}
for r in facs:
    if r["id"] in ids:
        errors.append(f"duplicate id '{r['id']}' in {r['_folder']} and {ids[r['id']]}")
    ids[r["id"]] = r["_folder"]
pids = {p["id"] for p in projects}
for r in facs:
    if r["project"] and r["project"] not in pids:
        errors.append(f"{r['_folder']}: facility '{r['name']}' refers to unknown project '{r['project']}'")

if errors:
    print("Validation failed:\n  " + "\n  ".join(errors))
    sys.exit(1)
print(f"OK: {len(facs)} facilities, {len(projects)} projects, {len(pipes)} pipelines in {len(meta)} country folders")
if CHECK_ONLY:
    sys.exit(0)

proj_sources = {p["id"]: p.get("sources") for p in projects}
with open(ROOT / "data/facilities.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore"); w.writeheader(); w.writerows(facs)
(ROOT / "data/projects.json").write_text(json.dumps([{k: v for k, v in p.items() if k != "_folder"} for p in projects], indent=1, ensure_ascii=False))
(ROOT / "data/pipelines.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": pipes}, indent=1, ensure_ascii=False))

# ---- atlas + progress ----
today = datetime.date.today().isoformat()
rows = []
for slug, info in meta.items():
    fs = [r for r in facs if r["_folder"] == slug]
    st = {s: sum(1 for r in fs if r["status"] == s) for s in STATUSES}
    doc = sum(1 for r in fs if documented(r, proj_sources))
    rows.append({"slug": slug, "name": info["name"], "map_name": info.get("map_name", info["name"]), "iso2": info.get("iso2", ""),
                 "total": len(fs), "documented": doc, "status": st, "projects": sum(1 for p in projects if p["_folder"] == slug),
                 "pipelines": sum(1 for p in pipes if p["properties"]["country"] == info["name"]), "sources": info.get("open_data", []),
                 "assets": [{"id": r["id"], "name": r["name"], "type": r["type"], "status": r["status"], "operator": r["operator"],
                             "project": r["project"], "start": r["start_year"], "doc": documented(r, proj_sources)} for r in fs]})
(ROOT / "data/atlas.json").write_text(json.dumps({"updated": today, "countries": rows}, separators=(",", ":"), ensure_ascii=False))

tot = sum(r["total"] for r in rows); doc = sum(r["documented"] for r in rows)
pct = 100 * doc / tot if tot else 0
bar = "█" * round(pct / 2.5) + "░" * (40 - round(pct / 2.5))
active = [r for r in rows if r["total"]]
md = [f"# Offshore & LNG assets by country", "",
      f"## 🌏 World: {pct:.1f}% documented", "",
      f"`{bar}` **{doc:,} / {tot:,}** catalogued assets fully documented", "",
      f"**{tot:,} assets** in **{len(active)} countries** ({len(rows)} country folders) · "
      + " · ".join(f"{STATUS_LABEL[s]} {sum(r['status'][s] for r in rows):,}" for s in STATUSES) + f" · updated {today}", "",
      "Production platforms, floating production units (FPSO, FSO, FLNG, FSRU), LNG and gas plants, compressor stations and pipelines, "
      "catalogued per country in [`data/countries/`](data/countries/). *Documented* means the asset has an operator, a start-up date "
      "(or is under construction or planned), a capacity, depth or description, a verifiable source and a known status. "
      "Drilling rigs are tracked separately by contractor on the [drilling map](index.html).", "",
      "> **Help fill the map:** pick a country below, open its folder, and add or correct rows in `facilities.csv` with a source link. "
      "See [CONTRIBUTING.md](CONTRIBUTING.md). The open-data layer on the production map (OpenStreetMap, Sodir, BOEM) shows platforms not yet catalogued.", "",
      "| Country | Documented | Operating | Construction | Planned | Decommissioning | Decommissioned | Unverified | Folder |",
      "|---|---|---|---|---|---|---|---|---|"]
for r in sorted(rows, key=lambda r: (-r["total"], r["name"])):
    s = r["status"]
    d = f"{r['documented']} / {r['total']} ({100 * r['documented'] / r['total']:.0f}%)" if r["total"] else "— (to do)"
    md.append(f"| [{r['name']}]({SITE}/production.html#country={r['name'].replace(' ', '%20')}) | {d} | {s['producing']} | {s['construction']} | {s['planned']} | "
              f"{s['decommissioning']} | {s['decommissioned']} | {s['unknown']} | [`{r['slug']}/`](data/countries/{r['slug']}/) |")
(ROOT / "COUNTRIES.md").write_text("\n".join(md) + "\n")

# ---- refresh each country README's stats block ----
for r in rows:
    p = CDIR / r["slug"] / "README.md"
    if not p.exists():
        continue
    s = p.read_text()
    block = ["<!-- stats:start (generated by scripts/build_data.py — edits here are overwritten) -->",
             f"**{r['total']} assets catalogued · {r['documented']} documented** · " +
             " · ".join(f"{STATUS_LABEL[k]} {v}" for k, v in r["status"].items() if v) + f" · {r['projects']} projects · {r['pipelines']} pipelines · updated {today}", ""]
    if r["assets"]:
        block += ["| Asset | Type | Status | Operator | Start | Documented |", "|---|---|---|---|---|---|"]
        for a in sorted(r["assets"], key=lambda a: (STATUSES.index(a["status"]), a["name"])):
            block.append(f"| [{a['name']}]({SITE}/production.html#fac={a['id']}) | {a['type']} | {STATUS_LABEL[a['status']]} | {a['operator']} | {a['start']} | {'✓' if a['doc'] else '—'} |")
    else:
        block.append("_Nothing catalogued yet — add the first rows to `facilities.csv`._")
    block.append("<!-- stats:end -->")
    s = re.sub(r"<!-- stats:start.*?<!-- stats:end -->", "\n".join(block), s, flags=re.S) if "<!-- stats:start" in s else s + "\n" + "\n".join(block) + "\n"
    p.write_text(s)
print(f"wrote data/facilities.csv, projects.json, pipelines.geojson, atlas.json, COUNTRIES.md; world {doc}/{tot} documented")
