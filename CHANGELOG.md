# Changelog

## v0.1 — 2026-12-07
First saved version.

- **Drilling map** (`index.html`): 294 rigs — 208 from contractors' fleet status reports plus 86 from additional fleets (toggle under *Data coverage*). Filter by company, rig type, country and status; search; rig cards with client, contract, dayrate, specs and links.
- **Production & LNG map** (`production.html`): 166 facilities (FPSO, FLNG, FSRU, platforms, TLPs, spars, LNG/gas plants, CSG compressor stations), 9 project cards (Ichthys, QCLNG, GLNG, APLNG, Māui, Maari, NWS, Pluto/Scarborough, Darwin/Barossa) with capex, FID, contractors and sources, 17 schematic pipelines, and a Queensland CSG wells layer.
- **AIS** (`scripts/ais_norway.py`): BarentsWatch / Kystverket positions plus inference of tankers alongside facilities (loading or discharging), with verification links.
- **Weather**: live Open-Meteo weather and sea state on both maps.
- **Workflows**: AIS every 6 hours, photo/spec-link enrichment weekly, QLD CSG wells monthly.
