"""Seed data/rigs.csv from public fleet status reports.

This is the source of truth for the initial dataset. After seeding, edit
data/rigs.csv directly (it renders as a table on GitHub). Re-running this
script OVERWRITES rigs.csv, so only do that when re-seeding from scratch.

Positions here are APPROXIMATE (region centroid + small deterministic jitter)
and are labelled pos_source=region. Live AIS (data/ais.json) overrides them.
"""
import csv, hashlib, json, re, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Representative offshore coordinates per region (lat, lon)
REGIONS = {
    "us-gulf-deep": (27.6, -90.3), "us-gulf-shelf": (28.9, -90.6),
    "mexico-deep": (25.9, -95.9), "mexico-campeche": (19.2, -92.4),
    "brazil-santos": (-24.9, -42.9), "brazil-campos": (-22.4, -40.1),
    "guyana": (7.9, -57.1), "suriname": (7.1, -55.6), "trinidad": (10.4, -60.3),
    "peru": (-4.1, -81.6),
    "nigeria-deep": (3.7, 5.0), "nigeria-shelf": (4.2, 5.9), "ghana": (4.6, -2.9),
    "cote-divoire": (4.8, -4.6), "angola-deep": (-7.2, 11.7), "angola-shelf": (-5.7, 11.9),
    "congo": (-4.9, 11.5), "namibia-walvis": (-22.95, 14.42),
    "egypt-med": (31.9, 31.2), "egypt-suez": (28.4, 33.0), "east-med": (33.9, 32.6),
    "romania": (43.9, 30.5), "libya": (33.6, 12.3), "italy-adriatic": (44.0, 13.2),
    "croatia": (45.25, 14.35), "canaries": (28.13, -15.40),
    "norway-ns": (59.4, 2.4), "norway-sverdrup": (58.85, 2.6), "norway-sea": (65.4, 7.3),
    "uk-cns": (57.3, 1.4), "uk-sns": (53.4, 1.9), "netherlands": (53.6, 4.1),
    "denmark": (55.7, 4.9), "poland": (54.9, 18.6),
    "saudi": (27.4, 49.8), "qatar": (25.9, 52.3), "uae": (24.9, 53.2), "uae-stacked": (25.47, 55.48),
    "india-west": (19.4, 71.3), "india-east": (16.2, 82.4),
    "thailand": (9.4, 101.4), "vietnam": (9.9, 108.1), "malaysia-sarawak": (4.6, 113.4),
    "malaysia-pen": (6.2, 103.7), "brunei": (5.0, 114.5), "indonesia-tangguh": (-2.4, 133.1),
    "singapore": (1.24, 103.95), "aus-nws": (-19.6, 115.6), "aus-bass": (-38.4, 147.6),
    "china-bohai": (38.7, 119.8), "china-scs": (19.6, 113.4), "china-pearl": (20.9, 115.4), "japan-shimizu": (34.98, 138.52),
    "russia-sakhalin": (52.4, 143.7), "russia-pechora": (69.3, 57.0), "oman": (25.9, 56.6), "kuwait": (29.2, 48.6),
    "malaysia-nmb": (7.0, 103.0),
}

# Fixed positions for platform rigs (BP-owned, Valaris-managed)
FIXED = {"Thunder Horse": (28.191, -88.496), "Mad Dog": (27.188, -90.268), "Prirazlomnaya": (69.252, 57.343)}

OPS = json.loads((ROOT / "data/operators.json").read_text())

# name, operator, type, design, year, water_depth_ft, status, client, location, region, start, end, dayrate, notes
R = []
def add(*row): R.append(row)

# ---------------- Transocean (FSR 2 Nov 2026) ----------------
T = "transocean"
add("Deepwater Titan", T, "drillship", "1,700 st hookload", 2023, 12000, "operating", "Chevron", "US Gulf", "us-gulf-deep", "Apr 2023", "Apr 2028", 463000, "")
add("Deepwater Atlas", T, "drillship", "1,700 st hookload", 2022, 12000, "operating", "Beacon Offshore", "US Gulf", "us-gulf-deep", "Sep 2026", "Nov 2026", 580000, "Later contract periods listed in FSR")
add("Deepwater Aquila", T, "drillship", "1,400 st hookload", 2024, 12000, "operating", "Petrobras", "Brazil", "brazil-santos", "Apr 2026", "Dec 2026", 438000, "Later contract periods listed in FSR")
add("Deepwater Poseidon", T, "drillship", "1,400 st hookload", 2018, 12000, "operating", "Shell", "US Gulf", "us-gulf-deep", "Sep 2018", "Feb 2028", 501000, "")
add("Deepwater Pontus", T, "drillship", "1,400 st hookload", 2017, 12000, "operating", "Shell", "US Gulf", "us-gulf-deep", "Oct 2017", "Oct 2027", 499000, "")
add("Deepwater Conqueror", T, "drillship", "1,400 st hookload", 2016, 12000, "operating", "Undisclosed", "US Gulf", "us-gulf-deep", "Oct 2025", "Dec 2026", 530000, "Two-well extension awarded Aug 2026")
add("Deepwater Proteus", T, "drillship", "1,400 st hookload", 2016, 12000, "operating", "Undisclosed", "US Gulf", "us-gulf-deep", "Oct 2026", "Feb 2027", None, "")
add("Deepwater Thalassa", T, "drillship", "1,400 st hookload", 2016, 12000, "operating", "Woodside", "Mexico (Trion)", "mexico-deep", "Mar 2026", "Feb 2029", 495000, "")
add("Deepwater Asgard", T, "drillship", "", None, 12000, "contracted", "Undisclosed", "Eastern Mediterranean", "east-med", "Dec 2026", "Dec 2027", 405000, "20 days contract preparation")
add("Deepwater Invictus", T, "drillship", "1,400 st hookload", 2014, 12000, "operating", "bp", "US Gulf", "us-gulf-deep", "Apr 2025", "Apr 2028", 494000, "")
add("Deepwater Skyros", T, "drillship", "", None, 12000, "contracted", "Undisclosed", "Australia (from Mar 2027)", "", "Mar 2027", "Feb 2028", None, "60 days contract preparation; current location not stated")
add("Deepwater Corcovado", T, "drillship", "1,000 st hookload", 2011, 10000, "operating", "Petrobras", "Brazil", "brazil-santos", "Apr 2026", "Dec 2026", 381000, "Later contract periods listed in FSR")
add("Deepwater Mykonos", T, "drillship", "1,000 st hookload", 2011, 10000, "operating", "bp", "Brazil", "brazil-santos", "Aug 2026", "Jun 2027", 420000, "")
add("Deepwater Orion", T, "drillship", "1,000 st hookload", 2011, 10000, "operating", "Petrobras", "Brazil", "brazil-campos", "Apr 2026", "Dec 2026", 377000, "1,095-day extension with Petrobras awarded May 2026")
add("Dhirubhai Deepwater KG2", T, "drillship", "1,000 st hookload", 2010, 10000, "contracted", "ONGC", "India", "india-east", "Feb 2027", "Feb 2029", 389000, "Priced options to Feb 2031")
add("Petrobras 10000", T, "drillship", "1,000 st hookload", 2009, 10000, "operating", "Petrobras", "Brazil", "brazil-santos", "Oct 2026", "May 2027", 428000, "20 days planned maintenance May 2027")
add("Dhirubhai Deepwater KG1", T, "drillship", "1,000 st hookload", 2009, 10000, "operating", "Reliance Industries", "India", "india-east", "Aug 2026", "Mar 2028", 410000, "Priced options to Aug 2029")
add("Ocean Rig Apollo", T, "drillship", "1,250 st hookload", 2015, 12000, "stacked", "", "Stacked (location not stated)", "", "", "", None, "Stacked since May 2016")
add("Ocean Rig Athena", T, "drillship", "1,250 st hookload", 2014, 12000, "stacked", "", "Stacked (location not stated)", "", "", "", None, "Stacked since Mar 2017")
add("Ocean Rig Mylos", T, "drillship", "1,250 st hookload", 2013, 12000, "stacked", "", "Stacked (location not stated)", "", "", "", None, "Stacked since Sep 2016")
add("Transocean Norge", T, "semi", "Harsh environment, 1,000 st", 2019, 10000, "operating", "Harbour Energy / OMV", "Norway", "norway-ns", "Jun 2026", "Dec 2027", 476000, "Later contract periods listed; A/S Norske Shell two-well award Nov 2026")
add("Transocean Spitsbergen", T, "semi", "Harsh environment, 1,000 st", 2010, 10000, "operating", "Equinor", "Norway", "norway-sea", "Sep 2026", "Apr 2027", 417000, "Later contract periods listed in FSR")
add("Transocean Barents", T, "semi", "Harsh environment, 1,000 st", 2009, 10000, "operating", "OMV Petrom", "Romania (Neptun Deep)", "romania", "Sep 2026", "Jan 2027", 498000, "145 days out of service Feb–Jun 2027; 1,095-day Vår Energi contract to follow")
add("Transocean Enabler", T, "semi", "Harsh environment, 750 st (Cat D)", 2016, 1640, "operating", "Equinor", "Norway", "norway-ns", "May 2026", "Dec 2026", 440000, "Three-year Equinor program approved Sep 2026")
add("Transocean Encourage", T, "semi", "Harsh environment, 750 st (Cat D)", 2016, 1640, "operating", "Equinor", "Norway", "norway-ns", "Jan 2026", "May 2027", 516000, "Two-year Equinor program approved Sep 2026")
add("Transocean Endurance", T, "semi", "Harsh environment (Cat D)", None, 1640, "operating", "Undisclosed", "Australia", "aus-nws", "", "", 419000, "Equinor Norway contract Jun 2027–Jun 2029 at $402k; Australia dayrate from earlier option")
add("Transocean Equinox", T, "semi", "Harsh environment, 750 st (Cat D)", 2015, 1640, "operating", "Santos", "Australia", "aus-nws", "Aug 2026", "Nov 2026", 540000, "Client exercised one optional well (~50 days) Nov 2026")

