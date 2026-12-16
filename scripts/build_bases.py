"""Offshore supply bases and helicopter bases: data/bases.json

Helicopter bases are the airports/heliports offshore crews fly from, listed by ICAO code; their exact positions,
names and links come from OurAirports (public domain). Supply bases are the ports offshore supply vessels load at;
those positions are approximate (port area) — correct them here if you know better.

Row: [lat, lon, name, kind, region, code, pos, note, link]   kind = heli | supply   pos = exact | approx
"""
import csv, io, json, pathlib, time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent

HELI = {   # ICAO: (region, note)
    "YPKA": ("Australia — North West Shelf", "Karratha — crew flights to North West Shelf, Pluto, Wheatstone and Gorgon"),
    "YBRM": ("Australia — Browse / Timor Sea", "Broome — crew flights to Browse, Ichthys and Prelude"),
    "YPLM": ("Australia — Exmouth", "Learmonth (Exmouth) — crew flights to Exmouth Sub-basin fields"),
    "YPDN": ("Australia — Timor Sea", "Darwin — crew flights to Bayu-Undan, Ichthys and Timor Sea fields"),
    "YPPH": ("Australia — WA", "Perth — FIFO departures for offshore and mining crews"),
    "NZNP": ("New Zealand — Taranaki", "New Plymouth — crew flights to Māui, Pohokura, Kupe and Maari"),
    "EGPD": ("UK — North Sea", "Aberdeen Dyce — the main North Sea helicopter hub"),
    "EGPB": ("UK — West of Shetland", "Sumburgh — Northern North Sea and West of Shetland"),
    "EGSH": ("UK — Southern North Sea", "Norwich — Southern North Sea gas fields"),
    "EGNJ": ("UK — Southern North Sea", "Humberside — Southern North Sea"),
    "ENZV": ("Norway — North Sea", "Stavanger Sola — main Norwegian North Sea heliport"),
    "ENBR": ("Norway — North Sea", "Bergen Flesland — Troll, Oseberg, Gullfaks area"),
    "ENKB": ("Norway — Norwegian Sea", "Kristiansund — Norwegian Sea fields"),
    "ENBN": ("Norway — Norwegian Sea", "Brønnøysund — Norwegian Sea / Aasta Hansteen"),
    "ENHF": ("Norway — Barents Sea", "Hammerfest — Barents Sea (Goliat, Johan Castberg)"),
    "ENFL": ("Norway — North Sea", "Florø — Northern North Sea"),
    "EKEB": ("Denmark — North Sea", "Esbjerg — Danish North Sea"),
    "EHKD": ("Netherlands — North Sea", "Den Helder — Dutch North Sea"),
    "KHUM": ("USA — Gulf of Mexico", "Houma-Terrebonne — Gulf of Mexico crew flights"),
    "KGAO": ("USA — Gulf of Mexico", "Galliano (South Lafourche) — Gulf of Mexico crew flights"),
    "SBME": ("Brazil — Campos Basin", "Macaé — Campos Basin crew flights"),
    "SBJR": ("Brazil — Santos Basin", "Jacarepaguá (Rio) — Santos Basin pre-salt crew flights"),
    "SBCB": ("Brazil — Campos / Santos", "Cabo Frio — Campos and Santos Basin crew flights"),
    "SYEC": ("Guyana", "Ogle (Georgetown) — Stabroek FPSO crew flights"),
    "SMZO": ("Suriname", "Zorg en Hoop (Paramaribo) — Suriname offshore"),
    "MMCE": ("Mexico — Bay of Campeche", "Ciudad del Carmen — Cantarell and KMZ crew flights"),
    "FOOG": ("Gabon", "Port-Gentil — Gabon offshore"),
    "FNLU": ("Angola", "Luanda — Angola deepwater crew flights"),
    "FNSO": ("Angola", "Soyo — Angola LNG and northern offshore"),
    "DGTK": ("Ghana", "Takoradi — Jubilee and TEN FPSO crew flights"),
    "DNPO": ("Nigeria", "Port Harcourt — Niger Delta offshore"),
    "WBGM": ("Malaysia — Sarawak", "Miri — Sarawak offshore"),
    "WBGB": ("Malaysia — Sarawak", "Bintulu — Sarawak gas fields and MLNG"),
    "WBKL": ("Malaysia — Sabah", "Labuan — Sabah offshore"),
    "WMKE": ("Malaysia — Peninsular", "Kerteh — Terengganu offshore"),
    "VTSH": ("Thailand — Gulf of Thailand", "Songkhla — Gulf of Thailand crew flights"),
    "VVVT": ("Vietnam", "Vung Tau — Cuu Long and Nam Con Son basins"),
    "OMAD": ("UAE", "Al Bateen (Abu Dhabi) — ADNOC offshore crew flights"),
}

