"""Append hand-curated assets to country folders (skips ids that already exist).
Usage: python scripts/add_assets.py   — edit the ROWS list, run, then scripts/build_data.py
Positions are approximate unless pos_source says otherwise; add a source URL where you have one."""
import csv, re, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
FIELDS = ["id","name","type","status","project","operator","owner","field","country","lat","lon","pos_source","start_year","water_depth_m","capacity","notes","sources","url","imo","mmsi"]
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
# country, name, type, status, operator, field, lat, lon, start, notes, sources
ROWS = [
 # Australia — Bass Strait (Gippsland), Otway, BassGas, new projects
 ("Australia","Marlin A","platform","producing","Esso / Woodside","Marlin",-38.23,148.22,"1969","Gippsland Basin gas",""),
 ("Australia","Marlin B","platform","producing","Esso / Woodside","Marlin / Turrum",-38.24,148.24,"1995","",""),
 ("Australia","Snapper","platform","producing","Esso / Woodside","Snapper",-38.20,148.02,"1981","",""),
 ("Australia","Barracouta","platform","unknown","Esso / Woodside","Barracouta",-38.30,147.68,"1969","First Bass Strait platform",""),
 ("Australia","Kingfish A","platform","decommissioning","Esso / Woodside","Kingfish",-38.60,148.18,"1971","Part of Esso's Bass Strait decommissioning program — verify status",""),
 ("Australia","Kingfish B","platform","decommissioning","Esso / Woodside","Kingfish",-38.62,148.30,"1971","Verify status",""),
 ("Australia","Halibut","platform","decommissioning","Esso / Woodside","Halibut",-38.40,148.32,"1970","Verify status",""),
 ("Australia","Mackerel","platform","decommissioning","Esso / Woodside","Mackerel",-38.48,148.43,"1977","Verify status",""),
 ("Australia","Fortescue","platform","decommissioning","Esso / Woodside","Fortescue",-38.41,148.28,"1983","Verify status",""),
 ("Australia","Cobia","platform","decommissioning","Esso / Woodside","Cobia",-38.45,148.27,"1983","Verify status",""),
 ("Australia","Tuna","platform","decommissioning","Esso / Woodside","Tuna",-38.17,148.42,"1979","Verify status",""),
 ("Australia","West Tuna","platform","decommissioning","Esso / Woodside","West Tuna",-38.19,148.38,"1997","Verify status",""),
 ("Australia","Bream A","platform","decommissioning","Esso / Woodside","Bream",-38.53,147.77,"1988","Verify status",""),
 ("Australia","Flounder","platform","decommissioning","Esso / Woodside","Flounder",-38.31,148.45,"1984","Verify status",""),
 ("Australia","Yolla A","platform","producing","Beach Energy","Yolla (BassGas)",-39.82,145.82,"2006","",""),
 ("Australia","Thylacine A","platform","producing","Beach Energy","Thylacine (Otway)",-39.18,142.75,"2007","",""),
 ("Australia","Otway Gas Plant","gas_plant","producing","Beach Energy","",-38.53,142.97,"2007","",""),
 ("Australia","Crux","platform","construction","Shell","Crux",-12.95,124.45,"","Not-normally-manned platform tied back to Prelude FLNG",""),
 ("Australia","Jansz-Io Compression","semi","construction","Chevron","Jansz-Io",-19.95,114.55,"","Floating subsea-compression power and control unit for Gorgon",""),
 ("Australia","Northern Endeavour","fpso","decommissioned","Australian Government (decommissioning)","Laminaria-Corallina",-10.6,126.0,"1999","Government-run decommissioning after operator collapse",""),
 # New Zealand
 ("New Zealand","Umuroa (Tui field)","fpso","decommissioned","Crown (MBIE)","Tui",-39.6,173.33,"2007","Tui field decommissioning completed 30 June 2025","https://www.mbie.govt.nz/building-and-energy/energy-and-natural-resources/tui-project/"),
 # Denmark
 ("Denmark","Tyra","platform","producing","TotalEnergies","Tyra",55.72,4.80,"1984","Redeveloped hub, restarted 2024",""),
 ("Denmark","Dan","platform","producing","TotalEnergies","Dan",55.47,5.13,"1972","",""),
 ("Denmark","Halfdan","platform","producing","TotalEnergies","Halfdan",55.53,5.00,"1999","",""),
 ("Denmark","Gorm","platform","producing","TotalEnergies","Gorm",55.58,4.76,"1981","",""),
 ("Denmark","Harald","platform","producing","TotalEnergies","Harald",56.35,4.27,"1997","",""),
 ("Denmark","South Arne","platform","producing","INEOS","South Arne",55.85,4.23,"1999","",""),
 ("Denmark","Nini","platform","producing","INEOS","Nini",56.68,4.90,"2003","",""),
 ("Denmark","Siri","platform","decommissioning","INEOS","Siri",56.48,4.88,"1999","Verify status",""),
 # Ireland
 ("Ireland","Corrib Gas Terminal (Bellanaboy)","gas_plant","producing","Vermilion Energy","Corrib",54.25,-9.67,"2015","Processes gas from the subsea Corrib field",""),
 ("Ireland","Kinsale Head Alpha","platform","decommissioned","Kinsale Energy","Kinsale Head",51.37,-7.95,"1978","Field ceased 2020; platforms removed",""),
 ("Ireland","Kinsale Head Bravo","platform","decommissioned","Kinsale Energy","Kinsale Head",51.40,-7.90,"1978","",""),
 # Suriname / Guyana / Namibia / Canada / Mexico / Trinidad
 ("Suriname","GranMorgu FPSO","fpso","construction","TotalEnergies","GranMorgu (Block 58)",7.35,-55.65,"","First oil targeted 2028",""),
 ("Guyana","Jaguar","fpso","construction","ExxonMobil","Hammerhead",8.30,-57.40,"","FPSO for ExxonMobil's seventh Guyana project; first oil expected 2029",""),
 ("Namibia","Venus FPSO","fpso","planned","TotalEnergies","Venus",-26.6,13.4,"","Pre-FID development",""),
 ("Canada","Bay du Nord FPSO","fpso","planned","Equinor","Bay du Nord",48.2,-46.0,"","Flemish Pass Basin",""),
 ("Canada","Deep Panuke","platform","decommissioned","Encana","Deep Panuke",43.80,-60.70,"2013","Production ended 2018",""),
 ("Mexico","Akal-C (Cantarell)","platform","producing","Pemex","Cantarell",19.42,-92.03,"1979","Cantarell complex",""),
 ("Mexico","Ku-Maloob-Zaap","platform","producing","Pemex","KMZ",19.62,-92.20,"1981","",""),
 ("Mexico","Trion FPU","semi","construction","Woodside","Trion",25.90,-95.95,"","First oil targeted 2028",""),
 ("Trinidad and Tobago","Atlantic LNG","lng_plant","producing","Atlantic LNG","",10.17,-61.68,"1999","Point Fortin",""),
 ("Trinidad and Tobago","Juniper","platform","producing","bpTT","Juniper",9.97,-60.85,"2017","Not-normally-manned",""),
 # Africa
 ("Angola","Girassol","fpso","producing","TotalEnergies","Girassol",-7.65,11.70,"2001","",""),
 ("Angola","Kizomba A","fpso","producing","ExxonMobil / Azule","Kizomba",-6.95,11.40,"2004","",""),
 ("Angola","Kizomba B","fpso","producing","ExxonMobil / Azule","Kizomba",-6.85,11.35,"2005","",""),
 ("Angola","Greater Plutonio","fpso","producing","Azule Energy","Block 18",-8.05,11.95,"2007","",""),
 ("Angola","PSVM","fpso","producing","Azule Energy","Block 31",-7.80,11.30,"2012","",""),
 ("Mozambique","Coral Norte FLNG","flng","construction","Eni","Coral (Area 4)",-10.60,40.95,"","Second FLNG at Coral; start-up targeted 2028",""),
 ("Mozambique","Mozambique LNG (Afungi)","lng_plant","construction","TotalEnergies","Golfinho-Atum",-10.82,40.53,"","Onshore LNG on the Afungi peninsula",""),
 ("Equatorial Guinea","Serpentina (Zafiro)","fpso","producing","Trident / ExxonMobil","Zafiro",3.80,8.10,"2003","",""),
 ("Equatorial Guinea","EG LNG (Bioko)","lng_plant","producing","EG LNG","Alba / Aseng",3.73,8.73,"2007","",""),
 ("Republic of the Congo","Moho Nord","tlp","producing","TotalEnergies","Moho Nord",-5.10,11.40,"2017","TLP plus floating production unit",""),
 ("Nigeria","Erha","fpso","producing","ExxonMobil","Erha",3.70,4.45,"2006","",""),
 ("Egypt","Damietta LNG","lng_plant","producing","SEGAS","",31.47,31.85,"2005","",""),
 ("Egypt","Egyptian LNG (Idku)","lng_plant","producing","Shell / EGAS","",31.33,30.30,"2005","",""),
 # Mediterranean / Black Sea / Caspian
 ("Israel","Tamar platform","platform","producing","Chevron","Tamar",31.65,34.27,"2013","Off Ashkelon",""),
 ("Romania","Neptun Deep","platform","construction","OMV Petrom / Romgaz","Neptun Deep",43.85,30.85,"","First gas targeted 2027",""),
 ("Azerbaijan","Central Azeri","platform","producing","bp","Azeri-Chirag-Gunashli",40.15,51.00,"2005","",""),
 ("Azerbaijan","Chirag","platform","producing","bp","Azeri-Chirag-Gunashli",40.22,50.95,"1997","",""),
 ("Azerbaijan","Shah Deniz Alpha","platform","producing","bp","Shah Deniz",39.95,50.30,"2006","",""),
 ("Azerbaijan","Shah Deniz Bravo","platform","producing","bp","Shah Deniz",39.97,50.35,"2018","",""),
 ("Azerbaijan","Sangachal Terminal","terminal","producing","bp","",40.18,49.47,"1997","Receives ACG and Shah Deniz oil and gas",""),
 ("Kazakhstan","Kashagan (Island D)","platform","producing","NCOC","Kashagan",46.30,52.00,"2016","Artificial islands, North Caspian",""),
 # Middle East / Asia
 ("Saudi Arabia","Safaniya","platform","producing","Saudi Aramco","Safaniya",28.00,48.90,"1957","World's largest offshore oilfield",""),
 ("Saudi Arabia","Marjan","platform","producing","Saudi Aramco","Marjan",28.20,49.50,"1973","",""),
 ("Qatar","Al Shaheen","platform","producing","North Oil Company","Al Shaheen",26.60,51.90,"1994","",""),
 ("United Arab Emirates","Umm Shaif","platform","producing","ADNOC Offshore","Umm Shaif",25.20,53.30,"1962","",""),
 ("Malaysia","Kikeh FPSO","fpso","producing","Petronas","Kikeh",6.70,115.40,"2007","",""),
 ("Malaysia","Gumusut-Kakap","semi","producing","Shell","Gumusut-Kakap",6.20,115.60,"2014","Semi-submersible FPS",""),
 ("Malaysia","Malikai TLP","tlp","producing","Shell","Malikai",6.00,115.40,"2017","",""),
 ("Philippines","Malampaya platform","platform","producing","Prime Energy","Malampaya",11.05,119.10,"2001","",""),
 ("Thailand","Erawan","platform","producing","PTTEP","Erawan",9.10,101.30,"1981","",""),
 ("Vietnam","Bach Ho","platform","producing","Vietsovpetro","Bach Ho",10.00,108.00,"1986","",""),
 ("China","Penglai 19-3","platform","producing","CNOOC","Penglai 19-3",38.30,120.20,"2002","Bohai Bay",""),
 ("India","KG-D6 onshore terminal","gas_plant","producing","Reliance / bp","KG-D6",16.55,82.20,"2009","Gadimoga",""),
]
added = 0
for (country, name, typ, status, op, field, lat, lon, start, notes, src) in ROWS:
    d = ROOT / "data/countries" / slug(country)
    p = d / "facilities.csv"
    existing = list(csv.DictReader(open(p))) if p.exists() else []
    if any(r["id"] == slug(name) for r in existing):
        continue
    existing.append(dict(id=slug(name), name=name, type=typ, status=status, project="", operator=op, owner="", field=field, country=country,
                         lat=lat, lon=lon, pos_source="approx", start_year=start, water_depth_m="", capacity="", notes=notes, sources=src, url="", imo="", mmsi=""))
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore"); w.writeheader(); w.writerows(existing)
    added += 1
print(added, "assets added")