# ---------------- Valaris (FSR 2 Nov 2026) ----------------
V = "valaris"
add("VALARIS DS-18", V, "drillship", "GustoMSC P10000", 2015, 12000, "contracted", "Petronas", "Suriname", "suriname", "Nov 2026", "Jun 2027", None, "Two-well exploration, up to 7 months")
add("VALARIS DS-17", V, "drillship", "GustoMSC P10000", 2014, 12000, "operating", "Equinor", "Brazil (Bacalhau)", "brazil-santos", "Mar 2026", "Jan 2028", None, "TCV $498M; three priced options")
add("VALARIS DS-16", V, "drillship", "GustoMSC P10000", 2014, 12000, "operating", "Occidental", "US Gulf", "us-gulf-deep", "", "Dec 2029", None, "940-day extension from May 2027; ~35 days maintenance 4Q26")
add("VALARIS DS-15", V, "drillship", "GustoMSC P10000", 2014, 12000, "operating", "CNR International", "Côte d'Ivoire", "cote-divoire", "Sep 2026", "May 2027", None, "TCV ~$135M")
add("VALARIS DS-12", V, "drillship", "DSME 12000", 2013, 12000, "operating", "bp", "Egypt", "egypt-med", "Apr 2026", "Dec 2027", None, "Priced 60-day extension")
add("VALARIS DS-10", V, "drillship", "Samsung GF12000", 2017, 12000, "operating", "Shell", "Nigeria", "nigeria-deep", "Jun 2026", "Jul 2028", None, "TCV $352M; ~45 days out of service 1Q27")
add("VALARIS DS-9", V, "drillship", "Samsung GF12000", 2015, 12000, "operating", "ExxonMobil", "Angola", "angola-deep", "Jul 2026", "Jul 2028", None, "")
add("VALARIS DS-8", V, "drillship", "Samsung GF12000", 2015, 12000, "operating", "Petrobras", "Brazil", "brazil-santos", "Dec 2023", "Dec 2026", 428000, "Shell Brazil contract Mar 2027–May 2029")
add("VALARIS DS-7", V, "drillship", "Samsung 96K", 2013, 12000, "operating", "Azule Energy", "Angola", "angola-deep", "Jun 2024", "Jul 2027", None, "TCV ~$364M")
add("VALARIS DS-4", V, "drillship", "Samsung 96K", 2010, 10000, "operating", "Petrobras", "Brazil", "brazil-santos", "Dec 2024", "Oct 2030", None, "1,064-day extension from Nov 2027")
add("VALARIS DS-14", V, "drillship", "DSME 12000", 2023, 12000, "stacked", "", "Spain (Canary Islands)", "canaries", "", "", None, "")
add("VALARIS DS-13", V, "drillship", "DSME 12000", 2023, 12000, "stacked", "", "Spain (Canary Islands)", "canaries", "", "", None, "")
add("VALARIS DS-11", V, "drillship", "DSME 12000", 2013, 12000, "stacked", "", "Spain (Canary Islands)", "canaries", "", "", None, "")
add("VALARIS MS-1", V, "semi", "F&G ExD Millennium, moored", 2011, 8200, "sold", "", "Malaysia", "", "", "", None, "Sold for recycling 2026")
add("VALARIS Norway", V, "jackup", "KFELS N Class (harsh)", 2011, 400, "operating", "Ithaca Energy", "UK North Sea", "uk-cns", "May 2026", "Dec 2027", None, "30 days maintenance 2Q27")
add("VALARIS Stavanger", V, "jackup", "KFELS N Class (harsh)", 2011, 400, "operating", "NEO NEXT+", "UK North Sea", "uk-cns", "Jan 2026", "Aug 2027", None, "600-day extension, TCV >$75M")
add("VALARIS Viking", V, "jackup", "KFELS N Class (harsh)", 2010, 400, "stacked", "", "UK", "uk-cns", "", "", None, "")
add("VALARIS 249", V, "jackup", "LT Super Gorilla (harsh)", 2001, 550, "operating", "Shell", "Trinidad", "trinidad", "Nov 2026", "Nov 2027", None, "")
add("VALARIS 248", V, "jackup", "LT Super Gorilla (harsh)", 2000, 550, "operating", "Seatrium (accommodation)", "UK", "uk-cns", "Nov 2025", "Nov 2026", None, "Undisclosed contract Apr 2027–Mar 2030, TCV ~$140M")
add("VALARIS 123", V, "jackup", "KFELS Super A (harsh)", 2019, 400, "operating", "CEP", "Poland (Baltic)", "poland", "Sep 2026", "Jan 2027", None, "Earlier TAQA accommodation work in Netherlands")
add("VALARIS 122", V, "jackup", "KFELS Super A (harsh)", 2014, 400, "operating", "INEOS", "UK / Denmark", "denmark", "Sep 2026", "Jul 2027", 115000, "Accommodation support")
add("VALARIS 121", V, "jackup", "KFELS Super A (harsh)", 2014, 400, "operating", "Eni", "UK", "uk-sns", "Nov 2026", "Aug 2027", None, "Took part of VALARIS 72 program")
add("VALARIS 120", V, "jackup", "KFELS Super A (harsh)", 2013, 400, "operating", "Eni", "UK", "uk-sns", "Jan 2026", "Jan 2028", None, "Two 3-month options")
add("VALARIS 92", V, "jackup", "LT 116-C", 1982, 225, "operating", "Shell", "UK", "uk-sns", "Aug 2025", "Oct 2027", None, "")
add("VALARIS 72", V, "jackup", "Hitachi 300C", 1981, 300, "operating", "Eni", "UK", "uk-sns", "Oct 2025", "Mar 2027", None, "")
add("VALARIS 144", V, "jackup", "LT Super 116-E", 2010, 400, "operating", "Azule Energy", "Angola", "angola-shelf", "Sep 2025", "Oct 2027", None, "")
add("VALARIS 118", V, "jackup", "LT 240-C", 2012, 400, "operating", "bp", "Trinidad", "trinidad", "Nov 2025", "Aug 2028", None, "TCV ~$168M")
add("VALARIS 117", V, "jackup", "LT 240-C", 2009, 400, "operating", "Undisclosed", "Trinidad", "trinidad", "Aug 2026", "Aug 2028", None, "")
add("VALARIS 115", V, "jackup", "BM Pacific Class 400", 2013, 400, "operating", "Brunei Shell", "Brunei", "brunei", "Apr 2023", "Apr 2029", None, "Two-year extension from Apr 2027")
add("VALARIS 110", V, "jackup", "KFELS MOD V-B", 2015, 400, "operating", "NOC (North Oil Co)", "Qatar", "qatar", "Oct 2025", "Oct 2029", None, "~60 days maintenance 1Q27")
add("VALARIS 107", V, "jackup", "KFELS MOD V-B", 2006, 400, "operating", "GB Energy", "Australia", "aus-bass", "Nov 2026", "Apr 2027", 165000, "Then Emperor Energy and undisclosed to Jul 2028")
add("VALARIS 106", V, "jackup", "KFELS MOD V-B", 2005, 400, "contracted", "bp", "Indonesia (Tangguh)", "indonesia-tangguh", "Nov 2026", "Nov 2028", None, "Three one-well options")
add("VALARIS 148", V, "jackup", "LT Super 116-E", 2013, 400, "stacked", "", "UAE", "uae-stacked", "", "", None, "")
add("VALARIS 147", V, "jackup", "LT Super 116-E", 2013, 400, "stacked", "", "UAE", "uae-stacked", "", "", None, "")
add("VALARIS 143", V, "jackup", "LT Super 116-E", 2010, 400, "stacked", "", "UAE", "uae-stacked", "", "", None, "")
add("VALARIS 111", V, "jackup", "KFELS MOD V-B", 2003, 400, "sold", "", "Croatia", "croatia", "", "", None, "Sold for conversion to MOPU")
for nm, yr, design in [("VALARIS 250", 2003, "LT Super Gorilla XL"), ("VALARIS 146", 2011, "LT Super 116-E"),
                       ("VALARIS 141", 2016, "LT Super 116-E"), ("VALARIS 140", 2016, "LT Super 116-E"),
                       ("VALARIS 116", 2008, "LT 240-C"), ("VALARIS 108", 2007, "KFELS MOD V-B"), ("VALARIS 76", 2000, "LT Super 116-C")]:
    add(nm, V, "jackup", design, yr, None, "operating", "ARO Drilling (Saudi Aramco)", "Saudi Arabia", "saudi", "", "2030" if nm != "VALARIS 108" else "Mar 2027", None, "Bareboat charter to ARO Drilling")
