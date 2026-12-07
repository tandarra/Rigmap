"""Seed the production/LNG layer: data/facilities.csv, data/projects.json,
data/pipelines.geojson.

Positions are APPROXIMATE (field / site location to roughly 5-30 km) unless
pos_source says otherwise. Pipeline routes are SCHEMATIC (a few waypoints),
with lengths/diameters from public sources where given.
Project figures (capex, FID, contractors, dates) cite sources in projects.json.
After seeding, edit the generated files directly.
"""
import csv, json, re, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

# --------------------------------------------------------------------------
# PROJECTS
# --------------------------------------------------------------------------
PROJECTS = [
 {"id": "ichthys", "name": "Ichthys LNG", "country": "Australia", "kind": "Offshore gas-condensate → onshore LNG",
  "operator": "INPEX", "partners": "INPEX (operator, ~66%), TotalEnergies (26%), CPC, Tokyo Gas, Osaka Gas, Kansai Electric, JERA, Toho Gas",
  "capex": "US$34B at FID → US$37B (2017) → ~US$45B total (INPEX, Dec 2018)",
  "epc": ["JKC joint venture (JGC, KBR, Chiyoda) — onshore LNG plant EPC, ~US$15B (Feb 2012)",
          "Samsung Heavy Industries — Ichthys Explorer CPF (Geoje)",
          "DSME — Ichthys Venturer FPSO (Okpo)",
          "Saipem — 890 km gas export pipeline EPCI, ~US$1.8B",
          "GE Oil & Gas — onshore turbines and compressors"],
  "fid": "13 Jan 2012", "construction_start": "May 2012 (groundbreaking, Bladin Point)",
  "first_production": "30 Jul 2018 (first gas)", "first_export": "1 Oct 2018 condensate; 22 Oct 2018 first LNG cargo (to Naoetsu, Japan)",
  "capacity": "8.9–9.3 Mtpa LNG, ~1.6 Mtpa LPG, ~100,000 bbl/d condensate (2 trains)",
  "description": "Gas from the Browse Basin is processed on the Ichthys Explorer semi-submersible CPF (world's largest semi-sub, ~120,000 t). Liquids go 3.5 km to the Ichthys Venturer FPSO for condensate export by tanker; gas travels 890 km by subsea pipeline to the Ichthys LNG plant at Bladin Point, Darwin.",
  "links": [{"label": "INPEX — Ichthys LNG", "url": "https://www.inpex.com.au/projects/ichthys-lng/"},
            {"label": "INPEX — project timeline", "url": "https://www.inpex.com/english/ichthys/schedule.html"},
            {"label": "Wikipedia", "url": "https://en.wikipedia.org/wiki/Ichthys_gas_field"}],
  "color": "#e85d75"},
 {"id": "qclng", "name": "Queensland Curtis LNG (QCLNG)", "country": "Australia", "kind": "Coal seam gas → LNG",
  "operator": "Shell (QGC)", "partners": "Shell/QGC; at FID BG Group with CNOOC and Tokyo Gas (BG later acquired by Shell, 2016)",
  "capex": "Phase 1 budgeted ~US$20.4B", "epc": ["Bechtel — LNG plant EPC (awarded Feb 2010)",
          "McConnell Dowell / CCC JV — Gas Collection Header (197 km, 42\") and Export Pipeline (334 km, 42\")"],
  "fid": "31 Oct 2010", "construction_start": "2010–2011", "first_production": "Dec 2014 (Train 1 — world-first LNG from coal seam gas)",
  "first_export": "Late Dec 2014 (T1); Jul 2015 (T2)", "capacity": "2 trains (~8.5 Mtpa nameplate)",
  "description": "Surat Basin CSG is gathered via central processing plants (Woleebee Creek, Kenya, RubyJo, Jordan and others) into a ~540 km 42-inch pipeline system to Gladstone and across The Narrows to Curtis Island. The export pipeline was sold to APA Group in 2014.",
  "links": [{"label": "Bechtel — Curtis Island LNG", "url": "https://www.bechtel.com/projects/curtis-island-lng/"},
            {"label": "Shell Australia — QGC", "url": "https://www.shell.com.au/about-us/projects-and-locations/qgc.html"}],
  "color": "#f4b740"},
 {"id": "glng", "name": "Gladstone LNG (GLNG)", "country": "Australia", "kind": "Coal seam gas → LNG",
  "operator": "Santos", "partners": "Santos (30%), Petronas (27.5%), TotalEnergies (27.5%), KOGAS (15%)",
  "capex": "~US$16B at FID; later reported ~US$18.5B", "epc": ["Bechtel — LNG plant EPC (2 trains, modular)"],
  "fid": "Jan 2011", "construction_start": "2011", "first_production": "Sep 2015 (Train 1 LNG)",
  "first_export": "Oct 2015 (T1 first cargo); May 2016 (T2)", "capacity": "7.8 Mtpa (2 trains)",
  "description": "CSG from Santos' Fairview, Roma, Arcadia and Scotia fields in the Bowen and Surat basins flows 420 km from Fairview to the LNG plant on Curtis Island.",
  "links": [{"label": "Santos — GLNG", "url": "https://www.santos.com/"}, {"label": "Bechtel — Curtis Island LNG", "url": "https://www.bechtel.com/projects/curtis-island-lng/"}],
  "color": "#43c59e"},
 {"id": "aplng", "name": "Australia Pacific LNG (APLNG)", "country": "Australia", "kind": "Coal seam gas → LNG",
  "operator": "ConocoPhillips (LNG plant); Origin Energy (upstream)", "partners": "ConocoPhillips (47.5%), Origin Energy (27.5%), Sinopec (25%) — ConocoPhillips bought 10% from Origin in 2022",
  "capex": "Phase 1 US$14B; full 2-train project ~US$20B at FID (later higher)",
  "epc": ["Bechtel — LNG plant EPC (2 trains)",
          "McConnell Dowell / CCC JV — Condabri Lateral (56 km, 36\") and Export Pipeline (357 km, 42\")"],
  "fid": "Jul 2011", "construction_start": "2012", "first_production": "Dec 2015 (first LNG)",
  "first_export": "Jan 2016 (T1); Oct 2016 (T2 — completed Bechtel's Curtis Island program)", "capacity": "9 Mtpa (2 × 4.5 Mtpa)",
  "description": "Origin's CSG fields (Condabri, Talinga/Orana, Combabula, Reedy Creek, Spring Gully and others) feed the ~530 km APLNG Mainline to Laird Point on Curtis Island. Bechtel built all six Curtis Island trains; peak workforce ~30,000 people.",
  "links": [{"label": "APLNG", "url": "https://www.aplng.com.au/"}, {"label": "Bechtel — Curtis Island completion", "url": "https://www.bechtel.com/press-releases/bechtel-delivers-largest-greenfield-program-in-its-118-year-history/"}],
  "color": "#7aa7ff"},
 {"id": "maui", "name": "Māui gas field", "country": "New Zealand", "kind": "Offshore gas-condensate",
  "operator": "OMV New Zealand", "partners": "OMV (100%) — OMV's NZ assets offered for sale",
  "capex": "", "epc": [], "fid": "", "construction_start": "1970s", "first_production": "1979 (Māui A full production)",
  "first_export": "", "capacity": "",
  "description": "NZ's largest gas field, ~35 km off South Taranaki. Gas is gathered via the Māui A and Māui B platforms and processed at the Māui Production Station, Oaonui. OMV has told government production is expected to end at the end of 2026.",
  "links": [{"label": "OMV in New Zealand", "url": "https://www.omv.com/en/omv-in-new-zealand"}], "color": "#c084fc"},
 {"id": "maari", "name": "Maari oil field", "country": "New Zealand", "kind": "Offshore oil", "operator": "OMV New Zealand",
  "partners": "OMV (69%) and partners", "capex": "", "epc": [], "fid": "", "construction_start": "", "first_production": "2009",
  "first_export": "", "capacity": "", "description": "NZ's largest producing oil field, 80 km off South Taranaki: Tiro Tiro Moana wellhead platform with the Raroa FPSO.",
  "links": [{"label": "OMV in New Zealand", "url": "https://www.omv.com/en/omv-in-new-zealand"}], "color": "#c084fc"},
 {"id": "nws", "name": "North West Shelf", "country": "Australia", "kind": "Offshore gas → onshore LNG", "operator": "Woodside",
  "partners": "Woodside and partners", "capex": "", "epc": [], "fid": "", "construction_start": "", "first_production": "1984 (domestic gas); 1989 (LNG)",
  "first_export": "1989", "capacity": "Karratha Gas Plant", "description": "Offshore platforms (North Rankin, Goodwyn A, Angel) feed the Karratha Gas Plant on the Burrup Peninsula via subsea trunklines.",
  "links": [{"label": "Woodside — North West Shelf", "url": "https://www.woodside.com/what-we-do/operations/north-west-shelf"}], "color": "#38bdf8"},
 {"id": "pluto", "name": "Pluto LNG / Scarborough", "country": "Australia", "kind": "Offshore gas → onshore LNG", "operator": "Woodside",
  "partners": "Woodside and partners", "capex": "", "epc": [], "fid": "", "construction_start": "", "first_production": "2012 (Pluto LNG)",
  "first_export": "2012", "capacity": "", "description": "Pluto A platform feeds Pluto LNG on the Burrup. The Scarborough floating production unit and ~430 km export pipeline add gas to Pluto Train 1/2.",
  "links": [{"label": "Woodside — Pluto LNG", "url": "https://www.woodside.com/what-we-do/operations/pluto-lng"}], "color": "#0ea5e9"},
 {"id": "darwin", "name": "Darwin LNG / Barossa", "country": "Australia", "kind": "Offshore gas → onshore LNG", "operator": "Santos",
  "partners": "Santos and partners", "capex": "", "epc": [], "fid": "", "construction_start": "", "first_production": "2006 (Darwin LNG, from Bayu-Undan)",
  "first_export": "2006", "capacity": "", "description": "Darwin LNG at Wickham Point was fed by Bayu-Undan (Timor-Leste); backfill comes from the Barossa field via the BW Opal FPSO.",
  "links": [{"label": "Santos", "url": "https://www.santos.com/"}], "color": "#22c55e"},
]