SUPPLY = [  # name, lat, lon, region, note
    ("Port Fourchon", 29.11, -90.19, "USA — Gulf of Mexico", "Main Gulf of Mexico deepwater supply port"),
    ("Galveston", 29.31, -94.79, "USA — Gulf of Mexico", ""),
    ("Aberdeen Harbour", 57.14, -2.07, "UK — North Sea", "Main North Sea supply port"),
    ("Peterhead", 57.50, -1.78, "UK — North Sea", ""),
    ("Lerwick", 60.155, -1.14, "UK — West of Shetland", ""),
    ("Great Yarmouth", 52.59, 1.73, "UK — Southern North Sea", ""),
    ("Den Helder", 52.96, 4.78, "Netherlands — North Sea", ""),
    ("Esbjerg", 55.46, 8.43, "Denmark — North Sea", ""),
    ("Dusavik base (Stavanger)", 58.99, 5.69, "Norway — North Sea", ""),
    ("CCB Ågotnes", 60.41, 5.02, "Norway — North Sea", "Coast Center Base, near Bergen"),
    ("Mongstad base", 60.81, 5.03, "Norway — North Sea", ""),
    ("Florø base", 61.60, 5.03, "Norway — North Sea", ""),
    ("Vestbase (Kristiansund)", 63.12, 7.73, "Norway — Norwegian Sea", ""),
    ("Helgelandsbase (Sandnessjøen)", 66.02, 12.62, "Norway — Norwegian Sea", ""),
    ("Polarbase (Hammerfest)", 70.69, 23.62, "Norway — Barents Sea", ""),
    ("Dampier supply base", -20.66, 116.71, "Australia — North West Shelf", ""),
    ("Broome port", -18.00, 122.21, "Australia — Browse", ""),
    ("Darwin Marine Supply Base", -12.49, 130.85, "Australia — Timor Sea", ""),
    ("Port Taranaki (New Plymouth)", -39.056, 174.034, "New Zealand — Taranaki", ""),
    ("Imbetiba (Macaé)", -22.38, -41.77, "Brazil — Campos Basin", ""),
    ("Port of Açu", -21.83, -41.00, "Brazil — Campos Basin", ""),
    ("Guyana Shore Base (Georgetown)", 6.80, -58.17, "Guyana", ""),
    ("Paramaribo port", 5.83, -55.15, "Suriname", ""),
    ("Ciudad del Carmen", 18.65, -91.82, "Mexico — Bay of Campeche", ""),
    ("Dos Bocas", 18.43, -93.18, "Mexico — Tabasco", ""),
    ("Onne (Port Harcourt)", 4.69, 7.17, "Nigeria", ""),
    ("Sonils base (Luanda)", -8.79, 13.25, "Angola", ""),
    ("Port-Gentil", -0.71, 8.78, "Gabon", ""),
    ("Pointe-Noire", -4.79, 11.84, "Republic of the Congo", ""),
    ("Takoradi port", 4.89, -1.74, "Ghana", ""),
    ("Walvis Bay", -22.95, 14.50, "Namibia", ""),
    ("Labuan", 5.28, 115.25, "Malaysia — Sabah", ""),
    ("Kemaman supply base", 4.24, 103.45, "Malaysia — Peninsular", ""),
    ("Bintulu port", 3.27, 113.06, "Malaysia — Sarawak", ""),
    ("Vung Tau", 10.36, 107.07, "Vietnam", ""),
    ("Loyang Offshore Supply Base", 1.375, 103.97, "Singapore", ""),
]

ap = {}
for url in ("https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv", "https://davidmegginson.github.io/ourairports-data/airports.csv"):
    try:
        for r in csv.DictReader(io.StringIO(requests.get(url, timeout=120).text)):
            for code in {r.get("icao_code"), r.get("gps_code"), r.get("ident")}:
                if code in HELI:
                    ap[code] = r
        if ap:
            break
    except Exception as e:
        print("ourairports failed:", url, e)

rows = []
for code, (region, note) in HELI.items():
    r = ap.get(code)
    if not r:
        print("missing", code); continue
    rows.append([round(float(r["latitude_deg"]), 4), round(float(r["longitude_deg"]), 4), r["name"], "heli", region, code + (f" / {r['iata_code']}" if r.get("iata_code") else ""),
                 "exact", note, r.get("wikipedia_link") or f"https://ourairports.com/airports/{r['ident']}/"])
for name, lat, lon, region, note in SUPPLY:
    rows.append([lat, lon, name, "supply", region, "", "approx", note, f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=13/{lat}/{lon}"])
out = {"updated": time.strftime("%Y-%m-%d"), "note": "Helicopter base positions from OurAirports (public domain); supply-base positions are approximate.", "rows": rows}
(ROOT / "data/bases.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print(len(rows), "bases")