add("Thunder Horse", V, "platform", "BP platform rig (managed)", None, None, "operating", "bp", "US Gulf (Thunder Horse)", "", "Jan 2024", "Jan 2030", None, "Managed by Valaris for BP")
add("Mad Dog", V, "platform", "BP spar rig (managed)", None, None, "operating", "bp", "US Gulf (Mad Dog)", "", "Jan 2024", "Jan 2030", None, "Managed by Valaris for BP")

# ---------------- ARO Drilling owned (from Valaris FSR) ----------------
A = "aro"
for nm, design in [("Gilbert Rowe", "LT 116-C"), ("SAR 201", "BM 200-H"), ("Bob Keller", "LT Tarzan 225-C"),
                   ("J.P. Bussell", "LT Tarzan 225-C"), ("Scooter Yeargain", "LT Tarzan 225-C"),
                   ("Hank Boswell", "LT Tarzan 225-C"), ("SAR 202", "KFELS Super B"),
                   ("Kingdom 1", "LT 116-C"), ("Kingdom 2", "LT 116-C")]:
    add(nm, A, "jackup", design, None, None, "operating", "Saudi Aramco", "Saudi Arabia", "saudi", "", "", None, "ARO Drilling (Aramco/Valaris JV) owned rig")

# ---------------- Noble (FSR 26 Oct 2026) ----------------
N = "noble"
add("Noble Faye Kozack", N, "drillship", "Samsung 96K", 2013, 12000, "operating", "Petrobras", "Brazil", "brazil-santos", "Jul 2024", "Jan 2027", None, "Tullow Ghana five-well contract from mid-2027")
add("Noble Stanley Lafosse", N, "drillship", "Samsung 96K", 2014, 12000, "operating", "Murphy Oil", "US Gulf", "us-gulf-deep", "Feb 2025", "Jan 2027", None, "")
add("Noble Valiant", N, "drillship", "Samsung 96K", 2014, 12000, "operating", "TotalEnergies", "Suriname", "suriname", "Dec 2026", "Q4 2029", None, "16-well program (~1,060 days)")
add("Noble Venturer", N, "drillship", "Samsung 96K", 2014, 12000, "operating", "Planet One", "Ghana", "ghana", "Oct 2026", "Q4 2027", 430000, "Shell US Gulf four-year contract ($606M) to follow")
add("Noble Viking", N, "drillship", "Samsung 96K", 2014, 12000, "contracted", "Undisclosed", "Asia Pacific", "", "Q1 2028", "Q4 2028", None, "Current location not stated")
add("Noble Voyager", N, "drillship", "Samsung 96K", 2015, 12000, "operating", "Shell", "US Gulf", "us-gulf-deep", "Sep 2026", "Sep 2030", None, "Four-year, $606M base value")
for nm, yr, st in [("Noble Tom Madden", 2014, "Dec 2019"), ("Noble Sam Croft", 2014, "Apr 2019"),
                   ("Noble Don Taylor", 2013, "Nov 2019"), ("Noble Bob Douglas", 2013, "Apr 2018")]:
    add(nm, N, "drillship", "Gusto P10000", yr, 12000, "operating", "ExxonMobil", "Guyana (Stabroek)", "guyana", st, "Feb 2029", None, "Commercial Enabling Agreement, market-based dayrate")