# Sources used for project figures (shown in the app for verification)
SOURCES = {
 "ichthys": ["https://www.inpex.com/english/ichthys/schedule.html", "https://www.offshore-energy.biz/australia-inpex-total-make-ichthys-lng-fid/",
             "https://www.lngindustry.com/liquefaction/15022012/jkc_jv_sign_ichthys_contract/", "https://www.gem.wiki/Ichthys_FLNG_Terminal",
             "https://www.nsenergybusiness.com/projects/ichthys-lng-project/", "https://en.wikipedia.org/wiki/Ichthys_gas_field",
             "https://www.offshore-mag.com/field-development/article/16801401/ichthys-central-processing-facility-arrives-in-australia"],
 "qclng": ["https://www.engineeringnews.co.za/article/queensland-curtis-liquefied-natural-gas-project-australia-2015-07-17",
           "https://www.bechtel.com/press-releases/bechtel-delivers-largest-greenfield-program-in-its-118-year-history/",
           "https://connectsci.au/ep/article/54/2/488/184655/Construction-of-major-LNG-pipelines-in-Queensland",
           "https://www.aer.gov.au/system/files/QCG%20Mud%20Map%20of%20Key%20Pipelines%20-%20EO6.pdf"],
 "glng": ["https://connectsci.au/view-large/8771615", "https://www.bechtel.com/press-releases/bechtel-produces-liquefied-natural-gas-from-glng-train-2/",
          "https://www.aemc.gov.au/sites/default/files/content/ab0b6143-bb8f-4f12-bd92-33842f1680a4/Pipeline-description.doc"],
 "aplng": ["https://www.ogj.com/pipelines-transportation/lng/article/17266380/conocophillips-origin-energy-fid-on-csg-lng-project",
           "https://www.offshore-technology.com/projects/australia-pacific-lng/", "https://www.aemc.gov.au/energy-system/gas/gas-pipeline-register/qld-aplng-mainline",
           "https://aemc.gov.au/sites/default/files/2024-05/APLNG%20Pipeline%20Network%20Map%20%282024%29.pdf",
           "https://connectsci.au/ep/article/54/2/488/184655/Construction-of-major-LNG-pipelines-in-Queensland"],
 "maui": ["https://www.omv.com/en/omv-in-new-zealand", "https://newswire.co.nz/2026/04/maui-gas-field-to-wind-up-production-at-the-end-of-2026-a-year-earlier-than-the-government-had-forecast/"],
 "maari": ["https://www.omv.com/en/omv-in-new-zealand"],
}
for _p in PROJECTS:
    _p["sources"] = SOURCES.get(_p["id"], [])

