# RigMap

A free, open atlas of the world's offshore oil and gas: every drilling rig, production platform, floating production unit
(FPSO, FSO, FLNG, FSRU), LNG plant and pipeline, catalogued by country. It covers what's operating, what's being built, what's
planned and what's being decommissioned. Part of the same family as
[Avian Visitors — New Zealand](https://github.com/tandarra/avianvisitors-NewZealand) and
[Aerial Visitors](https://github.com/tandarra/AerialVisitors): the same paper-and-ink look, a world atlas with country checklists,
and one repository that anyone can help complete.

<table>
<tr>
<td width="50%"><a href="atlas.html"><img src="docs/images/atlas-map.jpg" alt="RigMap Atlas world map"></a></td>
<td width="50%"><a href="production.html#project=ichthys"><img src="docs/images/production-ichthys.jpg" alt="Ichthys LNG project on the production map"></a></td>
</tr>
<tr>
<td align="center"><sub><b>Atlas</b>: every country's offshore and LNG checklist, shaded by how much is catalogued</sub></td>
<td align="center"><sub><b>Production map</b>: projects, pipelines, AIS tanker activity and live sea state</sub></td>
</tr>
</table>

**Atlas:** [`atlas.html`](atlas.html) is a world map where each country is shaded by how many assets it has catalogued. Click a
country to open its checklist, grouped by status, and see how much is documented.

**Drilling map:** [`index.html`](index.html) shows 294 drillships, semisubmersibles and jackups with contractor, client, contract
dates, disclosed dayrates, specs, photos, AIS links and live weather. Filter by company, rig type, country or status.

**Production map:** [`production.html`](production.html) shows platforms, FPSOs, FLNGs, FSRUs, LNG and gas plants, compressor
stations, pipelines and Queensland CSG wells. Project cards (Ichthys, QCLNG, GLNG, APLNG, Māui and more) show partners, capex,
contractors and key dates, each with its sources. A worldwide **open-data layer** adds every offshore platform from
OpenStreetMap and the Norwegian and US registers.

**Assets by country:** [`COUNTRIES.md`](COUNTRIES.md) is every country folder with its status counts and documented share.

**Help complete it:** see [`CONTRIBUTING.md`](CONTRIBUTING.md). Pick a country, add a row with a source link, and open a pull request.

## How it fits together

1. **Country folders.** `data/countries/<country>/` holds `facilities.csv`, `projects.json`, `pipelines.geojson`, `country.json`
   and a README with that country's checklist. There are 78 folders, including empty ones waiting to be built out.
2. **Build.** `scripts/build_data.py` validates every folder and merges them into the files the maps read, then regenerates
   `COUNTRIES.md` and each country README's table. It runs automatically on every push and checks every pull request.
3. **Open data.** `scripts/fetch_platforms.py` pulls every offshore platform from OpenStreetMap, the Norwegian Offshore
   Directorate (Sodir) and BOEM each week, so uncatalogued platforms still show on the map with a source link, ready to promote
   into a country folder.
4. **Live data.** AIS positions and tanker activity (BarentsWatch for Norway, MyShipTracking worldwide), weather and sea state
   (Open-Meteo), plus photos and spec links (operator sites, Wikipedia and Wikimedia Commons).

## What's in here

| Path | What it is |
|---|---|
| `atlas.html`, `data/world-110m.json`, `vendor/` | World atlas front page (d3-geo + Natural Earth 110m via world-atlas) |
| `index.html`, `assets/app.js` | Drilling rig map |
| `production.html`, `assets/production.js` | Production, LNG and pipeline map |
| `assets/style.css`, `assets/weather.js` | Shared paper-and-ink theme; live weather and sea state |
| `data/countries/<country>/` | **The catalogue**: one working folder per country (see CONTRIBUTING.md) |
| `data/facilities.csv`, `data/projects.json`, `data/pipelines.geojson`, `data/atlas.json` | Merged from the country folders by `build_data.py`. Don't edit these directly |
| `COUNTRIES.md` | Progress by country, generated |
| `data/rigs.csv`, `data/operators.json` | Drilling rigs (from contractors' fleet status reports) and contractors |
| `data/platforms_open.json` | Worldwide open-data platforms (OpenStreetMap, Sodir, BOEM), weekly |
| `data/wells_qld.json` | Queensland CSG wells (Queensland Government, Feb 2015 snapshot), monthly |
| `data/ais.json`, `data/offloading.json`, `data/mmsi_cache.json` | Live AIS positions, tanker visits at facilities, learned MMSIs |
| `data/enrich.json` | Photos, spec-sheet links, logos and Wikipedia links, weekly |
| `scripts/build_data.py` | Validate and merge the country folders; writes COUNTRIES.md and the country README tables |
| `scripts/add_assets.py` | Quick way to append several curated assets to country folders |
| `scripts/fetch_platforms.py`, `scripts/fetch_csg_wells.py` | Open-data importers |
| `scripts/ais_norway.py`, `scripts/ais_mst.py` | AIS collectors with tanker-at-facility inference |
| `scripts/enrich.py` | Photos, spec links and logos |
| `scripts/seed_rigs.py` | Drilling rig dataset builder |
| `scripts/build_demo.py` | Builds a single-file preview with the data built in |
| `functions/api/positions.js` | Optional Cloudflare Function for VesselFinder / AISHub positions |

## Data rules

- **Public sources only**, and every fact should be checkable. Projects list their sources; facilities have a `sources` column.
- **Positions say how good they are.** `APPROX` means the field or site location, `LIVE AIS` means broadcast just now. Pipeline
  routes are schematic unless stated otherwise.
- **Status is part of the record**: operating, construction, planned, decommissioning or decommissioned.
- **Tanker activity is inferred, not reported.** A tanker counts as alongside when it is stopped within 2 km of a facility (8 km if
  the facility's position is approximate). Loading or discharging is judged from its reported draught change, which is a hint, not
  proof. Every visit links to MarineTraffic and VesselFinder.

## Automation (GitHub Actions)

| Workflow | When | Needs |
|---|---|---|
| Build country data | every push or PR touching `data/countries/` | — |
| Worldwide platforms (open data) | weekly | — |
| AIS positions (Norway) | every 6 h | secrets `BW_CLIENT_ID`, `BW_CLIENT_SECRET` (free BarentsWatch API client) |
| AIS worldwide (MyShipTracking) | every 12 h | secrets `MST_API_KEY`, `MST_SECRET_KEY`; capped at 150 credits per run |
| Enrich (photos, spec links, logos) | weekly | — |
| Queensland CSG wells | monthly | — |

To add a secret, open `https://github.com/tandarra/Rigmap/settings/secrets/actions/new`. Run any workflow on demand from the **Actions** tab.

## Deploying

Cloudflare Pages: go to **Workers & Pages → Create → Pages → Connect to Git**, pick `tandarra/Rigmap`, set the framework preset
to **None**, leave the build command empty and set the output directory to `/`. Each data commit redeploys the site.

## Licence

Code: MIT. Data in `data/countries/`, `data/rigs.csv` and `data/operators.json`: CC BY 4.0. Third-party data keeps its own licence
(OpenStreetMap ODbL, Sodir NLOD, BOEM public domain, Queensland Government CC BY 4.0). See [LICENSE](LICENSE).
Not affiliated with any operator or drilling contractor.