add("Noble BlackHawk", N, "drillship", "Gusto P10000", 2014, 12000, "operating", "Apache", "US Gulf", "us-gulf-deep", "Nov 2026", "Q4 2027", None, "Occidental two-year contract ($350M) to Q4 2027")
add("Noble BlackHornet", N, "drillship", "Gusto P10000", 2014, 12000, "operating", "bp", "US Gulf", "us-gulf-deep", "Feb 2025", "Feb 2029", None, "Two two-year terms ($350M, $310M)")
add("Noble BlackLion", N, "drillship", "Gusto P10000", 2015, 12000, "operating", "bp", "US Gulf", "us-gulf-deep", "Sep 2026", "Sep 2028", None, "Two-year, $310M")
add("Noble BlackRhino", N, "drillship", "Gusto P10000", 2014, 12000, "operating", "TotalEnergies", "Nigeria", "nigeria-deep", "Nov 2026", "Apr 2027", None, "Four wells plus six priced options")
add("Noble Globetrotter I", N, "drillship", "Globetrotter Class", 2011, 10000, "contracted", "Occidental", "Peru (then West Africa)", "peru", "Q2 2027", "2030", None, "TotalEnergies three-year light well intervention CRA to follow")
add("Noble Gerry de Souza", N, "drillship", "Samsung 12000", 2011, 12000, "operating", "ExxonMobil", "Nigeria", "nigeria-deep", "Aug 2026", "Aug 2028", None, "Two-year, $292M")
add("Noble Deliverer", N, "drillship", "DSS21-DPS2", 2010, 10000, "contracted", "Woodside", "Australia", "aus-nws", "Q2 2027", "Q1 2028", None, "Five wells, $121M")
add("Noble Developer", N, "drillship", "DSS21-DPS2", 2009, 10000, "operating", "ExxonMobil", "Guyana", "guyana", "Nov 2026", "Jan 2027", 375000, "Then bp Trinidad Jan–Sep 2027 at $375k")
add("Noble Discoverer", N, "drillship", "DSS21-DPS2", 2009, 10000, "operating", "TotalEnergies", "Suriname", "suriname", "Dec 2026", "Q4 2029", None, "16-well program")
add("Noble Claus Bachmann", N, "semi", "Moss CS-60E (harsh)", 2016, 10000, "contracted", "bp", "UK (then Norway)", "", "Mar 2027", "Sep 2030", 320000, "Aker BP three-year Norway contract ($473M) from Sep 2027")
add("Noble Courage", N, "semi", "F&G ExD Millennium", 2009, 10000, "operating", "Petrobras", "Brazil", "brazil-campos", "Dec 2023", "Dec 2030", None, "")
add("Noble Endeavor", N, "semi", "Enhanced Victory", 2006, 10000, "contracted", "Undisclosed", "South America", "", "Jan 2027", "Jun 2028", 300000, "")
add("Noble Patriot", N, "semi", "Bingo 3000", 1983, 1500, "operating", "TAQA", "UK", "uk-cns", "Jan 2025", "Jun 2028", None, "52-well P&A scope")
add("Noble Innovator", N, "jackup", "MSC CJ70-XL", 2003, 492, "available", "", "UK", "uk-cns", "", "", None, "")
add("Noble Integrator", N, "jackup", "MSC CJ70-XLE", 2015, 492, "operating", "Aker BP", "Norway", "norway-ns", "Apr 2024", "Nov 2027", None, "Frame agreement")
add("Noble Interceptor", N, "jackup", "MSC CJ70-XLE", 2014, 492, "operating", "Aker BP", "Norway", "norway-ns", "Sep 2026", "Jan 2027", None, "Accommodation; DNO and ConocoPhillips P&A (~670 days) to follow")
add("Noble Intrepid", N, "jackup", "MSC CJ70-XLE", 2014, 492, "operating", "bp", "UK", "uk-cns", "Apr 2026", "Sep 2027", 150000, "Then ORLEN Norway one well")
add("Noble Invincible", N, "jackup", "MSC CJ70-XLE", 2016, 492, "operating", "Aker BP", "Norway", "norway-ns", "Dec 2024", "Nov 2027", None, "Frame agreement")

# ---------------- Seadrill (FSR 10 Aug 2026 + Q3 release) ----------------
S = "seadrill"
add("Sevan Louisiana", S, "semi", "Sevan 650 cylindrical", 2013, 10000, "operating", "Kosmos / LLOG", "US Gulf", "us-gulf-deep", "Nov 2026", "2027", None, "25-day Kosmos contract then ~60 days LLOG")
add("West Auriga", S, "drillship", "Samsung 12000", 2013, 12000, "operating", "Petrobras", "Brazil", "brazil-santos", "Dec 2024", "Nov 2027", None, "TCV ~$577M")
add("West Capella", S, "drillship", "Samsung 10000", 2008, 10000, "operating", "PTTEP", "Malaysia", "malaysia-pen", "Mar 2026", "Aug 2027", None, "TCV ~$157M")
add("West Carina", S, "drillship", "Samsung 12000", 2015, 12000, "contracted", "Undisclosed", "Namibia (Indonesia next)", "namibia-walvis", "", "", None, "~880-day Indonesia award (~$420M) announced Nov 2026")
add("West Jupiter", S, "drillship", "Samsung 12000", 2014, 12000, "operating", "Petrobras", "Brazil", "brazil-santos", "Mar 2026", "Mar 2029", None, "TCV ~$525M")
add("West Neptune", S, "drillship", "Samsung 12000", 2014, 12000, "operating", "LLOG", "US Gulf", "us-gulf-deep", "Oct 2026", "Oct 2027", None, "")
add("West Polaris", S, "drillship", "Samsung 10000", 2008, 10000, "operating", "Petrobras", "Brazil", "brazil-campos", "Feb 2025", "Jan 2031", 413400, "Rate steps to $459,400 from Apr 2027")
add("West Saturn", S, "drillship", "Samsung 12000", 2014, 12000, "operating", "Equinor", "Brazil", "brazil-santos", "Oct 2022", "Oct 2027", None, "Priced options to Oct 2030")
add("West Tellus", S, "drillship", "Samsung 12000", 2013, 12000, "operating", "Petrobras", "Brazil", "brazil-santos", "Jun 2026", "Jun 2029", None, "TCV ~$539M")
add("West Vela", S, "drillship", "Samsung 12000", 2013, 12000, "operating", "LLOG", "US Gulf", "us-gulf-deep", "Sep 2026", "Jun 2027", None, "Talos Jun 2027–Jun 2028")
add("West Elara", S, "jackup", "GustoMSC CJ70 (harsh)", 2011, 492, "operating", "Equinor", "Norway", "norway-ns", "Aug 2026", "Dec 2027", None, "Accommodation contract")
add("West Gemini", S, "drillship", "Samsung 10000", 2010, 10000, "operating", "Sonangol", "Angola", "angola-deep", "Feb 2026", "Nov 2026", None, "Sonadrill JV; management fee")
add("Sonangol Libongos", S, "drillship", "Samsung 12000", 2019, 12000, "operating", "Undisclosed", "Angola", "angola-deep", "Dec 2020", "Feb 2027", None, "Sonangol-owned, Sonadrill JV")
add("Sonangol Quenguela", S, "drillship", "Samsung 12000", 2019, 12000, "operating", "TotalEnergies", "Angola", "angola-deep", "May 2024", "Jul 2028", None, "Sonangol-owned, Sonadrill JV")
add("West Aquarius", S, "semi", "Harsh environment", 2008, None, "stacked", "", "Norway", "norway-ns", "", "", None, "")
add("West Phoenix", S, "semi", "Harsh environment", 2008, None, "stacked", "", "Norway", "norway-ns", "", "", None, "")
add("West Eclipse", S, "semi", "Moss CS-50 MkII", 2011, 10000, "stacked", "", "Namibia", "namibia-walvis", "", "", None, "")