# --------------------------------------------------------------------------
# FACILITIES — name, type, project, operator, owner/contractor, field, country,
# lat, lon, status, start_year, water_depth_m, capacity, notes
# types: fpso fso flng fsru cpf platform tlp spar semi lng_plant gas_plant
#        cpp(compressor/central processing) terminal hub field
# --------------------------------------------------------------------------
F = []
def f(name, typ, project, operator, owner, field, country, lat, lon, status="producing", start="", wd="", cap="", notes="", pos="approx", url=""):
    F.append(dict(id=slug(name), name=name, type=typ, project=project, operator=operator, owner=owner, field=field,
                  country=country, lat=lat, lon=lon, pos_source=pos, status=status, start_year=start, water_depth_m=wd,
                  capacity=cap, notes=notes, url=url, imo="", mmsi=""))

# Ichthys
f("Ichthys Explorer", "cpf", "ichthys", "INPEX", "Built by Samsung Heavy Industries", "Ichthys", "Australia", -13.95, 123.30, start="2018", wd="250",
  cap="Central processing facility — world's largest semi-submersible (~120,000 t; topsides ~130 × 120 m)", notes="Moored ~220 km offshore Kimberley for 40 years; 130 km subsea flowline network")
f("Ichthys Venturer", "fpso", "ichthys", "INPEX", "Built by DSME", "Ichthys", "Australia", -13.975, 123.325, start="2018", wd="250",
  cap="336 m × 59 m; ~1.12 MMbbl condensate storage", notes="Turret-moored ~3.5 km from Ichthys Explorer; processes and exports condensate")
f("Ichthys LNG plant", "lng_plant", "ichthys", "INPEX", "JKC (JGC, KBR, Chiyoda)", "", "Australia", -12.53, 130.88, start="2018",
  cap="2 trains, 8.9–9.3 Mtpa LNG; LPG and condensate", notes="Bladin Point, Darwin; land set aside for up to four more trains")
f("Prelude FLNG", "flng", "", "Shell", "Built by Samsung Heavy Industries", "Prelude", "Australia", -13.82, 123.12, start="2019", wd="250",
  cap="~3.6 Mtpa LNG; 488 m long — largest floating facility ever built", notes="Browse Basin, near Ichthys")
