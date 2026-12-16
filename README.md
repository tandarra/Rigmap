# RigMap — offshore drilling fleet map

Interactive map of offshore drilling rigs (drillships, semisubmersibles, jackups and managed platform rigs) with the contractor, client, contract dates, disclosed dayrates, specs, photos and position. It's a static site hosted on **GitHub Pages**, with a small optional Cloudflare function for extra live positions.

**Live map:** [Drilling](https://tandarra.github.io/Rigmap/) · [Production](https://tandarra.github.io/Rigmap/production.html) · [Energy](https://tandarra.github.io/Rigmap/energy.html) · Want to add or fix an asset? See [CONTRIBUTING.md](CONTRIBUTING.md) and the [country folders](COUNTRIES.md).

## What's in it

| File | What it is |
|---|---|
| `data/rigs.csv` | **The fleet dataset.** One row per rig. Edit it on GitHub, which shows it as a table. |
| `data/operators.json` | Each drilling contractor's name, brand colour, fleet page, and latest fleet status report link and date. |
| `data/ais.json` | Live AIS positions, written by the AIS workflow. |
| `data/mmsi_cache.json` | MMSI-to-rig matches the AIS workflow has learned. |
| `data/enrich.json` | Photos, spec-sheet links and logos, written by the enrich workflow. |
| `functions/api/positions.js` | Optional paid or free AIS provider slot (Cloudflare Pages Function). |
| `scripts/` | Data scripts: `seed_rigs.py` (initial dataset), `ais_norway.py`, `enrich.py`. |

Coverage at launch: 208 rigs from Transocean, Valaris (including ARO Drilling), Noble, Seadrill (including Sonadrill), Borr, Shelf Drilling/ADES, Odfjell, Stena and Constellation.

## Where positions come from

When a rig has more than one position, the map uses them in this order:

1. **Live AIS, Norway.** `ais.yml` runs every 6 hours and saves positions for rigs on the Norwegian shelf. It gets the data one of two ways:
   - **BarentsWatch Live AIS API (recommended).** This is free. Register at barentswatch.no and create an API client, then add `BW_CLIENT_ID` and `BW_CLIENT_SECRET` as GitHub repo secrets (Settings → Secrets and variables → Actions). It carries the same Kystverket data over HTTPS.
   - **Fallback: Kystverket's open TCP stream** (`153.44.253.27:5631`). It needs no account, but it timed out from GitHub's runners. To use it, run `scripts/ais_norway.py` from a non-cloud machine, such as a homelab cron job that commits `data/ais.json`.

   Either way, the script learns each rig's MMSI from its broadcast name.
2. **Optional provider** (`/api/positions`). Add one of these as a secret in Cloudflare Pages:
   - `VESSELFINDER_KEY`: paid; terrestrial and satellite AIS, so it reaches rigs worldwide.
   - `AISHUB_USER`: free if you feed AISHub from your own receiver.

   Results are cached for 6 hours. The provider can only look up rigs that have an `imo` or `mmsi`, either in `rigs.csv` or learned in `mmsi_cache.json`. Fill those in as you find them.
3. **Approximate.** If there's no AIS fix, the rig is placed at the region named in the contractor's fleet status report, with a small offset so markers don't stack. These rigs are labelled **APPROX** on the map.

Every rig also links to MarineTraffic and VesselFinder for its current position.

## Deploying on Cloudflare Pages

1. In the Cloudflare dashboard, go to **Workers & Pages → Create → Pages → Connect to Git** and pick `tandarra/rigmap`.
2. Set the framework preset to **None**, leave the build command empty, and set the output directory to `/`.
3. Optional: add a custom domain, such as `rigmap.tandarra.net`.
4. Optional: add `VESSELFINDER_KEY` or `AISHUB_USER` under **Settings → Variables and Secrets**.

Each workflow commit to `data/` triggers a redeploy automatically.

## Updating the fleet data

Fleet status reports come out quarterly. Edit the affected rows in `data/rigs.csv`, and update `fsr_url`/`fsr_date` in `operators.json`.

Status values are `operating`, `contracted` (contract starts in the future), `available`, `stacked`, `sold` and `unknown`.

To set a value by hand, fill these optional columns:

- `spec_url`, `image`: a spec sheet or photo of your choice.
- `imo`, `mmsi`: AIS identifiers.
- `tour_url`: a virtual tour link. rig-tours.com currently hosts one generic jackup walkthrough, so every jackup links to it.

## Caveats

- Contract and dayrate information comes from the contractors' public fleet status reports. Each operator's report date is shown in the app.
- Shelf Drilling's latest standalone report is from August 2025, before ADES acquired it. Those rows are marked **Unverified**.
- Transocean and Valaris are combining. The legacy Valaris fleet status report is now hosted on deepwater.com.
- Photos come from operator websites, through the `og:image` tag on each rig's spec page, or from Wikimedia Commons with the author and licence shown.
- This project is not affiliated with any operator.

## Live grid (Energy tab)

`grid.yml` runs `scripts/fetch_grid.py` about every 15 minutes. It writes `data/grid_live.json` (latest load, generation, fuel mix and net imports per grid) and `data/grid_history.json` (the last 24 hours at 15-minute steps, for the sparklines). Each grid carries its own source, licence and timestamp. If a source fails, the last good reading is kept and marked stale.

Free, no-key sources: Energy-Charts / Fraunhofer ISE (most of Europe), Elexon (Great Britain), AEMO NEMWeb (eastern Australia), AEMO WA (WEM), CAISO, ERCOT, NYISO, MISO, IESO (Ontario), AESO (Alberta), Hydro-Québec, ONS (Brazil), Energinet (Denmark) and Taipower (Taiwan).

Optional free keys add more grids. Add them as repo secrets (Settings → Secrets and variables → Actions):

- `EIA_API_KEY`: register at https://www.eia.gov/opendata/register.php. Adds the US Lower 48 total plus PJM, SPP, ISO-NE, Southern, TVA, BPA and FPL.
- `EMI_API_KEY`: sign up at https://emi.developer.azure-api.net/ and subscribe to the real-time dispatch API. Adds New Zealand.

## Country working folders (production & LNG)

Production assets live in **one folder per country** — [`data/countries/<country>/`](data/countries/) — with
`facilities.csv`, `projects.json`, `pipelines.geojson`, `country.json` (official data sources) and a README checklist.
78 folders exist, including empty ones to build out. Every asset has a status: operating, construction, planned,
decommissioning or decommissioned.

- `scripts/build_data.py` validates all folders and merges them into `data/facilities.csv`, `projects.json` and
  `pipelines.geojson` (what the map reads), and regenerates [`COUNTRIES.md`](COUNTRIES.md) and each country README's table.
  It runs automatically on every push and checks every pull request (`.github/workflows/build-data.yml`).
- Anyone can add or correct assets: see [`CONTRIBUTING.md`](CONTRIBUTING.md). Edit the country folders, not the merged files.
- `scripts/add_assets.py` appends several curated assets at once.

## Worldwide open-data platforms

`scripts/fetch_platforms.py` (weekly, `.github/workflows/platforms.yml`) builds `data/platforms_open.json` — every offshore
platform from the Norwegian Offshore Directorate (fixed facilities), BOEM/BSEE (installed US federal structures) and
OpenStreetMap, de-duplicated. Shown on the production map as the **All platforms (open data)** layer, each point linked to its
source, ready to be promoted into a country folder.