# ---------------- Borr Drilling (FSR 18 Nov 2026) ----------------
B = "borr"
for row in [
    ("Arabia I", "KFELS B Class", 400, 2020, "operating", "Petrobras (charter)", "Brazil", "brazil-campos", "Apr 2025", "Apr 2029", ""),
    ("Arabia II", "KFELS B Class", 400, 2019, "operating", "Bunduq", "UAE", "uae", "Sep 2025", "Jan 2027", ""),
    ("Arabia III", "KFELS Super A", 400, 2013, "operating", "Saudi Aramco", "Saudi Arabia", "saudi", "Sep 2023", "Sep 2028", ""),
    ("Bestla", "GustoMSC CJ50", 350, 2008, "operating", "Eni", "Netherlands", "netherlands", "Dec 2025", "Sep 2027", "Extension to Sep 2027"),
    ("Forseti", "F&G JU-3000N", 400, 2013, "operating", "Noble (bareboat)", "UAE", "uae", "Dec 2025", "Dec 2026", ""),
    ("Freyja", "F&G JU-3000N", 400, 2014, "stacked", "", "Singapore", "singapore", "", "", "Warm stacked"),
    ("Galar", "PPL Pacific Class 400", 400, 2017, "operating", "PEMEX (charter)", "Mexico", "mexico-campeche", "Apr 2024", "May 2030", ""),
    ("Gerd", "PPL Pacific Class 400", 400, 2018, "operating", "Foxtrot International", "Côte d'Ivoire", "cote-divoire", "Feb 2026", "Mar 2027", ""),
    ("Gersemi", "PPL Pacific Class 400", 400, 2018, "operating", "PEMEX", "Mexico", "mexico-campeche", "Jan 2024", "May 2030", ""),
    ("Grid", "PPL Pacific Class 400", 400, 2018, "operating", "Halliburton", "Angola", "angola-shelf", "Mar 2026", "Dec 2026", ""),
    ("Groa", "PPL Pacific Class 400", 400, 2018, "stacked", "", "UAE", "uae-stacked", "", "", "Warm stacked"),
    ("Gunnlod", "PPL Pacific Class 400", 400, 2018, "operating", "PVEP-NCS", "Vietnam", "vietnam", "Aug 2026", "Apr 2027", ""),
    ("Hild", "KFELS Super B", 400, 2020, "contracted", "Undisclosed", "Nigeria", "nigeria-shelf", "Feb 2027", "Feb 2028", "Binding LOA"),
    ("Idun", "KFELS Super B Bigfoot", 350, 2013, "operating", "PVEP-HCM", "Vietnam", "vietnam", "Nov 2026", "Mar 2027", ""),
    ("Joro", "GustoMSC CJ50", 350, 2008, "operating", "Undisclosed", "UK", "uk-sns", "Oct 2026", "Jan 2027", ""),
    ("Mist", "KFELS Super B Bigfoot", 350, 2013, "operating", "Sarawak Shell", "Malaysia", "malaysia-sarawak", "Oct 2026", "Dec 2026", ""),
    ("Natt", "PPL Pacific Class 400", 400, 2018, "operating", "SNEPCO (Shell)", "Nigeria", "nigeria-shelf", "Apr 2026", "Aug 2027", ""),
    ("Njord", "PPL Pacific Class 400", 400, 2019, "operating", "PEMEX (charter)", "Mexico", "mexico-campeche", "May 2026", "Apr 2028", ""),
    ("Norve", "PPL Pacific Class 400", 400, 2011, "contracted", "Eni", "Congo", "congo", "Dec 2026", "Aug 2027", ""),
    ("Odin", "KFELS Super B Bigfoot", 350, 2013, "operating", "Undisclosed", "USA (Gulf shelf)", "us-gulf-shelf", "Sep 2026", "Feb 2027", "Cantium contract Apr–Jul 2027"),
    ("Prospector 1", "F&G JU-2000E", 400, 2013, "operating", "ONE-Dyas", "Netherlands", "netherlands", "Dec 2025", "May 2027", ""),
    ("Ran", "KFELS Super A", 400, 2013, "operating", "Eni", "Mexico", "mexico-campeche", "May 2025", "Dec 2027", ""),
    ("Saga", "KFELS Super B Bigfoot", 400, 2018, "operating", "Brunei Shell", "Brunei", "brunei", "Nov 2022", "Apr 2027", ""),
    ("Sif", "F&G JU-3000N", 400, 2013, "operating", "Petronas", "Suriname", "suriname", "Jul 2026", "Jan 2027", ""),
    ("Skald", "KFELS Super B Bigfoot", 400, 2018, "operating", "Vestigo Petroleum", "Malaysia", "malaysia-pen", "May 2026", "Jan 2027", ""),
    ("Thor", "KFELS Super B Bigfoot", 400, 2019, "operating", "PVEP-Cuu Long", "Vietnam", "vietnam", "Aug 2026", "May 2027", ""),
    ("Var", "KFELS Super B Bigfoot", 400, 2024, "stacked", "", "Singapore", "singapore", "", "", "Warm stacked"),
    ("Vali", "KFELS Super B Bigfoot", 400, 2024, "operating", "Mellitah Oil & Gas", "Libya", "libya", "Mar 2025", "Sep 2027", ""),
]:
    nm, design, wd, yr, st, cl, loc, reg, s, e, notes = row
    add(nm, B, "jackup", design, yr, wd, st, cl, loc, reg, s, e, None, notes)