# NWS / Pluto / Scarborough
f("North Rankin Complex", "platform", "nws", "Woodside", "", "North Rankin", "Australia", -19.59, 116.13, start="1984", wd="125")
f("Goodwyn A", "platform", "nws", "Woodside", "", "Goodwyn", "Australia", -19.68, 115.93, start="1995", wd="131")
f("Angel", "platform", "nws", "Woodside", "", "Angel", "Australia", -19.50, 116.60, start="2008", wd="80")
f("Karratha Gas Plant", "lng_plant", "nws", "Woodside", "", "", "Australia", -20.60, 116.78, start="1984", cap="LNG + domestic gas, Burrup Peninsula")
f("Pluto A", "platform", "pluto", "Woodside", "", "Pluto", "Australia", -19.94, 115.10, start="2012", wd="85")
f("Pluto LNG", "lng_plant", "pluto", "Woodside", "", "", "Australia", -20.63, 116.76, start="2012", cap="Burrup Peninsula")
f("Scarborough FPU", "semi", "pluto", "Woodside", "", "Scarborough", "Australia", -19.90, 113.25, status="construction", wd="900", notes="Floating production unit ~375 km offshore; start-up targeted 2026")
# Other WA / NT
f("Wheatstone platform", "platform", "", "Chevron", "", "Wheatstone", "Australia", -20.35, 114.95, start="2017", wd="70")
f("Wheatstone LNG", "lng_plant", "", "Chevron", "", "", "Australia", -21.68, 114.97, start="2017", cap="2 trains, 8.9 Mtpa", notes="Ashburton North, near Onslow")
f("Gorgon LNG (Barrow Island)", "lng_plant", "", "Chevron", "", "Gorgon / Jansz-Io", "Australia", -20.79, 115.45, start="2016", cap="3 trains, 15.6 Mtpa", notes="Fed by subsea Gorgon and Jansz-Io fields")
f("Ngujima-Yin", "fpso", "", "Woodside", "", "Vincent / Greater Enfield", "Australia", -21.47, 114.07, start="2008", wd="350")
f("Pyrenees Venture", "fpso", "", "Woodside", "BHP (built)", "Pyrenees", "Australia", -21.53, 113.97, start="2010", wd="200")
f("Okha", "fpso", "", "Woodside", "", "Cossack/Wanaea", "Australia", -19.60, 116.45, status="unknown", start="2011")
f("Montara Venture", "fpso", "", "Jadestone Energy", "", "Montara", "Australia", -12.68, 124.53, start="2013", wd="77")
f("BW Opal", "fpso", "darwin", "Santos", "BW Offshore", "Barossa", "Australia", -10.05, 129.70, start="2025", wd="250", notes="Gas FPSO for Barossa; backfill for Darwin LNG")
f("Bayu-Undan", "platform", "darwin", "Santos", "", "Bayu-Undan", "Timor-Leste", -11.29, 124.90, status="unknown", start="2004", wd="80")
f("Darwin LNG", "lng_plant", "darwin", "Santos", "", "", "Australia", -12.51, 130.83, start="2006", notes="Wickham Point")
f("Longford Gas Plants", "gas_plant", "", "Esso / Woodside", "", "Gippsland Basin", "Australia", -38.20, 147.10, start="1969")
f("Port Kembla FSRU (Höegh Galleon)", "fsru", "", "Australian Industrial Energy", "Höegh LNG", "", "Australia", -34.46, 150.90, status="unknown", start="2025")
# Queensland CSG → Curtis Island
f("QCLNG plant", "lng_plant", "qclng", "Shell (QGC)", "Bechtel", "", "Australia", -23.795, 151.15, start="2014", cap="2 trains", notes="Curtis Island")
f("GLNG plant", "lng_plant", "glng", "Santos", "Bechtel", "", "Australia", -23.81, 151.17, start="2015", cap="2 trains, 7.8 Mtpa", notes="Curtis Island")
f("APLNG plant", "lng_plant", "aplng", "ConocoPhillips", "Bechtel", "", "Australia", -23.765, 151.125, start="2016", cap="2 × 4.5 Mtpa", notes="Laird Point, Curtis Island")
for nm, lat, lon in [("Woleebee Creek CPP", -26.33, 149.98), ("Kenya CPP", -26.95, 150.42), ("RubyJo CPP", -26.75, 150.38), ("Jordan CPP", -27.05, 150.62), ("Windibri CPP", -27.15, 150.50)]:
    f(nm, "cpp", "qclng", "Shell (QGC)", "", "Surat Basin", "Australia", lat, lon, notes="Central processing plant (compression) — approximate site")
for nm, lat, lon in [("Condabri GPF", -26.95, 150.00), ("Talinga GPF", -26.86, 150.33), ("Orana GPF", -26.80, 150.42), ("Combabula GPF", -26.40, 149.40),
                     ("Reedy Creek GPF", -26.28, 149.48), ("Spring Gully GPF", -25.97, 148.80), ("Eurombah Creek GPF", -26.18, 149.10)]:
    f(nm, "cpp", "aplng", "Origin Energy", "", "Surat / Bowen Basin", "Australia", lat, lon, notes="Gas processing facility (compression) — approximate site")
for nm, lat, lon in [("Fairview GPF", -25.65, 148.78), ("Roma GPF", -26.55, 148.80), ("Arcadia GPF", -25.25, 148.55), ("Scotia GPF", -25.95, 149.95)]:
    f(nm, "cpp", "glng", "Santos", "", "Bowen / Surat Basin", "Australia", lat, lon, notes="Gas processing facility (compression) — approximate site")
f("Wallumbilla Gas Hub", "hub", "", "", "", "", "Australia", -26.58, 149.18, notes="East-coast gas trading hub; interconnects QCLNG, APLNG and GLNG systems")
# New Zealand
f("Māui A", "platform", "maui", "OMV New Zealand", "", "Māui", "New Zealand", -39.555, 173.43, start="1979", wd="110", notes="Gas and condensate first separated on Māui A; production expected to end late 2026")
f("Māui B", "platform", "maui", "OMV New Zealand", "", "Māui", "New Zealand", -39.66, 173.34, start="1993", wd="110")
f("Māui Production Station", "gas_plant", "maui", "OMV New Zealand", "", "", "New Zealand", -39.40, 173.80, start="1979", notes="Oaonui, Taranaki; two 35 km pipelines from Māui A")
f("Raroa", "fpso", "maari", "OMV New Zealand", "", "Maari", "New Zealand", -39.975, 173.30, start="2009", wd="100")
f("Tiro Tiro Moana", "platform", "maari", "OMV New Zealand", "", "Maari", "New Zealand", -39.97, 173.29, start="2009", wd="100", notes="Wellhead platform")
f("Pohokura platform", "platform", "", "OMV New Zealand", "", "Pohokura", "New Zealand", -38.90, 174.07, start="2006", notes="Gas field meeting a large share of NZ demand; OMV 74%")
f("Kupe platform", "platform", "", "Beach Energy", "", "Kupe", "New Zealand", -39.85, 174.13, start="2009")
f("Kupe Production Station", "gas_plant", "", "Beach Energy", "", "", "New Zealand", -39.60, 174.27, start="2009")

