# Contributing

RigMap aims to be the most complete free, open catalogue of the world's offshore and LNG assets. Every country has its own
working folder in [`data/countries/`](data/countries/), and anyone can add or correct entries.

## Quick start (no coding)

1. Open a country folder on GitHub, e.g. [`data/countries/australia/`](data/countries/australia/).
2. Open `facilities.csv` and tap the ✏️ pencil to edit. GitHub forks the repo for you if needed.
3. Add a row, or fix one, **with a source link** in the `sources` column.
4. Choose **Propose changes**, then **Create pull request**. An automatic check confirms the row is valid.

When the pull request is merged, the maps and [COUNTRIES.md](COUNTRIES.md) rebuild automatically.

## facilities.csv

| Column | Required | What goes in it |
|---|---|---|
| `id` | yes | Unique lower-case slug, e.g. `ichthys-venturer` (letters, digits, hyphens) |
| `name` | yes | Common name, e.g. `Ichthys Venturer` |
| `type` | yes | One of `fpso`, `fso`, `flng`, `fsru`, `cpf` (central processing semi), `semi` (production semi), `tlp`, `spar`, `platform` (fixed), `lng_plant`, `gas_plant`, `cpp` (compressor or central processing plant), `terminal`, `hub`, `petrochem` (methanol, fertiliser, refinery), `storage` (underground gas storage) |
| `status` | yes | One of `producing` (operating), `construction`, `planned`, `decommissioning`, `decommissioned`, `idle` (mothballed or suspended), `unknown` |
| `project` | | A project `id` from the same folder's `projects.json` |
| `operator`, `owner` | | Current operator; owner or builder (e.g. the FPSO contractor) |
| `field` | | Field or site name |
| `country` | | Leave blank to use the folder's country |
| `lat`, `lon` | yes | Decimal degrees (WGS84) |
| `pos_source` | | `approx` (field or site location), `surveyed` (published coordinates) or `ais` |
| `start_year` | | First production / start-up year |
| `water_depth_m` | | Water depth in metres |
| `capacity` | | Free text, e.g. `9.3 Mtpa LNG` or `180,000 bbl/d` |
| `notes` | | Short, factual |
| `sources` | strongly encouraged | One or more URLs separated by spaces: operator pages, regulators, reputable trade press |
| `url` | | Operator's page for the asset |
| `imo`, `mmsi` | | AIS identifiers for floating units (makes live tracking exact) |

An asset counts as **documented** once it has an operator, a start-up date (or is under construction or planned), a capacity, depth
or description, a source and a known status. COUNTRIES.md tracks the documented share per country.

## projects.json

A project card ties facilities and pipelines together. Fields: `id`, `name`, `country`, `kind`, `operator`, `partners`, `capex`,
`epc` (list of who built what), `fid`, `construction_start`, `first_production`, `first_export`, `capacity`, `description`, `links`
(list of `{label, url}`), `sources` (list of URLs), `color`. See [`australia/projects.json`](data/countries/australia/projects.json) for full examples (Ichthys, QCLNG, GLNG, APLNG).

## pipelines.geojson

GeoJSON `LineString` features with properties: `id`, `name`, `project`, `product` (`gas`, `oil` or `condensate`), `length_km`,
`diameter`, `operator`, `builder`, `note` and `schematic`. Use `"schematic": true` unless you are tracing a published alignment.

## Rules

- **Public sources only.** No confidential or commercially sensitive information.
- **Every fact should be checkable.** Put a link in `sources`, or in `projects.json` → `sources`.
- **Keep statuses current.** Start-ups, FIDs, cessation of production and removals all count.
- Run `python scripts/build_data.py --check` locally to validate before opening a pull request (optional; the PR check runs it too).

## Data licence

Data in `data/countries/` is released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). By contributing you agree
your additions are released under the same licence. The open-data platform layer keeps its sources' licences (OpenStreetMap ODbL,
Sodir NLOD, BOEM public domain) and is credited on the map.

## Companies and logos (production map)

`data/companies.json` groups facilities by company for the production map's **Company** filter and shows each company's logo.
A facility joins a company when its `operator` starts with one of the company's `aliases` (brackets ignored, and only the part
before ` / ` counts — so `Shell (QGC)` → Shell, `Esso / Woodside` → ExxonMobil). Set `domain` to the company's website so its
logo appears; companies not listed still get a filter button with their initials.