# ---------------- Shelf Drilling (FSR Aug 2025 — now part of ADES; may be stale) ----------------
SH = "shelf"
stale = "From Aug 2025 Shelf Drilling FSR (company since acquired by ADES) — may be out of date"
for row in [
    ("High Island V", "MLT 82-SD-C", 270, "Saudi Aramco", "Saudi Arabia", "saudi", "Jul 2022", "Jul 2030"),
    ("High Island IX", "MLT 82-SD-C", 250, "Saudi Aramco", "Saudi Arabia", "saudi", "Jun 2021", "Jun 2031"),
    ("Harvey H. Ward", "F&G L-780 Mod II", 300, "Saudi Aramco", "Saudi Arabia", "saudi", "", ""),
    ("High Island IV", "MLT 82-SD-C", 270, "Saudi Aramco", "Saudi Arabia", "saudi", "", "Jul 2031"),
    ("Shelf Drilling Odyssey", "F&G JU-3000N", 400, "QatarEnergy LNG", "Qatar", "qatar", "Oct 2022", "Mar 2026"),
    ("Key Manhattan", "MLT 116-C", 350, "Eni", "Italy (Adriatic)", "italy-adriatic", "Nov 2023", "Nov 2026"),
    ("Shelf Drilling Resourceful", "LT Super 116-C", 350, "Eni", "Italy (Adriatic)", "italy-adriatic", "Jan 2025", "Jul 2026"),
    ("Rig 141", "MLT 82-SD-C", 250, "Gempetco", "Egypt (Gulf of Suez)", "egypt-suez", "Feb 2024", "Feb 2027"),
    ("Trident 16", "Modec 300-C38", 300, "Petrobel", "Egypt (Gulf of Suez)", "egypt-suez", "Feb 2025", "Nov 2025"),
    ("Shelf Drilling Chaophraya", "LT Super 116-E", 350, "Chevron", "Thailand", "thailand", "Aug 2022", "Jan 2028"),
    ("Shelf Drilling Enterprise", "BMC Pacific 375", 375, "Undisclosed", "Vietnam", "vietnam", "Oct 2025", "Nov 2025"),
    ("Shelf Drilling Krathong", "LT Super 116-E", 350, "Chevron", "Thailand", "thailand", "Aug 2022", "Sep 2027"),
    ("Shelf Drilling Perseverance", "F&G JU-2000E", 400, "PVEP POC", "Vietnam", "vietnam", "Aug 2024", "Oct 2025"),
    ("C.E. Thornton", "MLT 53-SC", 300, "ONGC", "India (West)", "india-west", "May 2023", "May 2026"),
    ("Compact Driller", "MLT 116-C", 300, "ONGC", "India (West)", "india-west", "May 2023", "May 2026"),
    ("F.G. McClintock", "MLT 53-SC", 300, "ONGC", "India (West)", "india-west", "Feb 2023", "Feb 2026"),
    ("J.T. Angel", "F&G L-780 Mod II", 300, "ONGC", "India (West)", "india-west", "Oct 2025", "Oct 2028"),
    ("Key Singapore", "MLT 116-C", 350, "ONGC", "India (West)", "india-west", "Oct 2023", "Oct 2026"),
    ("Ron Tappmeyer", "MLT 116-C", 300, "ONGC", "India (West)", "india-west", "Jan 2023", "Jan 2026"),
    ("Trident II", "MLT 84-SC Mod", 300, "ONGC", "India (West)", "india-west", "Mar 2024", "Mar 2027"),
    ("Parameswara", "BMC 300-IC", 300, "", "India", "india-west", "", ""),
    ("Shelf Drilling Achiever", "GustoMSC CJ46-X100-D", 350, "Undisclosed", "Nigeria", "nigeria-shelf", "Oct 2024", "Oct 2027"),
    ("Shelf Drilling Mentor", "LT Super 116-E", 350, "Undisclosed", "Nigeria", "nigeria-shelf", "Sep 2024", "Aug 2026"),
    ("Shelf Drilling Scepter", "KFELS Super B", 350, "Chevron", "Nigeria", "nigeria-shelf", "Jun 2023", "Jul 2026"),
    ("Shelf Drilling Tenacious", "BMC Pacific 375", 375, "CABGOC (Chevron)", "Angola", "angola-shelf", "Jan 2022", "Feb 2026"),
    ("Shelf Drilling Victory", "BMC Pacific 375", 375, "", "West Africa", "", "", ""),
    ("Adriatic I", "MLT 116-C", 350, "Undisclosed", "Nigeria", "nigeria-shelf", "Oct 2023", "Feb 2027"),
    ("High Island II", "MLT 82-SD-C", 270, "", "West Africa", "", "", ""),
    ("Main Pass IV", "F&G L-780 Mod II", 300, "Undisclosed", "Nigeria", "nigeria-shelf", "Dec 2024", "Dec 2026"),
    ("Shelf Drilling Barsk", "GustoMSC CJ70-X150-ST", 492, "Equinor", "Norway", "norway-ns", "Nov 2024", "Dec 2026"),
    ("Shelf Drilling Fortress", "F&G JU-3000N", 400, "Undisclosed", "UK", "uk-cns", "Sep 2025", "Dec 2025"),
    ("Shelf Drilling Winner", "F&G JU-3000N", 400, "", "Denmark", "denmark", "", ""),
]:
    nm, design, wd, cl, loc, reg, s, e = row
    add(nm, SH, "jackup", design, None, wd, "unknown", cl, loc, reg, s, e, None, stale)

# ---------------- Odfjell Drilling (company site / Q3 2026 results) ----------------
O = "odfjell"
add("Deepsea Atlantic", O, "semi", "GVA 7500 (harsh)", 2009, None, "operating", "Equinor", "Norway (Johan Sverdrup)", "norway-sverdrup", "2009", "mid 2027", None, "Equinor priced options")
add("Deepsea Aberdeen", O, "semi", "Enhanced GVA 7500 (harsh)", 2014, None, "operating", "Equinor", "Norway", "norway-ns", "Q4 2026", "Q1 2029", None, "Contract ~$373M; Fram Sør project")
add("Deepsea Stavanger", O, "semi", "GVA 7500 (harsh)", 2010, None, "unknown", "", "Norway", "norway-ns", "", "", None, "Owned fleet contracted through at least end-2027 (Q3 2026)")
add("Deepsea Nordkapp", O, "semi", "Moss CS60 ECO MW (harsh)", 2019, None, "operating", "Aker BP", "Norway", "norway-ns", "", "2028", None, "")
add("Deepsea Bergen", O, "semi", "Harsh environment", None, None, "operating", "Vår Energi", "Norway", "norway-ns", "", "early 2031", None, "Four priced one-year options to 2035")
add("Deepsea Yantai", O, "semi", "Frigstad D90 (harsh)", 2019, None, "unknown", "", "", "", "", "", None, "Managed by Odfjell (external fleet)")
add("Deepsea Mira", O, "semi", "Moss CS60E (harsh)", 2019, None, "unknown", "", "", "", "", "", None, "Managed by Odfjell (external fleet)")
add("Hercules", O, "semi", "Harsh environment", 2008, None, "unknown", "", "", "", "", "", None, "Managed by Odfjell (external fleet)")

# ---------------- Stena Drilling (company updates) ----------------
ST = "stena"
add("Stena IceMAX", ST, "drillship", "Samsung (ice class)", 2012, None, "operating", "Undisclosed", "Egypt", "egypt-med", "Feb 2026", "", None, "Egypt campaign with further options")
add("Stena DrillMAX", ST, "drillship", "Samsung", 2007, None, "unknown", "", "", "", "", "", None, "Previously Suriname (Shell / TotalEnergies)")
add("Stena Carron", ST, "drillship", "Samsung", 2008, None, "operating", "Undisclosed", "", "", "", "2026", None, "Committed throughout 2026")
add("Stena Forth", ST, "drillship", "Samsung", 2009, None, "unknown", "", "", "", "", "", None, "")
add("Stena Evolution", ST, "drillship", "Samsung (7th gen)", 2024, 12000, "operating", "Shell", "US Gulf (Sparta)", "us-gulf-deep", "2025", "", None, "Five-year Shell commitment; 20K upgrade")
add("Stena Don", ST, "semi", "Harsh environment", 2001, None, "operating", "Undisclosed", "UK", "uk-cns", "Feb 2026", "", None, "Four-well programme")
add("Stena Spey", ST, "semi", "Harsh environment", 1983, None, "unknown", "", "UK", "uk-cns", "", "", None, "")

