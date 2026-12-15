"""Worldwide oil & gas assets from Wikidata (CC0): data/wikidata_assets.json

Pulls every Wikidata item that is an oil field, gas field, oil platform, oil refinery,
LNG terminal, gas processing plant, FPSO or oil terminal (including subclasses) and has
coordinates — so every producing country shows up on the map, not just the ones
catalogued by hand. Class IDs are looked up by name at run time and printed in the log.

Row format: [lat, lon, name, kind, country, operator, year, qid, wikipedia, state]
  kind  = field | gas_field | platform | refinery | lng | gas_plant | fpso | terminal
  state = "" (in use / unknown) | "closed" (has a dissolution / retirement date)
"""
import json, pathlib, time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "tandarra-rigmap/1.0 (https://github.com/tandarra/rigmap; data pipeline)"}
API, SPARQL = "https://www.wikidata.org/w/api.php", "https://query.wikidata.org/sparql"

KINDS = {   # our kind -> Wikidata class labels to look up
    "field": ["oil field"],
    "gas_field": ["natural gas field", "gas field"],
    "platform": ["oil platform", "offshore platform"],
    "refinery": ["oil refinery"],
    "lng": ["LNG terminal", "liquefied natural gas terminal", "LNG plant"],
    "gas_plant": ["gas processing plant", "natural gas processing plant"],
    "fpso": ["floating production storage and offloading"],
    "terminal": ["oil terminal"],
}


def qid_for(label):
    r = requests.get(API, params={"action": "wbsearchentities", "format": "json", "language": "en", "type": "item", "limit": 3, "search": label},
                     headers=UA, timeout=60).json()
    for hit in r.get("search", []):
        if hit.get("label", "").lower() == label.lower():
            return hit["id"], hit.get("description", "")
    return None, None


classes = {}
for kind, labels in KINDS.items():
    for lb in labels:
        q, d = qid_for(lb)
        if q and q not in classes:
            classes[q] = kind
            print(f"{kind:9} {lb!r} -> {q} ({d})")
if not classes:
    raise SystemExit("no Wikidata classes resolved")

rows, seen = [], set()
for q, kind in classes.items():
    query = f"""
SELECT ?item ?itemLabel ?coord ?countryLabel ?opLabel ?start ?end ?article WHERE {{
  ?item wdt:P31/wdt:P279* wd:{q}; wdt:P625 ?coord.
  OPTIONAL {{ ?item wdt:P17 ?country. }}
  OPTIONAL {{ ?item wdt:P137 ?op. }}
  OPTIONAL {{ ?item wdt:P571|wdt:P729|wdt:P575 ?start. }}
  OPTIONAL {{ ?item wdt:P576|wdt:P730|wdt:P3999 ?end. }}
  OPTIONAL {{ ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>. }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul,es,fr,de,ru,zh,ar,pt,it,nl,no". }}
}}"""
    for attempt in range(3):
        try:
            r = requests.get(SPARQL, params={"query": query, "format": "json"}, headers={**UA, "Accept": "application/sparql-results+json"}, timeout=300)
            r.raise_for_status()
            res = r.json()["results"]["bindings"]
            break
        except Exception as e:
            print(q, "attempt failed:", e); time.sleep(20); res = []
    n = 0
    for b in res:
        qid = b["item"]["value"].rsplit("/", 1)[-1]
        if qid in seen:
            continue
        try:
            lon, lat = map(float, b["coord"]["value"].replace("Point(", "").rstrip(")").split())
        except Exception:
            continue
        name = b.get("itemLabel", {}).get("value", "")
        if name == qid:
            name = ""
        seen.add(qid); n += 1
        rows.append([round(lat, 5), round(lon, 5), name, kind, b.get("countryLabel", {}).get("value", ""), b.get("opLabel", {}).get("value", ""),
                     b.get("start", {}).get("value", "")[:4], qid, b.get("article", {}).get("value", ""), "closed" if b.get("end") else ""])
    print(q, kind, n)
    time.sleep(2)

if not rows:
    raise SystemExit("no rows")
from collections import Counter
print("by kind:", Counter(r[3] for r in rows))
print("countries:", len({r[4] for r in rows if r[4]}))
out = {"updated": time.strftime("%Y-%m-%d"), "license": "CC0 — Wikidata", "columns": ["lat", "lon", "name", "kind", "country", "operator", "year", "qid", "wikipedia", "state"], "rows": rows}
(ROOT / "data/wikidata_assets.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print(len(rows), "rows written")
