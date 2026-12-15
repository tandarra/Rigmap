"""Build a self-contained demo HTML (data + CSS + JS inlined, vector land
basemap instead of tiles) for previewing without hosting.

Usage: python scripts/build_demo.py land-50m.json out.html [drilling|production]
(land-50m.json comes from the `world-atlas` npm package.)
"""
import csv, json, sys, pathlib, subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
land_path, out = sys.argv[1], sys.argv[2]
page = sys.argv[3] if len(sys.argv) > 3 else "drilling"
land = json.loads(subprocess.check_output(["node", "-e",
    "const t=require('topojson-client');const j=require(process.argv[1]);process.stdout.write(JSON.stringify(t.feature(j,j.objects.land)))",
    land_path], cwd="/tmp/vendor"))
rd = lambda p: json.loads((ROOT / p).read_text()) if (ROOT / p).exists() else {}
if page == "drilling":
    html_file, js_file = "index.html", "app.js"
    embed = {"rigs": list(csv.DictReader(open(ROOT / "data/rigs.csv"))), "operators": rd("data/operators.json"),
             "enrich": rd("data/enrich.json"), "ais": rd("data/ais.json")}
else:
    html_file, js_file = "production.html", "production.js"
    embed = {"facilities": list(csv.DictReader(open(ROOT / "data/facilities.csv"))), "projects": rd("data/projects.json"),
             "pipelines": rd("data/pipelines.geojson"), "ais": rd("data/ais.json"), "offloading": rd("data/offloading.json"),
             "enrich": rd("data/enrich.json"), "companies": rd("data/companies.json"), "wells": rd("data/wells_qld.json") or None, "open": rd("data/platforms_open.json") or None}
embed["land"] = land
html = (ROOT / html_file).read_text()
css = (ROOT / "assets/style.css").read_text()
html = html.replace('<link rel="stylesheet" href="assets/style.css">', f"<style>{css}</style>")
html = html.replace('<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">', "")
data = json.dumps(embed, separators=(",", ":")).replace("</", "<\\/")
for js in ("weather.js", js_file):
    code = (ROOT / "assets" / js).read_text()
    html = html.replace(f'<script src="assets/{js}"></script>', f"<script>{code}</script>" if js != js_file else f"<script>window.RIGMAP_EMBED={data};</script>\n<script>{code}</script>")
html = html.replace('href="index.html"', 'href="#" onclick="return false" title="Separate demo"').replace('href="production.html"', 'href="#" onclick="return false" title="Separate demo"')
pathlib.Path(out).write_text(html)
print(out, round(len(html) / 1024), "KB")