# ---------------- Constellation (company releases 2026) ----------------
C = "constellation"
add("Alpha Star", C, "semi", "", None, None, "operating", "Petrobras", "Brazil", "brazil-campos", "Feb 2025", "Dec 2030", None, "Extended Apr 2026")
add("Gold Star", C, "semi", "", None, None, "operating", "Petrobras", "Brazil", "brazil-campos", "Aug 2022", "", None, "Extended Apr 2026")
add("Lone Star", C, "semi", "", None, None, "operating", "Brava Energia", "Brazil", "brazil-campos", "", "", None, "")
add("Atlantic Star", C, "semi", "", None, None, "operating", "Petrobras", "Brazil", "brazil-campos", "", "", None, "")
add("Brava Star", C, "drillship", "", None, None, "operating", "Petrobras", "Brazil (Búzios)", "brazil-santos", "", "Dec 2030", None, "MPD upgrade from 2027")
add("Laguna Star", C, "drillship", "", None, None, "operating", "Petrobras", "Brazil (Roncador)", "brazil-campos", "Oct 2025", "", None, "")
add("Amaralina Star", C, "drillship", "", 2012, None, "operating", "Petrobras", "Brazil", "brazil-santos", "", "", None, "Three-year frontier exploration contract")



# =====================================================================
# ADDITIONAL FLEETS (tier=extended) — limited public data.
# Sourced items cite company news (2026); others are fleet names from
# public sources up to 2025 and are left status=unknown.
# =====================================================================
EXT_START = len(R)
LIM = "Limited public data — fleet membership from public sources; not verified against a current fleet status report"

CO = "cosl"
add("COSLPioneer", CO, "semi", "Harsh environment", 2010, None, "operating", "Vår Energi", "Norway", "norway-ns", "", "", None, "Vår Energi exercised a second option (May 2026)")
add("COSLInnovator", CO, "semi", "GM4-D (harsh)", 2012, None, "operating", "Equinor", "Norway", "norway-ns", "", "", None, "Equinor wildcat 34/10-56 S permit (May 2026)")
add("COSLPromoter", CO, "semi", "GM4-D (harsh)", 2012, None, "operating", "Undisclosed", "Norway", "norway-ns", "", "early 2028", None, "Contracted through early 2028")
add("COSLProspector", CO, "semi", "Semisubmersible", None, None, "unknown", "", "", "", "", "", None, LIM)
add("HYSY 981", CO, "semi", "6th-gen deepwater (CNOOC-owned)", 2011, 9800, "unknown", "CNOOC", "South China Sea", "china-scs", "", "", None, "Approximate — typical operating area. " + LIM)
add("HYSY 982", CO, "semi", "6th-gen deepwater (CNOOC-owned)", 2018, 7500, "unknown", "CNOOC", "South China Sea", "china-scs", "", "", None, "Approximate — typical operating area. " + LIM)
for nm in ["HYSY 941", "HYSY 942", "HYSY 943", "HYSY 944"]:
    add(nm, CO, "jackup", "", None, None, "unknown", "CNOOC", "Bohai Bay", "china-bohai", "", "", None, "Approximate — typical operating area. " + LIM)
for nm in ["COSLGift", "COSLHunter", "COSLSeeker", "COSLCraft", "COSLConfidence"]:
    add(nm, CO, "jackup", "", None, None, "unknown", "", "", "", "", "", None, LIM)

CN = "cnooc"
add("Blue Whale 1", CN, "semi", "Frigstad D90 (CIMC Raffles)", 2017, 12000, "unknown", "", "South China Sea", "china-pearl", "", "", None, "Approximate — typical operating area. " + LIM)
add("Blue Whale 2", CN, "semi", "Frigstad D90 (CIMC Raffles)", 2019, 12000, "unknown", "", "South China Sea", "china-pearl", "", "", None, "Approximate — typical operating area. " + LIM)

AD = "adnoc"
for nm in ["Al Jurf", "Dana"]:
    add(nm, AD, "jackup", "High-spec jackup", None, None, "operating", "ADNOC Offshore", "UAE", "uae", "", "", None, "Newbuild arrived in UAE waters")
for nm in ["Salamah", "Al Saadiyat", "Al Sila", "Ramhan", "Yas"]:
    add(nm, AD, "jackup", "High-spec jackup", None, None, "operating", "ADNOC Offshore", "UAE", "uae", "", "", None, "10-year contract (~$2B for five rigs, 2023)")
for nm in ["Zirku", "Marawah", "Arzanah", "Dalma", "Sir Bu Nair", "Jarnain", "Qarnain", "Butini", "Ghasha", "Al Ghallan", "Al Hail", "Mubarraz", "Das"]:
    add(nm, AD, "jackup", "", None, None, "unknown", "ADNOC Offshore", "UAE", "uae", "", "", None, "Approximate — typical operating area. " + LIM)

AE = "ades"
add("Admarine 511", AE, "jackup", "", None, None, "operating", "Petrobras", "Brazil", "brazil-campos", "", "", None, "Managed by Constellation in Brazil")
add("Admarine 11", AE, "jackup", "", None, None, "unknown", "", "", "", "", "", None, "Ex-VALARIS 54. " + LIM)

VE = "velesto"
add("NAGA 2", VE, "jackup", "Independent-leg cantilever", None, 350, "operating", "Petronas Carigali", "Malaysia", "malaysia-pen", "Feb 2026", "2030", None, "Five-year firm contract")
add("NAGA 3", VE, "jackup", "Independent-leg cantilever", None, None, "operating", "Petronas Carigali", "Malaysia", "malaysia-sarawak", "Nov 2026", "", None, "One firm well plus one option")
add("NAGA 4", VE, "jackup", "Independent-leg cantilever", None, None, "operating", "", "Malaysia", "malaysia-pen", "", "end 2026", None, "Fleet fully contracted to at least end-2026")
add("NAGA 5", VE, "jackup", "Independent-leg cantilever", None, None, "operating", "PTTEP", "Thailand", "thailand", "2025", "", None, "15-well 2025–2026 campaign")
add("NAGA 6", VE, "jackup", "Independent-leg cantilever", None, None, "operating", "Northern Gulf Petroleum", "Gulf of Thailand", "thailand", "Q3 2026", "", None, "Four infill + three exploration wells")
add("NAGA 8", VE, "jackup", "Premium independent-leg cantilever", None, 400, "operating", "Hess (Chevron) Malaysia", "Malaysia (North Malay Basin)", "malaysia-nmb", "Aug 2026", "2028", None, "~$51M integrated contract")

PV = "pvd"
add("PV DRILLING IX", PV, "jackup", "Ex-Noble Highlander", None, None, "operating", "", "Vietnam", "vietnam", "Apr 2026", "", None, "Acquired from Noble; arrived Vung Tau Dec 2025")
add("PV DRILLING X", PV, "jackup", "", None, None, "contracted", "", "Vietnam (from Q2 2027)", "", "Q2 2027", "", None, "Acquisition agreed; recommissioning before service")
for nm in ["PV DRILLING I", "PV DRILLING II", "PV DRILLING III", "PV DRILLING VI"]:
    add(nm, PV, "jackup", "", None, None, "unknown", "", "Vietnam", "vietnam", "", "", None, "Approximate — typical operating area. " + LIM)

EN = "eneos"
add("Hakuryu-14", EN, "jackup", "", None, None, "contracted", "Idemitsu", "Vietnam (Nam Con Son, 2027)", "", "2027", "", None, "Provided with PV Drilling for SV-2X appraisal well")
add("Chikyu", "jamstec", "drillship", "Scientific riser drillship", 2005, 8200, "unknown", "", "Japan (home port Shimizu)", "japan-shimizu", "", "", None, "Scientific drilling vessel. " + LIM)