# World (approximate field positions) ----------------------------------------
W = [
 # name, type, operator, owner, field, country, lat, lon, start, notes
 ("Liza Destiny", "fpso", "ExxonMobil", "SBM Offshore", "Liza", "Guyana", 7.95, -57.10, "2019", ""),
 ("Liza Unity", "fpso", "ExxonMobil", "SBM Offshore", "Liza", "Guyana", 8.05, -57.00, "2022", ""),
 ("Prosperity", "fpso", "ExxonMobil", "SBM Offshore", "Payara", "Guyana", 8.10, -56.85, "2023", ""),
 ("ONE GUYANA", "fpso", "ExxonMobil", "SBM Offshore", "Yellowtail", "Guyana", 8.20, -57.20, "2025", "First oil 8–9 Aug 2025; 2 MMbbl storage"),
 ("Errea Wittu", "fpso", "ExxonMobil", "MODEC", "Uaru", "Guyana", 8.25, -57.35, "2026", "Arrived offshore Guyana preparing for first oil"),
 ("P-78", "fpso", "Petrobras", "Seatrium", "Búzios", "Brazil", -24.75, -42.30, "2025", "First oil 31 Dec 2025"),
 ("P-74", "fpso", "Petrobras", "", "Búzios", "Brazil", -24.70, -42.40, "2018", ""),
 ("P-75", "fpso", "Petrobras", "", "Búzios", "Brazil", -24.80, -42.45, "2018", ""),
 ("P-76", "fpso", "Petrobras", "", "Búzios", "Brazil", -24.65, -42.35, "2019", ""),
 ("P-77", "fpso", "Petrobras", "", "Búzios", "Brazil", -24.85, -42.25, "2019", ""),
 ("Almirante Barroso", "fpso", "Petrobras", "MODEC", "Búzios", "Brazil", -24.60, -42.50, "2023", ""),
 ("Almirante Tamandaré", "fpso", "Petrobras", "SBM Offshore", "Búzios", "Brazil", -24.90, -42.40, "2025", "On hire 16 Feb 2025"),
 ("Guanabara", "fpso", "Petrobras", "MODEC", "Mero", "Brazil", -24.30, -43.00, "2022", ""),
 ("Sepetiba", "fpso", "Petrobras", "SBM Offshore", "Mero", "Brazil", -24.35, -43.10, "2023", ""),
 ("Marechal Duque de Caxias", "fpso", "Petrobras", "MISC", "Mero", "Brazil", -24.25, -43.15, "2024", ""),
 ("Alexandre de Gusmão", "fpso", "Petrobras", "SBM Offshore", "Mero", "Brazil", -24.40, -43.05, "2025", "On hire 24 May 2025"),
 ("Cidade de Angra dos Reis", "fpso", "Petrobras", "MODEC", "Tupi", "Brazil", -25.40, -42.90, "2010", "Tupi pilot"),
 ("P-66", "fpso", "Petrobras", "", "Tupi", "Brazil", -25.50, -42.75, "2017", ""),
 ("P-67", "fpso", "Petrobras", "", "Tupi", "Brazil", -25.55, -42.85, "2019", ""),
 ("Bacalhau", "fpso", "Equinor", "MODEC", "Bacalhau", "Brazil", -24.50, -44.30, "2025", ""),
 ("Peregrino A", "platform", "Equinor", "", "Peregrino", "Brazil", -23.40, -41.30, "2011", ""),
 ("Mars TLP", "tlp", "Shell", "", "Mars", "United States", 28.17, -89.22, "1996", ""),
 ("Olympus TLP", "tlp", "Shell", "", "Mars B", "United States", 28.16, -89.24, "2014", ""),
 ("Ursa TLP", "tlp", "Shell", "", "Ursa", "United States", 28.15, -89.10, "1999", ""),
 ("Appomattox", "semi", "Shell", "", "Appomattox", "United States", 28.57, -87.93, "2019", ""),
 ("Vito", "semi", "Shell", "", "Vito", "United States", 27.95, -89.60, "2023", ""),
 ("Whale", "semi", "Shell", "", "Whale", "United States", 26.95, -94.85, "2024", ""),
 ("Perdido", "spar", "Shell", "", "Perdido", "United States", 26.13, -94.90, "2010", "Deepest spar"),
 ("Thunder Horse PDQ", "semi", "bp", "", "Thunder Horse", "United States", 28.19, -88.50, "2008", ""),
 ("Atlantis PQ", "semi", "bp", "", "Atlantis", "United States", 27.20, -90.03, "2007", ""),
 ("Mad Dog spar", "spar", "bp", "", "Mad Dog", "United States", 27.19, -90.27, "2005", ""),
 ("Argos", "semi", "bp", "", "Mad Dog Phase 2", "United States", 27.23, -90.32, "2023", ""),
 ("Na Kika", "semi", "bp", "", "Na Kika", "United States", 28.52, -88.29, "2003", ""),
 ("Jack/St. Malo", "semi", "Chevron", "", "Jack, St. Malo", "United States", 26.20, -91.20, "2014", ""),
 ("Anchor", "semi", "Chevron", "", "Anchor", "United States", 26.70, -91.60, "2024", "20,000 psi development"),
 ("Tahiti", "spar", "Chevron", "", "Tahiti", "United States", 27.50, -91.00, "2009", ""),
 ("Big Foot", "tlp", "Chevron", "", "Big Foot", "United States", 27.18, -90.98, "2018", ""),
 ("Stampede", "tlp", "Hess", "", "Stampede", "United States", 27.55, -90.60, "2018", ""),
 ("Johan Sverdrup field centre", "platform", "Equinor", "", "Johan Sverdrup", "Norway", 58.85, 2.60, "2019", "Power from shore"),
 ("Troll A", "platform", "Equinor", "", "Troll", "Norway", 60.64, 3.73, "1996", "Tallest structure ever moved"),
 ("Gullfaks A", "platform", "Equinor", "", "Gullfaks", "Norway", 61.18, 2.19, "1986", ""),
 ("Statfjord A", "platform", "Equinor", "", "Statfjord", "Norway", 61.25, 1.85, "1979", ""),
 ("Oseberg A", "platform", "Equinor", "", "Oseberg", "Norway", 60.49, 2.83, "1988", ""),
 ("Snorre A", "tlp", "Equinor", "", "Snorre", "Norway", 61.45, 2.15, "1992", ""),
 ("Heidrun", "tlp", "Equinor", "", "Heidrun", "Norway", 65.33, 7.32, "1995", "Concrete TLP"),
 ("Åsgard A", "fpso", "Equinor", "", "Åsgard", "Norway", 65.07, 6.79, "1999", ""),
 ("Kristin", "semi", "Equinor", "", "Kristin", "Norway", 65.00, 6.55, "2005", ""),
 ("Aasta Hansteen", "spar", "Equinor", "", "Aasta Hansteen", "Norway", 67.07, 6.98, "2018", "Largest spar platform"),
 ("Johan Castberg", "fpso", "Equinor", "", "Johan Castberg", "Norway", 71.60, 20.00, "2025", "Barents Sea"),
 ("Goliat", "fpso", "Vår Energi", "", "Goliat", "Norway", 71.30, 22.30, "2016", "Cylindrical Sevan FPSO, Barents Sea"),
 ("Norne", "fpso", "Equinor", "", "Norne", "Norway", 66.03, 8.08, "1997", ""),
 ("Skarv", "fpso", "Aker BP", "", "Skarv", "Norway", 65.70, 7.65, "2013", ""),
 ("Ekofisk Complex", "platform", "ConocoPhillips", "", "Ekofisk", "Norway", 56.55, 3.21, "1971", ""),
 ("Valhall", "platform", "Aker BP", "", "Valhall", "Norway", 56.28, 3.39, "1982", ""),
 ("Edvard Grieg", "platform", "Aker BP", "", "Edvard Grieg", "Norway", 58.83, 2.25, "2015", ""),
 ("Hammerfest LNG (Melkøya)", "lng_plant", "Equinor", "", "Snøhvit", "Norway", 70.69, 23.60, "2007", "Fed by subsea Snøhvit field via 143 km pipeline"),
 ("Kollsnes gas plant", "gas_plant", "Equinor (Gassco)", "", "Troll", "Norway", 60.55, 4.84, "1996", ""),
 ("Kårstø gas plant", "gas_plant", "Equinor (Gassco)", "", "", "Norway", 59.27, 5.52, "1985", ""),
 ("Nyhamna gas plant", "gas_plant", "Shell (Gassco)", "", "Ormen Lange / Aasta Hansteen", "Norway", 62.85, 6.95, "2007", ""),
 ("Clair Ridge", "platform", "bp", "", "Clair", "United Kingdom", 60.75, -2.50, "2018", "West of Shetland"),
 ("Glen Lyon", "fpso", "bp", "", "Schiehallion", "United Kingdom", 60.36, -4.07, "2017", ""),
 ("Mariner A", "platform", "Equinor", "", "Mariner", "United Kingdom", 59.60, 1.07, "2019", ""),
 ("Forties Alpha", "platform", "Apache", "", "Forties", "United Kingdom", 57.73, 0.97, "1975", ""),
 ("Buzzard", "platform", "CNOOC", "", "Buzzard", "United Kingdom", 57.80, -0.90, "2007", ""),
 ("Culzean", "platform", "TotalEnergies", "", "Culzean", "United Kingdom", 57.20, 1.90, "2019", ""),
 ("Penguins FPSO", "fpso", "Shell", "", "Penguins", "United Kingdom", 61.60, 1.50, "2025", "Sevan-design circular FPSO"),
 ("Sullom Voe Terminal", "terminal", "EnQuest", "", "", "United Kingdom", 60.46, -1.29, "1978", ""),
 ("St Fergus Gas Terminal", "gas_plant", "Various", "", "", "United Kingdom", 57.57, -1.83, "1977", ""),
 ("Hibernia", "platform", "ExxonMobil", "", "Hibernia", "Canada", 46.75, -48.78, "1997", "Gravity-based structure"),
 ("Hebron", "platform", "ExxonMobil", "", "Hebron", "Canada", 46.54, -48.50, "2017", "Gravity-based structure"),
 ("Terra Nova", "fpso", "Suncor", "", "Terra Nova", "Canada", 46.48, -48.48, "2002", ""),
 ("SeaRose", "fpso", "Cenovus", "", "White Rose", "Canada", 46.79, -48.02, "2005", ""),
 ("West White Rose", "platform", "Cenovus", "", "West White Rose", "Canada", 46.85, -48.10, "2026", "Concrete gravity structure; first oil targeted 2026"),
 ("Bonga", "fpso", "Shell", "", "Bonga", "Nigeria", 4.55, 4.60, "2005", ""),
 ("Egina", "fpso", "TotalEnergies", "", "Egina", "Nigeria", 3.65, 5.10, "2018", ""),
 ("Agbami", "fpso", "Chevron", "", "Agbami", "Nigeria", 3.85, 5.00, "2008", ""),
 ("Akpo", "fpso", "TotalEnergies", "", "Akpo", "Nigeria", 3.55, 5.40, "2009", ""),
 ("Nigeria LNG (Bonny)", "lng_plant", "NLNG", "", "", "Nigeria", 4.41, 7.15, "1999", ""),
 ("Pazflor", "fpso", "TotalEnergies", "", "Pazflor", "Angola", -7.45, 12.00, "2011", ""),
 ("CLOV", "fpso", "TotalEnergies", "", "CLOV", "Angola", -7.30, 11.85, "2014", ""),
 ("Dalia", "fpso", "TotalEnergies", "", "Dalia", "Angola", -7.55, 11.80, "2006", ""),
 ("Kaombo Norte", "fpso", "TotalEnergies", "", "Kaombo", "Angola", -8.20, 11.60, "2018", ""),
 ("Kaombo Sul", "fpso", "TotalEnergies", "", "Kaombo", "Angola", -8.35, 11.55, "2019", ""),
 ("Agogo FPSO", "fpso", "Azule Energy", "", "Agogo (Block 15/06)", "Angola", -6.75, 11.50, "2025", "First oil Jul 2025; all-electric topsides"),
 ("Angola LNG", "lng_plant", "Angola LNG", "", "", "Angola", -6.08, 12.33, "2013", "Soyo"),
 ("Kwame Nkrumah", "fpso", "Tullow", "", "Jubilee", "Ghana", 4.60, -2.90, "2010", ""),
 ("John Agyekum Kufuor", "fpso", "Tullow", "", "TEN", "Ghana", 4.55, -3.10, "2016", ""),
 ("John Evans Atta Mills", "fpso", "Eni", "", "OCTP / Sankofa", "Ghana", 4.62, -2.60, "2017", ""),
 ("Baleine FPSO", "fpso", "Eni", "", "Baleine", "Côte d'Ivoire", 4.90, -4.40, "2024", ""),
 ("Léopold Sédar Senghor", "fpso", "Woodside", "MODEC", "Sangomar", "Senegal", 13.95, -17.95, "2024", ""),
 ("Gimi FLNG", "flng", "bp", "Golar LNG", "Greater Tortue Ahmeyim", "Mauritania / Senegal", 16.05, -17.10, "2025", ""),
 ("Hilli Episeyo", "flng", "Perenco", "Golar LNG", "Kribi", "Cameroon", 2.75, 9.70, "2018", "First converted FLNG"),
 ("Tango FLNG", "flng", "Eni", "", "Congo LNG", "Republic of the Congo", -4.95, 11.60, "2023", ""),
 ("Coral Sul FLNG", "flng", "Eni", "", "Coral (Area 4)", "Mozambique", -10.70, 40.90, "2022", "First ultra-deepwater FLNG in Africa"),
 ("Leviathan platform", "platform", "Chevron", "", "Leviathan", "Israel", 32.60, 34.75, "2019", "~10 km off Dor"),
 ("Energean Power", "fpso", "Energean", "", "Karish", "Israel", 33.05, 33.95, "2022", ""),
 ("Upper Zakum (islands)", "platform", "ADNOC Offshore", "", "Upper Zakum", "United Arab Emirates", 24.90, 53.60, "1982", "Artificial islands"),
 ("Ras Laffan LNG", "lng_plant", "QatarEnergy", "", "North Field", "Qatar", 25.90, 51.55, "1999", ""),
 ("PFLNG Satu", "flng", "Petronas", "", "", "Malaysia", 6.20, 115.40, "2016", "World's first FLNG"),
 ("PFLNG Dua", "flng", "Petronas", "", "Rotan", "Malaysia", 5.85, 115.15, "2021", ""),
 ("Malaysia LNG (Bintulu)", "lng_plant", "Petronas", "", "", "Malaysia", 3.25, 113.07, "1983", ""),
 ("Tangguh LNG", "lng_plant", "bp", "", "", "Indonesia", -2.45, 133.10, "2009", ""),
 ("Jangkrik FPU", "semi", "Eni", "", "Jangkrik", "Indonesia", -0.05, 117.80, "2017", ""),
 ("PTSC Lam Son", "fpso", "PetroVietnam", "PTSC", "Thang Long / Dong Do", "Vietnam", 10.20, 108.60, "2014", "Charter extended to 30 Jun 2026"),
 ("Deep Sea No. 1", "semi", "CNOOC", "", "Lingshui 17-2", "China", 17.40, 110.60, "2021", "Shenhai Yihao — China's first ultra-deepwater production semi"),
 ("Liuhua 11-1 FPSO", "fpso", "CNOOC", "", "Liuhua", "China", 20.85, 115.70, "1996", ""),
 ("Prirazlomnaya", "platform", "Gazprom Neft", "", "Prirazlomnoye", "Russia", 69.252, 57.343, "2013", "Ice-resistant platform, Pechora Sea"),
 ("Molikpaq (PA-A)", "platform", "Sakhalin Energy", "", "Piltun-Astokhskoye", "Russia", 52.85, 143.55, "1999", ""),
 ("Lunskoye-A", "platform", "Sakhalin Energy", "", "Lunskoye", "Russia", 51.42, 143.62, "2009", ""),
 ("Prigorodnoye LNG (Sakhalin-2)", "lng_plant", "Sakhalin Energy", "", "", "Russia", 46.62, 142.92, "2009", ""),
 ("Yamal LNG", "lng_plant", "Novatek", "", "South Tambey", "Russia", 71.27, 72.07, "2017", "Sabetta"),
 ("Arctic LNG 2", "lng_plant", "Novatek", "", "Utrenneye", "Russia", 71.20, 74.60, "2023", "Gravity-based LNG trains; under sanctions"),
 ("Mumbai High", "platform", "ONGC", "", "Mumbai High", "India", 19.40, 71.30, "1976", "Complex of platforms"),
 ("Höegh Esperanza (Wilhelmshaven)", "fsru", "Uniper / DET", "Höegh LNG", "", "Germany", 53.57, 8.15, "2022", ""),
 ("Italia FSRU (Piombino)", "fsru", "Snam", "", "", "Italy", 42.93, 10.53, "2023", ""),
]
for (nm, typ, op, own, fld, ctry, lat, lon, start, notes) in W:
    f(nm, typ, "", op, own, fld, ctry, lat, lon, start=start, notes=notes)

