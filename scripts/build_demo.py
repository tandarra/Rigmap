"""Build a single self-contained demo HTML (data + CSS + JS inlined, vector
land basemap instead of tiles) for previewing without hosting.

Usage: python scripts/build_demo.py path/to/land-50m.json out.html
(land-50m.json comes from the `world-atlas` npm package.)
"""
import csv, json, sys, pathlib, subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
land_path, out = sys.argv[1], sys.argv[2]
# convert TopoJSON -> GeoJSON with topojson-client (node) so the page needs no extra lib
land = json.loads(subprocess.check_output(["node", "-e",
    "const t=require('topojson-client');const j=require(process.argv[1]);process.stdout.write(JSON.stringify(t.feature(j,j.objects.land)))",
    land_path], cwd="/tmp/vendor"))
embed = {
    "rigs": list(csv.DictReader(open(ROOT / "data/rigs.csv"))),
    "operators": json.loads((ROOT / "data/operators.json").read_text()),
    "enrich": json.loads((ROOT / "data/enrich.json").read_text()),
    "ais": json.loads((ROOT / "data/ais.json").read_text()),
    "land": land,
}
html = (ROOT / "index.html").read_text()
css = (ROOT / "assets/style.css").read_text()
js = (ROOT / "assets/app.js").read_text()
html = html.replace('<link rel="stylesheet" href="assets/style.css">', f"<style>{css}</style>")
html = html.replace('<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">', "")
data = json.dumps(embed, separators=(",", ":")).replace("</", "<\\/")
html = html.replace('<script src="assets/app.js"></script>',
                    f"<script>window.RIGMAP_EMBED={data};</script>\n<script>{js}</script>")
html = html.replace('<div class="brand-sub">Tandarra · offshore fleet</div>', '<div class="brand-sub">Tandarra · demo preview</div>')
pathlib.Path(out).write_text(html)
print(out, round(len(html) / 1024), "KB")