GZ = "gazprom"
add("Polyarnaya Zvezda", GZ, "semi", "Harsh/ice semisubmersible", 2018, None, "unknown", "Gazprom", "Sea of Okhotsk", "russia-sakhalin", "", "", None, "Approximate — typical operating area. " + LIM)
add("Severnoe Siyanie", GZ, "semi", "Harsh/ice semisubmersible", 2018, None, "unknown", "Gazprom", "Sea of Okhotsk", "russia-sakhalin", "", "", None, "Approximate — typical operating area. " + LIM)
add("Arcticheskaya", GZ, "jackup", "Ice-class jackup", None, None, "unknown", "Gazprom", "Russian Arctic", "russia-pechora", "", "", None, "Approximate — typical operating area. " + LIM)
add("Prirazlomnaya", GZ, "platform", "Ice-resistant fixed platform (drilling)", 2011, None, "operating", "Gazprom Neft", "Pechora Sea", "", "", "", None, "Fixed installation")

ON = "ongc"
for nm in ["Sagar Bhushan", "Sagar Kiran", "Sagar Gaurav", "Sagar Uday", "Sagar Shakti"]:
    add(nm, ON, "jackup", "", None, None, "unknown", "ONGC", "India (West)", "india-west", "", "", None, "Approximate — typical operating area. " + LIM)

VA = "vantage"
add("Platinum Explorer", VA, "drillship", "Ultra-deepwater", 2010, None, "contracted", "Undisclosed", "India", "india-east", "2026", "", None, "Heading to India under ~$260M contract (Feb 2026)")
for nm in ["Topaz Driller", "Emerald Driller", "Sapphire Driller", "Aquamarine Driller"]:
    add(nm, VA, "jackup", "", None, None, "unknown", "", "", "", "", "", None, LIM)

DO = "dolphin"
add("Paul B. Loyd Jr", DO, "semi", "Harsh environment", None, None, "operating", "Undisclosed", "UK North Sea", "uk-cns", "", "2030", None, "LOI that could keep the rig working through 2030 (Apr 2026)")
add("Blackford Dolphin", DO, "semi", "Moored semisubmersible", None, None, "available", "", "", "", "", "", None, "Marketing agreement with Sapura Drilling Asia (Feb 2026)")
add("Borgland Dolphin", DO, "semi", "Harsh environment", None, None, "unknown", "", "", "", "", "", None, LIM)

SA = "saipem"
for nm, typ in [("Santorini", "drillship"), ("Saipem 12000", "drillship"), ("Saipem 10000", "drillship"),
                ("Scarabeo 8", "semi"), ("Scarabeo 9", "semi"), ("Perro Negro 7", "jackup"), ("Perro Negro 8", "jackup")]:
    add(nm, SA, typ, "", None, None, "unknown", "", "", "", "", "", None, LIM)

FO = "foresea"
for nm, typ in [("ODN I", "drillship"), ("ODN II", "drillship"), ("Norbe VI", "drillship"), ("Norbe VIII", "drillship"), ("Norbe IX", "drillship")]:
    add(nm, FO, typ, "", None, None, "unknown", "Petrobras", "Brazil", "brazil-campos", "", "", None, "Approximate — typical operating area. " + LIM)

OT = "others"
add("SSV Victoria", OT, "semi", "Ventura Offshore", None, None, "operating", "Petrobras", "Brazil", "brazil-campos", "", "", None, "Ventura Offshore; Weatherford MPD contract (2026)")
add("Energy Emerger", OT, "jackup", "Northern Offshore", None, None, "operating", "Undisclosed", "Oman", "oman", "Jan 2026", "", None, "Northern Offshore rig")
add("Deepsea Bollsta", "odfjell", "semi", "Moss CS60E (harsh)", None, None, "operating", "Equinor", "Norway", "norway-ns", "", "2028", None, "Northern Ocean-owned, Odfjell-managed; Equinor to 2028")
add("Tidal Action", "constellation", "drillship", "", None, None, "operating", "", "Brazil", "brazil-santos", "", "", None, "Third-party drillship managed by Constellation")

COUNTRY_BY_REGION = {
    "us-gulf": "United States", "mexico": "Mexico", "brazil": "Brazil", "guyana": "Guyana", "suriname": "Suriname",
    "trinidad": "Trinidad and Tobago", "peru": "Peru", "nigeria": "Nigeria", "ghana": "Ghana", "cote-divoire": "Côte d'Ivoire",
    "angola": "Angola", "congo": "Republic of the Congo", "namibia": "Namibia", "egypt": "Egypt", "east-med": "Eastern Mediterranean",
    "romania": "Romania", "libya": "Libya", "italy": "Italy", "croatia": "Croatia", "canaries": "Spain", "norway": "Norway",
    "uk": "United Kingdom", "netherlands": "Netherlands", "denmark": "Denmark", "poland": "Poland", "saudi": "Saudi Arabia",
    "qatar": "Qatar", "uae": "United Arab Emirates", "india": "India", "thailand": "Thailand", "vietnam": "Vietnam",
    "malaysia": "Malaysia", "brunei": "Brunei", "indonesia": "Indonesia", "singapore": "Singapore", "aus": "Australia",
    "china": "China", "japan": "Japan", "russia": "Russia", "oman": "Oman", "kuwait": "Kuwait",
}
COUNTRY_OVERRIDE = {"Thunder Horse": "United States", "Mad Dog": "United States", "Prirazlomnaya": "Russia", "VALARIS MS-1": "Malaysia",
                    "Noble Claus Bachmann": "United Kingdom", "Deepwater Skyros": "Australia"}

def country_for(name, reg):
    if name in COUNTRY_OVERRIDE:
        return COUNTRY_OVERRIDE[name]
    for k, v in COUNTRY_BY_REGION.items():
        if reg.startswith(k):
            return v
    return "Undisclosed"

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def jitter(name):
    h = hashlib.md5(name.encode()).digest()
    return (h[0] / 255 - 0.5) * 0.7, (h[1] / 255 - 0.5) * 0.7

FIELDS = ["id", "name", "operator", "type", "design", "year", "water_depth_ft", "status", "client",
          "location", "country", "contract_start", "contract_end", "dayrate_usd", "notes", "lat", "lon",
          "pos_source", "tier", "imo", "mmsi", "spec_url", "image", "tour_url"]

rows, seen = [], set()
for idx, (name, op, typ, design, yr, wd, st, cl, loc, reg, s, e, rate, notes) in enumerate(R):
    rid = slug(name)
    assert rid not in seen, rid; seen.add(rid)
    lat = lon = ""; src = ""
    if name in FIXED:
        lat, lon = FIXED[name]; src = "fixed"
    elif reg:
        la, lo = REGIONS[reg]; dj = jitter(name)
        lat, lon = round(la + dj[0], 4), round(lo + dj[1], 4); src = "typical" if "typical operating area" in notes else "region"
    spec = ""
    if op == "noble":
        spec = f"https://noblecorp.com/rig/{rid}/"
    rows.append(dict(id=rid, name=name, operator=op, type=typ, design=design, year=yr or "",
                     water_depth_ft=wd or "", status=st, client=cl, location=loc, country=country_for(name, reg),
                     contract_start=s, contract_end=e, dayrate_usd=rate or "", notes=notes,
                     lat=lat, lon=lon, pos_source=src, tier="extended" if idx >= EXT_START else "fsr", imo="", mmsi="", spec_url=spec, image="",
                     tour_url="https://rig-tours.com/" if typ == "jackup" else ""))

with open(ROOT / "data/rigs.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
print(len(rows), "rigs written")
