Global Energy Monitor oil & gas trackers (CC BY 4.0, https://globalenergymonitor.org): extraction (fields/projects with coordinates and outlines, Mar 2026), LNG terminals (Oct 2026), gas pipelines (Oct 2026), oil/NGL pipelines (Jun 2026). Pipeline route geometry is in GEM's zip downloads (too big for the Drive connector).

**How they are used** (`scripts/fetch_gem_oilgas.py`, run by the "Gas plants, LNG terminals & GEM fields" workflow whenever these files change):

- `data/gem_lng.json` — every LNG terminal as a facility on the Production map: export terminals as LNG plants / FLNG, import terminals as regas terminals / FSRUs, trains rolled up to one point per terminal per status. Terminals that match a hand-curated row in `data/countries/` are not drawn again; the curated row gains GEM's unit list, capacity and wiki link instead. Cancelled / shelved projects are hidden until the "Cancelled / shelved" status filter is switched on.
- `data/gem_fields.json` + `data/gem_field_outlines.json` — GOGET field points and simplified outlines, the "Oil & gas fields (Global Energy Monitor)" layer on the Production and Drilling maps.

Attribution on the maps: "Global Energy Monitor (CC BY 4.0)". Pipelines are not used yet (no route geometry in these files).