# --------------------------------------------------------------------------
# PIPELINES (schematic) — name, project, product, length_km, diameter, operator, builder, note, coords[[lat,lon],...]
# --------------------------------------------------------------------------
P = [
 ("Ichthys Gas Export Pipeline", "ichthys", "gas", 890, "42\"", "INPEX", "Saipem (EPCI)", "Ichthys Explorer to Bladin Point, Darwin — one of the world's longest subsea gas pipelines",
  [[-13.95, 123.30], [-13.45, 124.6], [-12.9, 126.2], [-12.45, 127.8], [-12.15, 129.1], [-12.2, 130.1], [-12.42, 130.7], [-12.53, 130.88]]),
 ("Ichthys CPF–FPSO transfer lines", "ichthys", "condensate", 3.5, "", "INPEX", "", "Liquids transfer from CPF to FPSO", [[-13.95, 123.30], [-13.975, 123.325]]),
 ("QCLNG Gas Collection Header", "qclng", "gas", 197, "42\"", "Shell (QGC)", "McConnell Dowell / CCC JV", "Gathers Surat Basin gas to the export line",
  [[-27.15, 150.50], [-27.05, 150.62], [-26.95, 150.42], [-26.75, 150.38], [-26.5, 150.15], [-26.33, 149.98]]),
 ("QCLNG Export Pipeline", "qclng", "gas", 334, "42\"", "APA Group (owner since 2014)", "McConnell Dowell / CCC JV", "Includes the 13 km Narrows Crossing to Curtis Island",
  [[-26.33, 149.98], [-25.7, 150.2], [-25.0, 150.55], [-24.4, 150.95], [-23.95, 151.15], [-23.795, 151.15]]),
 ("APLNG Mainline", "aplng", "gas", 530, "42\"", "APLNG", "McConnell Dowell / CCC JV (export section 357 km)", "From the Bowen–Surat CSG fields near Wandoan to Laird Point, Curtis Island",
  [[-26.28, 149.48], [-26.05, 149.95], [-25.5, 150.25], [-24.85, 150.6], [-24.3, 150.95], [-23.9, 151.12], [-23.765, 151.125]]),
 ("APLNG Condabri Lateral", "aplng", "gas", 56, "36\"", "APLNG", "McConnell Dowell / CCC JV", "", [[-26.95, 150.00], [-26.86, 150.33], [-26.6, 150.1], [-26.28, 149.48]]),
 ("APLNG Woleebee Lateral", "aplng", "gas", 88, "30\"", "APLNG", "", "Connects Fairview–Reedy Creek pipeline with the APLNG Mainline", [[-26.28, 149.48], [-26.1, 149.75], [-26.05, 149.95]]),
 ("GLNG Gas Transmission Pipeline", "glng", "gas", 420, "42\"", "Santos (GLNG)", "", "Fairview to Curtis Island",
  [[-25.65, 148.78], [-25.3, 149.3], [-24.85, 149.9], [-24.35, 150.5], [-23.95, 151.0], [-23.81, 151.17]]),
 ("GLNG Roma Lateral", "glng", "gas", "", "", "Santos (GLNG)", "", "", [[-26.55, 148.80], [-26.1, 148.75], [-25.65, 148.78]]),
 ("Māui A → Oaonui pipelines", "maui", "gas", 35, "", "OMV New Zealand", "", "Separate gas and condensate lines to the Māui Production Station", [[-39.555, 173.43], [-39.40, 173.80]]),
 ("Māui B → Māui A", "maui", "gas", "", "", "OMV New Zealand", "", "", [[-39.66, 173.34], [-39.555, 173.43]]),
 ("North West Shelf trunklines", "nws", "gas", "", "", "Woodside", "", "North Rankin to Karratha Gas Plant", [[-19.59, 116.13], [-20.1, 116.5], [-20.60, 116.78]]),
 ("Pluto trunkline", "pluto", "gas", "", "", "Woodside", "", "Pluto A to Pluto LNG", [[-19.94, 115.10], [-20.3, 115.9], [-20.63, 116.76]]),
 ("Scarborough export pipeline", "pluto", "gas", 430, "", "Woodside", "", "Scarborough FPU to Pluto LNG", [[-19.90, 113.25], [-20.0, 114.4], [-20.3, 115.6], [-20.63, 116.76]]),
 ("Barossa gas export pipeline", "darwin", "gas", "", "", "Santos", "", "BW Opal to the Bayu-Undan–Darwin pipeline", [[-10.05, 129.70], [-10.6, 129.2], [-11.1, 128.9]]),
 ("Bayu-Undan to Darwin pipeline", "darwin", "gas", 500, "26\"", "Santos", "", "", [[-11.29, 124.90], [-11.4, 126.5], [-11.1, 128.9], [-11.9, 130.2], [-12.51, 130.83]]),
 ("Snøhvit pipeline", "", "gas", 143, "", "Equinor", "", "Subsea Snøhvit field to Melkøya", [[71.6, 21.0], [71.2, 22.4], [70.69, 23.60]]),
]

# --------------------------------------------------------------------------
fields = ["id", "name", "type", "project", "operator", "owner", "field", "country", "lat", "lon", "pos_source", "status",
          "start_year", "water_depth_m", "capacity", "notes", "url", "imo", "mmsi"]
ids = [r["id"] for r in F]
assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]
with open(ROOT / "data/facilities.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fields); w.writeheader(); w.writerows(F)
(ROOT / "data/projects.json").write_text(json.dumps(PROJECTS, indent=1, ensure_ascii=False))
gj = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"id": slug(n), "name": n, "project": pr, "product": prod, "length_km": L, "diameter": d,
                                       "operator": op, "builder": b, "note": note, "schematic": True},
     "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in pts]}}
    for (n, pr, prod, L, d, op, b, note, pts) in P]}
(ROOT / "data/pipelines.geojson").write_text(json.dumps(gj, indent=1, ensure_ascii=False))
print(len(F), "facilities,", len(PROJECTS), "projects,", len(P), "pipelines")
