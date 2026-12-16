"""Build the energy map dataset: data/power_plants.json

Source: WRI Global Power Plant Database v1.3 (CC BY 4.0) — ~35,000 power stations in 167 countries
with fuel, capacity, owner, commissioning year and reported/estimated generation.
https://github.com/wri/global-power-plant-database

Compact format (keeps the file small enough for phones): repeated strings are stored once in lookup tables.
Row: [lat, lon, name, fuel_i, mw, owner_i, year, country_i, gen_gwh, gen_year, url_i, id, other_fuels]
  fuel_i / owner_i / country_i / url_i index into out["fuels"] / ["owners"] / ["countries"] ([iso3, name]) / ["urls"].
"""
import csv, io, json, pathlib, time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}

text = requests.get(URL, headers=UA, timeout=300).text
rows, T = [], {"fuels": {}, "owners": {}, "countries": {}, "urls": {}}
def ix(table, key):
    d = T[table]
    if key not in d:
        d[key] = len(d)
    return d[key]

for r in csv.DictReader(io.StringIO(text)):
    try:
        lat, lon, mw = float(r["latitude"]), float(r["longitude"]), float(r["capacity_mw"] or 0)
    except ValueError:
        continue
    gen, gy = "", ""
    for y in range(2019, 2012, -1):           # latest reported generation, else latest estimate
        v = r.get(f"generation_gwh_{y}")
        if v:
            gen, gy = round(float(v)), str(y); break
    if not gen:
        for y in range(2017, 2012, -1):
            v = r.get(f"estimated_generation_gwh_{y}")
            if v:
                gen, gy = round(float(v)), f"{y} est."; break
    yr = r["commissioning_year"]
    yr = str(int(float(yr))) if yr else ""
    other = "/".join(x for x in (r["other_fuel1"], r["other_fuel2"], r["other_fuel3"]) if x)
    rows.append([round(lat, 4), round(lon, 4), r["name"], ix("fuels", r["primary_fuel"]), round(mw, 1), ix("owners", r["owner"]), yr,
                 ix("countries", (r["country"], r["country_long"])), gen, gy, ix("urls", r["url"]), r["gppd_idnr"], other])

out = {"updated": time.strftime("%Y-%m-%d"),
       "source": {"name": "WRI Global Power Plant Database v1.3", "license": "CC BY 4.0", "url": "https://datasets.wri.org/dataset/globalpowerplantdatabase",
                  "note": "Capacity and ownership as reported up to 2021; generation is the latest reported year or WRI's estimate."},
       "columns": ["lat", "lon", "name", "fuel_i", "mw", "owner_i", "year", "country_i", "gen_gwh", "gen_year", "url_i", "id", "other_fuels"],
       "fuels": list(T["fuels"]), "owners": list(T["owners"]), "countries": [list(c) for c in T["countries"]], "urls": list(T["urls"]), "rows": rows}
(ROOT / "data/power_plants.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
from collections import Counter
print(len(rows), "plants;", Counter(out["fuels"][r[3]] for r in rows).most_common())
