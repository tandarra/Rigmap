"""Live grid snapshot for the Energy tab: data/grid_live.json + data/grid_history.json

Runs every ~15 minutes from .github/workflows/grid.yml. For each country / grid it records:
  ts        source timestamp of the reading (UTC, ISO 8601)
  load      demand / load in MW, as the source defines it (see "load_note")
  gen       total generation in MW (the source's total, or the sum of the fuels it lists — see "gen_note")
  fuels     generation by fuel in MW, using the energy map's fuel names. Storage can be negative (charging).
  net_import  net imports in MW (positive = importing, negative = exporting), when the source gives it
  links     interconnector / tie-line flows in MW (positive = into this grid), when given
  regions   sub-regions (e.g. NEM states), when given
  source    {name, url, licence}

Only free public sources are used. Sources that need a key read it from an environment variable
(a GitHub Actions secret) and are skipped quietly when it is missing:
  EIA_API_KEY   US Energy Information Administration Hourly Electric Grid Monitor (US Lower 48)
  EMI_API_KEY   NZ Electricity Authority EMI real-time dispatch API (New Zealand)

If a source fails, the previous reading for that grid is kept and marked stale. No grid is dropped
because one fetch failed. Every request sends an honest User-Agent; nothing is spoofed, and a source
that refuses access is skipped.
"""
import csv, io, json, os, pathlib, re, sys, time, traceback
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIVE = ROOT / "data" / "grid_live.json"
HIST = ROOT / "data" / "grid_history.json"
UA = {"User-Agent": "tandarra-rigmap/1.0 (+https://github.com/tandarra/rigmap)"}
NOW = datetime.now(timezone.utc)
STEP = 15 * 60          # history step (s)
KEEP = 24 * 3600        # history length (s)
S = requests.Session()
S.headers.update(UA)


def log(*a):
    print(*a, flush=True)


def get(url, **kw):
    kw.setdefault("timeout", 40)
    r = S.get(url, **kw)
    r.raise_for_status()
    return r


def iso(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def num(x):
    try:
        if x is None or x == "":
            return None
        v = float(str(x).replace(",", ""))
        return v if v == v else None
    except ValueError:
        return None


def rnd(v):
    return None if v is None else round(v, 1) if abs(v) < 100 else round(v)


def addf(fuels, k, v):
    if v is None:
        return
    fuels[k] = fuels.get(k, 0) + v


def finish(g):
    """Round numbers, drop zero fuels, fill gen from fuels when the source gave no total."""
    # negative output on a non-storage fuel is station auxiliary load, not generation: show it as zero
    f = {k: rnd(v if v > 0 or k == "Storage" else 0) for k, v in (g.get("fuels") or {}).items() if v is not None}
    f = {k: v for k, v in f.items() if abs(v) >= 0.5}
    g["fuels"] = dict(sorted(f.items(), key=lambda kv: -kv[1]))
    if g.get("gen") is None and f:
        g["gen"] = sum(v for v in f.values() if v > 0)
        g.setdefault("gen_note", "Sum of the fuels the source lists (storage discharge counted; charging not subtracted).")
    for k in ("load", "gen", "net_import"):
        if g.get(k) is not None:
            g[k] = rnd(g[k])
    if g.get("links"):
        g["links"] = [{**l, "mw": rnd(l["mw"])} for l in g["links"] if l.get("mw") is not None]
    L, Gn, N = g.get("load"), g.get("gen"), g.get("net_import")
    if L and Gn and N is not None and abs(L - (Gn + N)) > 0.2 * max(L, Gn + N):
        g["check_note"] = (f"These figures don't balance: load {round(L):,} MW vs generation + net imports {round(Gn + N):,} MW. "
                           "The source may still be filling in this interval, or define load differently.")
    return g


# Map centroid for the on-map badge, and the names the energy map's country filter uses.
META = {
    "au-nem": ("NEM — eastern & southern Australia", "Australia", ["Australia"], -33.0, 147.0),
    "au-wem": ("WEM — south-west Western Australia", "Australia", ["Australia"], -31.9, 116.2),
    "gb": ("Great Britain", "United Kingdom", ["United Kingdom", "Wales"], 53.5, -1.8),
    "nz": ("New Zealand", "New Zealand", ["New Zealand"], -40.5, 175.0),
    "us-ciso": ("California (CAISO)", "United States", ["United States of America", "United States"], 37.0, -119.5),
    "us-erco": ("Texas (ERCOT)", "United States", ["United States of America", "United States"], 31.0, -99.0),
    "us-nyis": ("New York (NYISO)", "United States", ["United States of America", "United States"], 42.9, -75.5),
    "us-miso": ("Midcontinent (MISO)", "United States", ["United States of America", "United States"], 41.5, -90.5),
    "ca-on": ("Ontario (IESO)", "Canada", ["Canada"], 46.0, -81.0),
    "ca-ab": ("Alberta (AESO)", "Canada", ["Canada"], 54.0, -114.5),
    "br": ("Brazil (SIN)", "Brazil", ["Brazil"], -14.0, -51.0),
    "dk": ("Denmark", "Denmark", ["Denmark"], 56.0, 9.6),
}
# Energy-Charts (Fraunhofer ISE) countries: code -> (name, filter names, lat, lon)
EC = {
    "de": ("Germany", ["Germany"], 51.1, 10.4), "fr": ("France", ["France"], 46.6, 2.4), "es": ("Spain", ["Spain"], 40.2, -3.6),
    "it": ("Italy", ["Italy"], 42.8, 12.6), "pl": ("Poland", ["Poland"], 52.1, 19.4), "nl": ("Netherlands", ["Netherlands"], 52.2, 5.5),
    "be": ("Belgium", ["Belgium"], 50.6, 4.6), "at": ("Austria", ["Austria"], 47.6, 14.1), "ch": ("Switzerland", ["Switzerland"], 46.8, 8.2),
    "cz": ("Czech Republic", ["Czech Republic", "Czechia"], 49.8, 15.5), "sk": ("Slovakia", ["Slovakia"], 48.7, 19.6),
    "hu": ("Hungary", ["Hungary"], 47.2, 19.4), "ro": ("Romania", ["Romania"], 45.9, 24.9), "bg": ("Bulgaria", ["Bulgaria"], 42.7, 25.3),
    "gr": ("Greece", ["Greece"], 39.3, 22.4), "pt": ("Portugal", ["Portugal"], 39.6, -8.0), "ie": ("Ireland", ["Ireland"], 53.2, -8.0),
    "se": ("Sweden", ["Sweden"], 62.0, 15.5), "no": ("Norway", ["Norway"], 61.5, 9.0), "fi": ("Finland", ["Finland"], 63.5, 26.5),
    "ee": ("Estonia", ["Estonia"], 58.7, 25.5), "lv": ("Latvia", ["Latvia"], 56.9, 24.9), "lt": ("Lithuania", ["Lithuania"], 55.3, 23.9),
    "si": ("Slovenia", ["Slovenia"], 46.1, 14.8), "hr": ("Croatia", ["Croatia"], 45.3, 16.0), "rs": ("Serbia", ["Serbia"], 44.0, 20.9),
    "ba": ("Bosnia and Herzegovina", ["Bosnia and Herzegovina"], 44.2, 17.8), 
    "xk": ("Kosovo", ["Kosovo"], 42.6, 20.9), "lu": ("Luxembourg", ["Luxembourg"], 49.8, 6.1), "cy": ("Cyprus", ["Cyprus"], 35.0, 33.2),
    "md": ("Moldova", ["Moldova"], 47.2, 28.5), "ge": ("Georgia", ["Georgia"], 42.2, 43.5),
}
SRC = {
    "ec": {"name": "Energy-Charts (Fraunhofer ISE), from ENTSO-E and national TSOs", "url": "https://www.energy-charts.info/", "licence": "CC BY 4.0"},
    "aemo": {"name": "AEMO NEMWeb — 5-minute dispatch (DispatchIS)", "url": "https://nemweb.com.au/Reports/Current/DispatchIS_Reports/",
             "licence": "© AEMO — used under AEMO's copyright permissions, with attribution"},
    "aemowa": {"name": "AEMO WA — WEM data", "url": "https://data.wa.aemo.com.au/", "licence": "© AEMO — used under AEMO's copyright permissions, with attribution"},
    "elexon": {"name": "Elexon Insights Solution (BMRS) — FUELINST", "url": "https://bmrs.elexon.co.uk/generation-by-fuel-type", "licence": "BMRS Data Licence (open, attribution)"},
    "caiso": {"name": "California ISO — Today's Outlook", "url": "https://www.caiso.com/todays-outlook", "licence": "Public data, © CAISO"},
    "ercot": {"name": "ERCOT — grid & market conditions dashboards", "url": "https://www.ercot.com/gridmktinfo/dashboards", "licence": "Public data, © ERCOT"},
    "nyiso": {"name": "NYISO — real-time fuel mix & load (MIS)", "url": "https://www.nyiso.com/real-time-dashboard", "licence": "Public data, © NYISO"},
    "miso": {"name": "MISO — real-time data broker", "url": "https://www.misoenergy.org/markets-and-operations/real-time--market-data/real-time-displays/", "licence": "Public data, © MISO"},
    "ieso": {"name": "IESO public reports", "url": "https://www.ieso.ca/power-data", "licence": "Public data, © IESO"},
    "aeso": {"name": "AESO — Current Supply Demand report", "url": "http://ets.aeso.ca/ets_web/ip/Market/Reports/CSDReportServlet", "licence": "Public data, © AESO"},
    "ons": {"name": "ONS — Energia Agora (balanço energético)", "url": "https://www.ons.org.br/paginas/energia-agora/balanco-de-energia", "licence": "Public data, © ONS"},
    "eds": {"name": "Energinet — Energi Data Service (PowerSystemRightNow)", "url": "https://www.energidataservice.dk/tso-electricity/PowerSystemRightNow", "licence": "Free to use with attribution (Energinet)"},
    "eia": {"name": "US EIA — Hourly Electric Grid Monitor", "url": "https://www.eia.gov/electricity/gridmonitor/", "licence": "Public domain (US Government)"},
    "emi": {"name": "NZ Electricity Authority — EMI real-time dispatch", "url": "https://www.emi.ea.govt.nz/", "licence": "CC BY 4.0 (Electricity Authority)"},
}

OUT = {}        # id -> grid dict for this run
SERIES = {}     # id -> list of (epoch, load, gen) for history back-fill
ERR = {}        # id -> error string


def put(gid, g, series=None):
    if g.get("load") is None and g.get("gen") is None and not g.get("fuels"):
        raise ValueError(f"{gid}: source returned no load or generation")
    name, country, names, lat, lon = META[gid] if gid in META else (None,) * 5
    g = {"id": gid, "name": g.pop("name", name), "country": g.pop("country", country), "names": g.pop("names", names),
         "lat": g.pop("lat", lat), "lon": g.pop("lon", lon), **g}
    OUT[gid] = finish(g)
    if series:
        SERIES[gid] = series
    log(f"  {gid}: load={g.get('load')} gen={g.get('gen')} net_import={g.get('net_import')} ts={g.get('ts')} fuels={len(g.get('fuels') or {})}")


def run(label, fn, ids):
    log(f"[{label}]")
    try:
        fn()
    except Exception as e:  # noqa: BLE001 — one failing source must not stop the others
        msg = f"{type(e).__name__}: {e}"[:300]
        log(f"  FAILED: {msg}")
        traceback.print_exc(limit=2)
        for i in ids:
            if i not in OUT:
                ERR[i] = msg


# ---------------------------------------------------------------- Energy-Charts (Europe)
EC_FUEL = [
    (r"pumped storage consumption", "Storage"), (r"pumped storage", "Storage"), (r"battery", "Storage"),
    (r"hydro", "Hydro"), (r"nuclear", "Nuclear"), (r"lignite|hard coal|coal", "Coal"), (r"fossil gas|coal-derived gas|gas", "Gas"),
    (r"oil", "Oil"), (r"geothermal", "Geothermal"), (r"solar", "Solar"), (r"wind", "Wind"), (r"biomass", "Biomass"), (r"waste", "Waste"),
    (r"others|other", "Other"),
]
EC_SKIP = re.compile(r"load|residual|renewable share|cross border|import|export|self-consumption", re.I)


EC_PER_RUN = 13   # Energy-Charts rate-limits bursts, so each run fetches a rotating third of the countries (each refreshes ~every 45 min)


def energy_charts():
    codes = list(EC)
    k = int(NOW.timestamp() // STEP) % max(1, -(-len(codes) // EC_PER_RUN))
    todo = codes[k * EC_PER_RUN:(k + 1) * EC_PER_RUN]
    try:   # countries never fetched yet go first
        have = {g["id"] for g in json.loads(LIVE.read_text()).get("grids", [])}
        todo = [c for c in codes if "eu-" + c not in have][:EC_PER_RUN] or todo
    except Exception:  # noqa: BLE001
        pass
    log("  this run:", ",".join(todo))
    for code in todo:
        name, names, lat, lon = EC[code]
        gid = "eu-" + code
        try:
            r = S.get(f"https://api.energy-charts.info/public_power?country={code}", timeout=40)
            if r.status_code == 429:
                log(f"  429 from Energy-Charts (Retry-After={r.headers.get('Retry-After')}); stopping Energy-Charts for this run")
                break
            r.raise_for_status()
            d = r.json()
            ts = d.get("unix_seconds") or []
            pts = d.get("production_types") or []
            if not ts or not pts:
                raise ValueError("empty")
            by = {p["name"]: p.get("data") or [] for p in pts}
            gens = [(n, v) for n, v in by.items() if not EC_SKIP.search(n)]
            load = by.get("Load") or by.get("Load (incl. self-consumption)") or []
            xb = by.get("Cross border electricity trading") or []
            # TSOs report at different speeds, so the newest intervals are often partial. Use the newest interval where
            # every series that reported in the last 3 hours is present, and load is not an obvious partial value.
            live_series = [v for _, v in gens if any(x is not None for x in v[-12:])]
            def ok(i):
                return all(i < len(v) and v[i] is not None for v in live_series) and (not load or (i < len(load) and load[i] is not None))
            cands = [i for i in range(len(ts) - 1, -1, -1) if ok(i)]
            idx = None
            for i in cands[:8]:
                prev = next((j for j in cands if j < i), None)
                if not load or prev is None or load[i] >= 0.8 * load[prev]:
                    idx = i
                    break
            if idx is None:
                raise ValueError("no complete interval")
            fuels = {}
            for n, v in gens:
                x = v[idx] if idx < len(v) else None
                if x is None:
                    continue
                k = next((f for pat, f in EC_FUEL if re.search(pat, n, re.I)), "Other")
                if re.search(r"consumption|charge\b|\(charge\)|charging", n, re.I) and x > 0:
                    x = -x
                addf(fuels, k, x)
            ser = []
            for i in range(len(ts)):
                gi = sum(v[i] for _, v in gens if i < len(v) and v[i] is not None and v[i] > 0)
                li = load[i] if i < len(load) else None
                if li is not None or gi:
                    ser.append((ts[i], li, gi or None))
            g = {"name": name, "country": name, "names": names, "lat": lat, "lon": lon,
                 "ts": iso(datetime.fromtimestamp(ts[idx], timezone.utc)), "load": load[idx] if load else None, "fuels": fuels,
                 "source": {**SRC["ec"], "url": f"https://www.energy-charts.info/charts/power/chart.htm?l=en&c={code.upper()}"}}
            if xb and idx < len(xb) and xb[idx] is not None:
                g["net_import"] = xb[idx]
                g["net_import_note"] = "Energy-Charts 'cross border electricity trading' (scheduled commercial exchanges)."
            if not load:
                g["load_note"] = "This source gives no load figure for this country."
            else:
                g["load_note"] = "Grid load as reported by the TSO to ENTSO-E (excludes most self-consumption)."
            g["gen_note"] = "Public net generation by fuel; storage charging shown as negative."
            g["lag_note"] = "Energy-Charts data usually runs 1–2 hours behind real time."
            put(gid, g, ser)
        except Exception as e:  # noqa: BLE001
            ERR[gid] = f"{type(e).__name__}: {e}"[:200]
            log(f"  {gid}: FAILED {ERR[gid]}")
        time.sleep(4)


# ---------------------------------------------------------------- Elexon (Great Britain)
GB_FUEL = {"CCGT": "Gas", "OCGT": "Gas", "COAL": "Coal", "OIL": "Oil", "NUCLEAR": "Nuclear", "WIND": "Wind", "NPSHYD": "Hydro",
           "PS": "Storage", "BIOMASS": "Biomass", "OTHER": "Other"}
GB_INT = {"INTFR": "France (IFA)", "INTIFA2": "France (IFA2)", "INTELEC": "France (ElecLink)", "INTIRL": "N. Ireland (Moyle)",
          "INTEW": "Ireland (East-West)", "INTGRNL": "Ireland (Greenlink)", "INTNED": "Netherlands (BritNed)", "INTNEM": "Belgium (Nemo)",
          "INTNSL": "Norway (North Sea Link)", "INTVKL": "Denmark (Viking)"}


def elexon():
    frm, to = iso(NOW - timedelta(hours=25)), iso(NOW + timedelta(minutes=5))
    d = get("https://data.elexon.co.uk/bmrs/api/v1/datasets/FUELINST/stream",
            params={"publishDateTimeFrom": frm, "publishDateTimeTo": to}).json()
    if isinstance(d, dict):
        d = d.get("data") or []
    by = {}
    for r in d:
        by.setdefault(r["startTime"], {})[r["fuelType"]] = num(r.get("generation"))
    if not by:
        raise ValueError("no FUELINST rows")
    times = sorted(by)
    last = times[-1]
    if len(by[last]) < 8 and len(times) > 1:
        last = times[-2]
    row = by[last]
    fuels, links, net = {}, [], 0.0
    for ft, v in row.items():
        if ft in GB_FUEL:
            addf(fuels, GB_FUEL[ft], v)
        elif ft.startswith("INT"):
            links.append({"name": GB_INT.get(ft, ft), "mw": v})
            net += v or 0
    gen = sum(v for v in fuels.values() if v and v > 0)
    ser = []
    for t in times:
        rr = by[t]
        gi = sum(v for k, v in rr.items() if k in GB_FUEL and v and v > 0)
        li = sum(v or 0 for k, v in rr.items())  # generation + net interconnector flows
        ser.append((datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp(), li, gi))
    put("gb", {"ts": last, "load": gen + net, "gen": gen, "net_import": net, "fuels": fuels, "links": sorted(links, key=lambda l: -abs(l["mw"] or 0)),
               "load_note": "Transmission demand = transmission-metered generation + net interconnector imports (like Elexon's INDO). Excludes embedded (distribution-connected) solar and wind.",
               "gen_note": "Transmission-metered generation only (FUELINST). Rooftop and most embedded solar/wind is not included, so GB solar shows as 0 here.",
               "source": SRC["elexon"]}, ser)


# ---------------------------------------------------------------- AEMO NEM (eastern Australia)
NEM_TZ = timezone(timedelta(hours=10))   # NEM market time: AEST all year


def mms_tables(text):
    """Parse an AEMO MMS CSV (I = header, D = data rows) into {TABLE: [dict, ...]}."""
    out, hdr = {}, {}
    for r in csv.reader(io.StringIO(text)):
        if len(r) < 4:
            continue
        key = f"{r[1]}.{r[2]}"
        if r[0] == "I":
            hdr[key] = r[4:]
        elif r[0] == "D" and key in hdr:
            out.setdefault(key, []).append(dict(zip(hdr[key], r[4:])))
    return out


def nemweb_latest(folder, pattern):
    import zipfile
    idx = get(f"https://nemweb.com.au/Reports/Current/{folder}/").text
    files = sorted(set(re.findall(pattern, idx)))
    if not files:
        raise ValueError(f"no files in {folder}")
    z = zipfile.ZipFile(io.BytesIO(get(f"https://nemweb.com.au/Reports/Current/{folder}/{files[-1]}").content))
    return files[-1], z.read(z.namelist()[0]).decode("utf-8", "replace")


NEM_IC = {"N-Q-MNSP1": "Terranora (NSW–QLD)", "NSW1-QLD1": "QNI (NSW–QLD)", "VIC1-NSW1": "VIC–NSW", "V-SA": "Heywood (VIC–SA)",
          "V-S-MNSP1": "Murraylink (VIC–SA)", "NSW1-SA1": "EnergyConnect (NSW–SA)", "T-V-MNSP1": "Basslink (TAS–VIC)"}


NEM_SRC_FUEL = [(r"black coal|brown coal|coal", "Coal"), (r"natural gas|coal seam|gas|ethane|methane", "Gas"), (r"diesel|fuel oil|kerosene|oil", "Oil"),
                (r"hydro|water", "Hydro"), (r"wind", "Wind"), (r"solar", "Solar"), (r"battery|storage", "Storage"),
                (r"bagasse|biomass|wood|landfill|sewage|biogas|bio", "Biomass")]


def nem_fuel_mix():
    """Unit SCADA output from the latest Dispatch_SCADA file, grouped by each unit's energy source in AEMO's CDEII generator list."""
    idx = get("https://nemweb.com.au/Reports/Current/CDEII/").text
    files = sorted(set(re.findall(r"CO2EII_AVAILABLE_GENERATORS[^\"<>]*?\.(?:CSV|csv|zip|ZIP)", idx)))
    if not files:
        raise ValueError("no CDEII generator list")
    raw = get("https://nemweb.com.au/Reports/Current/CDEII/" + files[-1]).content
    if raw[:2] == b"PK":
        import zipfile
        z = zipfile.ZipFile(io.BytesIO(raw))
        raw = z.read(z.namelist()[0])
    t = mms_tables(raw.decode("utf-8", "replace"))
    gens = next(iter(t.values()), [])
    src = {}
    for r in gens:
        duid = r.get("DUID") or r.get("GENSETID")
        es = r.get("CO2E_ENERGY_SOURCE") or ""
        if duid:
            src[duid] = (next((f for pat, f in NEM_SRC_FUEL if re.search(pat, es, re.I)), "Other"), r.get("REGIONID", ""))
    log(f"  CDEII {files[-1]}: {len(src)} units; sample {list(src.items())[:3]}")
    name, text = nemweb_latest("Dispatch_SCADA", r"PUBLIC_DISPATCHSCADA_\d{12}_\d+\.zip")
    scada = mms_tables(text).get("DISPATCH.UNIT_SCADA", [])
    fuels, unmapped, n = {}, 0.0, 0
    for r in scada:
        v = num(r.get("SCADAVALUE"))
        if v is None:
            continue
        f = src.get(r.get("DUID"))
        if f:
            addf(fuels, f[0], v)
            n += 1
        else:
            unmapped += v
    log(f"  SCADA {name}: {len(scada)} rows, {n} mapped, unmapped {unmapped:.0f} MW")
    if unmapped > 0.5:
        addf(fuels, "Other", unmapped)
    return fuels, unmapped


def aemo_nem():
    name, text = nemweb_latest("DispatchIS_Reports", r"PUBLIC_DISPATCHIS_\d{12}_\d+\.zip")
    t = mms_tables(text)
    rs = [r for r in t.get("DISPATCH.REGIONSUM", []) if r.get("INTERVENTION", "0") == "0"]
    if not rs:
        raise ValueError(f"no REGIONSUM rows in {name}")
    price = {r["REGIONID"]: num(r.get("RRP")) for r in t.get("DISPATCH.PRICE", []) if r.get("INTERVENTION", "0") == "0"}
    regions, L, G = [], 0.0, 0.0
    for r in sorted(rs, key=lambda r: r["REGIONID"]):
        load, gen, ni = num(r.get("TOTALDEMAND")), num(r.get("DISPATCHABLEGENERATION")), num(r.get("NETINTERCHANGE"))
        regions.append({"id": r["REGIONID"].rstrip("1"), "load": rnd(load), "gen": rnd(gen), "net_import": rnd(-ni) if ni is not None else None,
                        "price": price.get(r["REGIONID"])})
        L += load or 0
        G += gen or 0
    ts = datetime.strptime(rs[0]["SETTLEMENTDATE"].strip('"'), "%Y/%m/%d %H:%M:%S").replace(tzinfo=NEM_TZ)
    links = [{"name": NEM_IC.get(r["INTERCONNECTORID"], r["INTERCONNECTORID"]), "mw": num(r.get("METEREDMWFLOW") or r.get("MWFLOW")),
              "note": "positive = flow from the first-named region to the second"}
             for r in t.get("DISPATCH.INTERCONNECTORRES", []) if r.get("INTERVENTION", "0") == "0"]
    g = {"ts": iso(ts), "load": L, "gen": G, "net_import": 0, "islanded": True, "fuels": {}, "regions": regions, "price_unit": "A$/MWh",
         "load_note": "Operational demand (TOTALDEMAND) summed over the five NEM regions. Rooftop solar is behind the meter and not counted, so midday demand looks low.",
         "gen_note": "Dispatchable (scheduled + semi-scheduled) generation from AEMO's 5-minute dispatch.",
         "net_import_note": "The NEM has no links to other grids; regional net flows are shown per region (+ = importing from neighbours).",
         "source": {**SRC["aemo"], "url": "https://nemweb.com.au/Reports/Current/DispatchIS_Reports/"}}
    try:
        fuels, unm = nem_fuel_mix()
        if sum(v for v in fuels.values() if v > 0) > 0.5 * G:
            g["fuels"] = fuels
            g["fuel_note"] = ("Fuel split: each unit's 5-minute SCADA output grouped by its energy source in AEMO's CDEII generator list. "
                              + (f"{round(unm)} MW from units not in that list is shown as Other. " if unm > 0.5 else "")
                              + "Totals can differ a little from dispatch generation.")
    except Exception as e:  # noqa: BLE001
        log("  NEM fuel mix failed:", e)
    if links:
        g["internal_links"] = [{**l, "mw": rnd(l["mw"])} for l in links if l["mw"] is not None]
    put("au-nem", g)


# ---------------------------------------------------------------- AEMO WEM (south-west WA)
def aemo_wem():
    tried = []
    for url in ("https://data.wa.aemo.com.au/public/infographic/neartime/pulse.csv",
                "https://data.wa.aemo.com.au/public/infographic/generation.csv"):
        try:
            r = get(url, timeout=30)
            log(f"  {url}: {r.status_code} {r.text[:400]!r}")
            rows = list(csv.DictReader(io.StringIO(r.text)))
            if not rows:
                continue
            log("  columns:", list(rows[0].keys()))
            def pick(row, *names):
                for n in names:
                    for k in row:
                        if k.strip().upper() == n:
                            return num(row[k])
                return None
            def when(row):
                for k in row:
                    if k.strip().upper() in ("TRADING_DAY_INTERVAL", "TRADING_INTERVAL", "DISPATCH_INTERVAL"):
                        try:
                            return datetime.fromisoformat(row[k].strip().replace(" ", "T")).replace(tzinfo=timezone(timedelta(hours=8)))
                        except ValueError:
                            pass
                return None
            act = [r_ for r_ in rows if pick(r_, "ACTUAL_TOTAL_GENERATION", "TOTAL_GENERATION") is not None and when(r_)]
            if not act:
                continue
            last = max(act, key=when)
            gen = pick(last, "ACTUAL_TOTAL_GENERATION", "TOTAL_GENERATION")
            nsg = pick(last, "ACTUAL_NSG", "NON_SCHEDULED_GENERATION", "ACTUAL_NON_SCHEDULED_GENERATION")
            sg = pick(last, "ACTUAL_SG", "SCHEDULED_GENERATION", "ACTUAL_SCHEDULED_GENERATION")
            ser = [(when(x).timestamp(), None, pick(x, "ACTUAL_TOTAL_GENERATION", "TOTAL_GENERATION")) for x in act]
            g = {"ts": iso(when(last)), "load": gen, "interval_min": 30, "islanded": True, "gen": gen, "net_import": 0, "fuels": {},
                 "load_note": "The WEM is an islanded grid with no interconnectors, so load equals generation (excluding rooftop solar, which is behind the meter).",
                 "gen_note": "Total sent-out generation from AEMO WA's near-real-time feed. No fuel split in this feed.",
                 "source": SRC["aemowa"]}
            if sg is not None or nsg is not None:
                g["gen_split"] = {"Scheduled": rnd(sg if sg is not None else gen - nsg), "Non-scheduled (mostly wind & solar farms)": rnd(nsg)}
            put("au-wem", g, ser)
            return
        except Exception as e:  # noqa: BLE001
            tried.append(f"{url}: {e}")
            log(f"  {url}: {e}")
    raise RuntimeError("; ".join(tried) or "no usable WEM feed")


# ---------------------------------------------------------------- CAISO
CA_FUEL = {"solar": "Solar", "wind": "Wind", "geothermal": "Geothermal", "biomass": "Biomass", "biogas": "Biomass", "small hydro": "Hydro",
           "coal": "Coal", "nuclear": "Nuclear", "natural gas": "Gas", "large hydro": "Hydro", "batteries": "Storage", "other": "Other"}


def caiso():
    la = ZoneInfo("America/Los_Angeles")
    fs = list(csv.DictReader(io.StringIO(get("https://www.caiso.com/outlook/current/fuelsource.csv").text)))
    dm = list(csv.DictReader(io.StringIO(get("https://www.caiso.com/outlook/current/demand.csv").text)))
    today = datetime.now(la).date()
    def t(s):
        h, m = map(int, s.strip().split(":")[:2])
        return datetime(today.year, today.month, today.day, h % 24, m, tzinfo=la)
    fs = [r for r in fs if r.get("Time") and any(num(v) is not None for k, v in r.items() if k != "Time")]
    loadby = {r["Time"]: num(r.get("Current demand")) for r in dm if r.get("Time") and num(r.get("Current demand")) is not None}
    last = fs[-1]
    fuels = {}
    for k, v in last.items():
        if k and k.strip().lower() in CA_FUEL:
            addf(fuels, CA_FUEL[k.strip().lower()], num(v))
    imp = num(last.get("Imports"))
    load = loadby.get(last["Time"]) or (list(loadby.values())[-1] if loadby else None)
    ser = []
    for r in fs:
        gi = sum(num(v) or 0 for k, v in r.items() if k and k.strip().lower() in CA_FUEL and (num(v) or 0) > 0)
        ser.append((t(r["Time"]).timestamp(), loadby.get(r["Time"]), gi))
    put("us-ciso", {"ts": iso(t(last["Time"])), "load": load, "net_import": imp, "fuels": fuels,
                    "load_note": "CAISO 'current demand' for its balancing area.",
                    "gen_note": "In-area generation by source; batteries negative when charging.", "source": SRC["caiso"]}, ser)


# ---------------------------------------------------------------- ERCOT
ER_FUEL = {"coal and lignite": "Coal", "natural gas": "Gas", "nuclear": "Nuclear", "solar": "Solar", "wind": "Wind", "hydro": "Hydro",
           "power storage": "Storage", "other": "Other", "coal": "Coal", "gas": "Gas"}


def ercot():
    fm = get("https://www.ercot.com/api/1/services/read/dashboards/fuel-mix.json").json()
    data = fm.get("data") or {}
    days = sorted(data.keys())
    if not days:
        raise ValueError("no fuel-mix data; keys=" + ",".join(fm.keys()))
    ivs = data[days[-1]]
    tlast = sorted(ivs.keys())[-1]
    log("  ERCOT last interval:", tlast, json.dumps(ivs[tlast])[:400])
    fuels = {}
    for k, v in ivs[tlast].items():
        if "charging" in k.lower():   # 'Power Storage' is already the net of charging and discharging
            continue
        addf(fuels, ER_FUEL.get(k.lower().strip(), "Other"), num(v.get("gen") if isinstance(v, dict) else v))
    ts = datetime.fromisoformat(tlast)
    load, dser = None, []
    try:
        sd = get("https://www.ercot.com/api/1/services/read/dashboards/supply-demand.json").json()
        rows = [r for r in (sd.get("data") or []) if num(r.get("demand")) is not None and r.get("timestamp")]
        rows = [r for r in rows if datetime.fromisoformat(r["timestamp"]) <= datetime.now(timezone.utc)]
        if rows:
            load = num(rows[-1]["demand"])
            dser = [(datetime.fromisoformat(r["timestamp"]).timestamp(), num(r["demand"]), None) for r in rows]
    except Exception as e:  # noqa: BLE001
        log("  ERCOT supply-demand failed:", e)
    ser = []
    for day in days[-2:]:
        for tt, row in data[day].items():
            gi = sum((num(v.get("gen") if isinstance(v, dict) else v) or 0) for v in row.values())
            ser.append((datetime.fromisoformat(tt).timestamp(), None, gi))
    ser += dser
    put("us-erco", {"ts": iso(ts), "load": load, "fuels": fuels, "net_import": None,
                    "load_note": "ERCOT system demand.", "gen_note": "Generation by fuel from ERCOT's fuel-mix dashboard; storage negative when charging. ERCOT has only small DC ties to other grids.",
                    "source": SRC["ercot"]}, ser)


# ---------------------------------------------------------------- NYISO
NY_FUEL = {"dual fuel": "Gas", "natural gas": "Gas", "nuclear": "Nuclear", "other fossil fuels": "Oil", "other renewables": "Biomass",
           "wind": "Wind", "hydro": "Hydro", "solar": "Solar"}


def nyiso():
    ny = ZoneInfo("America/New_York")
    day = datetime.now(ny).strftime("%Y%m%d")
    fm = list(csv.DictReader(io.StringIO(get(f"http://mis.nyiso.com/public/csv/rtfuelmix/{day}rtfuelmix.csv").text)))
    ld = list(csv.DictReader(io.StringIO(get(f"http://mis.nyiso.com/public/csv/pal/{day}pal.csv").text)))
    def t(s):
        return datetime.strptime(s.strip(), "%m/%d/%Y %H:%M:%S").replace(tzinfo=ny)
    tcol = next(k for k in fm[0] if "Time Stamp" in k)
    by = {}
    for r in fm:
        by.setdefault(r[tcol], {})[r.get("Fuel Category", "").strip().lower()] = num(r.get("Gen MW"))
    lt = next(k for k in ld[0] if "Time Stamp" in k)
    loads = {}
    for r in ld:
        loads[r[lt]] = loads.get(r[lt], 0) + (num(r.get("Load")) or 0)
    last = sorted(by, key=t)[-1]
    fuels = {}
    for k, v in by[last].items():
        addf(fuels, NY_FUEL.get(k, "Other"), v)
    lk = sorted(loads, key=t)
    load = loads.get(last) or (loads[lk[-1]] if lk else None)
    ser = [(t(k).timestamp(), loads.get(k), sum(v or 0 for v in by[k].values())) for k in sorted(by, key=t)]
    put("us-nyis", {"ts": iso(t(last)), "load": load, "fuels": fuels,
                    "net_import": (load - sum(v for v in fuels.values() if v > 0)) if load else None,
                    "net_import_note": "Computed: load minus in-state generation.",
                    "load_note": "Sum of NYISO zonal real-time actual load.", "gen_note": "NYISO real-time fuel mix ('other fossil fuels' shown as oil, 'other renewables' as biomass).",
                    "source": SRC["nyiso"]}, ser)


# ---------------------------------------------------------------- MISO
def miso():
    u = "https://public-api.misoenergy.org/api/"
    fm = get(u + "FuelMix").json()
    fuels, ts = {}, None
    for f in (fm.get("Fuel") or {}).get("Type", []):
        k = {"Coal": "Coal", "Natural Gas": "Gas", "Nuclear": "Nuclear", "Wind": "Wind", "Solar": "Solar", "Hydro": "Hydro", "Storage": "Storage"}.get(f.get("CATEGORY"), "Other")
        addf(fuels, k, num(f.get("ACT")))
        ts = ts or f.get("INTERVALEST")
    if not fuels:
        log("  MISO fuel mix sample:", json.dumps(fm)[:400])
    load, ser = None, []
    try:
        tl = get(u + "RealTimeTotalLoad").json()
        info = tl.get("LoadInfo") or {}
        pts = info.get("FiveMinTotalLoad") or []
        log("  MISO load ref:", info.get("RefId"), json.dumps(pts[-1:])[:200])
        if pts:
            last = pts[-1].get("Load") or pts[-1]
            load = num(last.get("Value"))
    except Exception as e:  # noqa: BLE001
        log("  MISO load failed:", e)
    imp = None
    try:
        it = get(u + "Interchange/GetNai/Imports").json()
        log("  MISO NAI:", json.dumps(it)[:200])
        rec = it[-1] if isinstance(it, list) and it else it
        imp = num(rec.get("Value")) if isinstance(rec, dict) else None
    except Exception as e:  # noqa: BLE001
        log("  MISO NAI failed:", e)
    try:
        tsu = iso(datetime.strptime(ts, "%Y-%m-%d %I:%M:%S %p").replace(tzinfo=timezone(timedelta(hours=-5))))  # MISO 'EST' (no DST)
    except Exception:  # noqa: BLE001
        tsu = iso(NOW)
    put("us-miso", {"ts": tsu, "load": load, "fuels": fuels, "net_import": imp,
                    "net_import_note": "MISO net actual interchange (imports positive)." if imp is not None else None,
                    "load_note": "MISO five-minute total load.", "gen_note": "MISO real-time fuel mix.", "source": SRC["miso"]}, ser)


# ---------------------------------------------------------------- IESO (Ontario)
def ieso():
    import xml.etree.ElementTree as ET
    def strip(x):
        for el in x.iter():
            el.tag = el.tag.split("}")[-1]
        return x
    root = strip(ET.fromstring(get("https://reports-public.ieso.ca/public/GenOutputCapability/PUB_GenOutputCapability.xml", timeout=60).content))
    date = root.findtext(".//Date")
    totals = {}
    for gen in root.iter("Generator"):
        fuel = (gen.findtext("FuelType") or "").upper()
        for o in gen.iter("Output"):
            h, e = num(o.findtext("Hour") or o.findtext("OutputHour")), num(o.findtext("EnergyMW"))
            if h is not None and e is not None:
                totals.setdefault(int(h), {}).setdefault(fuel, 0)
                totals[int(h)][fuel] += e
    if not totals:
        log("  IESO XML sample:", get("https://reports-public.ieso.ca/public/GenOutputCapability/PUB_GenOutputCapability.xml").text[:1500])
        raise ValueError("no generator output rows")
    hr = max(totals)
    m = {"NUCLEAR": "Nuclear", "GAS": "Gas", "HYDRO": "Hydro", "WIND": "Wind", "SOLAR": "Solar", "BIOFUEL": "Biomass", "OTHER": "Other"}
    fuels = {}
    for k, v in totals[hr].items():
        addf(fuels, m.get(k, "Other"), v)
    # IESO hours are Eastern Standard Time all year (hour ending)
    t0 = datetime.fromisoformat(date).replace(tzinfo=timezone(timedelta(hours=-5))) + timedelta(hours=hr)
    t_rt = None
    load = None
    try:   # 5-minute real-time totals (current hour)
        rt = strip(ET.fromstring(get("https://reports-public.ieso.ca/public/RealtimeTotals/PUB_RealtimeTotals.xml").content))
        dd, hh = rt.findtext(".//DeliveryDate"), num(rt.findtext(".//DeliveryHour"))
        vals, names = [], set()
        for iv in rt.iter("IntervalEnergy"):
            got = {}
            for mq in iv.iter("MQ"):
                nm = (mq.findtext("MarketQuantity") or "").strip()
                names.add(nm)
                got[nm.lower()] = num(mq.findtext("EnergyMW"))
            v = next((got[k] for k in got if "ontario demand" in k), None)
            if v is not None:
                vals.append((num(iv.findtext("Interval")), v))
        log("  IESO RealtimeTotals quantities:", sorted(names))
        log("  IESO RealtimeTotals:", dd, hh, vals[-3:], "" if vals else ET.tostring(rt)[:800])
        if vals and dd and hh:
            load = vals[-1][1]
            t_rt = datetime.fromisoformat(dd).replace(tzinfo=timezone(timedelta(hours=-5))) + timedelta(hours=hh - 1, minutes=5 * (vals[-1][0] or 12))
    except Exception as e:  # noqa: BLE001
        log("  IESO RealtimeTotals failed:", e)
    try:
        rz = [] if load is not None else get("https://reports-public.ieso.ca/public/RealtimeDemandZonal/PUB_RealtimeDemandZonal.csv").text.splitlines()
        log("  IESO realtime zonal head:", rz[:4], rz[-2:])
        hdr = next((l.split(",") for l in rz if l.lower().startswith("date,")), None)
        rows = [l.split(",") for l in rz if re.match(r"^\d{4}-\d{2}-\d{2},", l)]
        if hdr and rows:
            col = next(i for i, h in enumerate(hdr) if "ontario" in h.lower())
            hcol = next(i for i, h in enumerate(hdr) if h.strip().lower() == "hour")
            hour_rows = [r for r in rows if r[0] == date and int(r[hcol]) == hr and num(r[col]) is not None]
            if hour_rows:
                load = sum(num(r[col]) for r in hour_rows) / len(hour_rows)
    except Exception as e:  # noqa: BLE001
        log("  IESO realtime zonal failed:", e)
    try:
        dm = [] if load is not None else get("https://reports-public.ieso.ca/public/Demand/PUB_Demand.csv").text.splitlines()
        rows = [l.split(",") for l in dm if re.match(r"^\d{4}-\d{2}-\d{2},", l)]
        log("  IESO demand last rows:", rows[-2:])
        for r in rows:
            if r[0] == date and int(r[1]) == hr:
                load = num(r[3])   # Date,Hour,Market Demand,Ontario Demand
    except Exception as e:  # noqa: BLE001
        log("  IESO demand failed:", e)
    ser = [((datetime.fromisoformat(date).replace(tzinfo=timezone(timedelta(hours=-5))) + timedelta(hours=h)).timestamp(), None,
            sum(v for v in totals[h].values() if v > 0)) for h in sorted(totals)]
    put("ca-on", {"ts": iso(t_rt or t0), "load": load, "fuels": fuels, "gen_ts": iso(t0),
                  "net_import": (load - sum(v for v in fuels.values() if v > 0)) if load else None,
                  "net_import_note": "Computed: Ontario demand minus transmission-connected generation — approximate (includes losses, embedded generation, and the time gap between the two figures).",
                  "load_note": "IESO Ontario demand — latest 5-minute real-time value (hourly value if the real-time report is unavailable).", "gen_note": "Transmission-connected generator output for the latest completed hour; IESO publishes generator output hourly, so it can be up to an hour older than the load figure.",
                  "source": SRC["ieso"]}, ser)


# ---------------------------------------------------------------- AESO (Alberta)
def aeso():
    html = get("http://ets.aeso.ca/ets_web/ip/Market/Reports/CSDReportServlet").text
    txt = re.sub(r"<[^>]+>", "|", html)
    txt = re.sub(r"\|\s*\|+", "|", re.sub(r"&nbsp;", " ", txt))
    def val(label):
        m = re.search(re.escape(label) + r"[^|]*\|\s*(-?[\d,]+)", txt, re.I)
        return num(m.group(1)) if m else None
    load = val("Alberta Internal Load (AIL)")
    ni = val("Net Actual Interchange")
    gen = val("Alberta Total Net Generation")
    m = re.search(r"Last Update\s*:\s*([^|]+)", txt)
    ts = iso(NOW)
    if m:
        try:
            ts = iso(datetime.strptime(m.group(1).strip(), "%b %d, %Y %H:%M").replace(tzinfo=ZoneInfo("America/Edmonton")))
        except ValueError:
            log("  AESO time parse:", m.group(1))
    fuels, seen = {}, set()
    AB = {"WIND": "Wind", "SOLAR": "Solar", "HYDRO": "Hydro", "ENERGY STORAGE": "Storage", "COMBINED CYCLE": "Gas", "SIMPLE CYCLE": "Gas",
          "GAS FIRED STEAM": "Gas", "COGENERATION": "Gas", "DUAL FUEL": "Gas", "GAS": "Gas", "COAL": "Coal", "BIOMASS AND OTHER": "Biomass", "OTHER": "Other"}
    for f, tng in re.findall(r"\|\s*([A-Z][A-Z &]+?)\s*\|\s*-?[\d,]+\s*\|\s*(-?[\d,]+)\s*\|", txt):
        if f in AB and f not in seen:
            seen.add(f)
            addf(fuels, AB[f], num(tng))
    sec = None
    links = []
    for name in ("British Columbia", "Montana", "Saskatchewan"):
        v = val(name)
        if v is not None:
            links.append({"name": name, "mw": -v})  # AESO: positive = export
    log(f"  AESO parsed load={load} gen={gen} ni={ni} fuels={fuels} links={links}")
    if len(seen) < 4:
        log("  AESO text sample:", txt[:2500])
    if load is None:
        log("  AESO text sample:", txt[:1500])
        raise ValueError("could not read AIL")
    put("ca-ab", {"ts": ts, "load": load, "gen": gen, "fuels": fuels, "net_import": -ni if ni is not None else None, "links": links,
                  "load_note": "Alberta Internal Load (AIL).", "gen_note": "Total net generation (TNG) by fuel.", "source": SRC["aeso"]})


# ---------------------------------------------------------------- ONS (Brazil)
ONS_SUB = {"sudesteECentroOeste": "SE/CO", "sul": "S", "nordeste": "NE", "norte": "N"}
ONS_FUEL = {"hidraulica": "Hydro", "termica": "Thermal", "eolica": "Wind", "nuclear": "Nuclear", "solar": "Solar", "mmgd": "Solar",
            "itaipu50HzBrasil": "Hydro", "itaipu60Hz": "Hydro"}


def ons():
    d = get("https://integra.ons.org.br/api/energiaagora/GetBalancoEnergetico/null").json()
    log("  ONS internacional:", json.dumps(d.get("internacional"))[:300], "intercambio:", json.dumps(d.get("intercambio"))[:300])
    fuels, regions, links = {}, [], []
    load = gen = 0.0
    dist = 0.0
    for sub, short in ONS_SUB.items():
        s = d.get(sub) or {}
        gt = s.get("geracao") or {}
        for k, v in gt.items():
            if k in ONS_FUEL:
                addf(fuels, ONS_FUEL[k], num(v))
        dist += num(gt.get("mmgd")) or 0
        l, g = num(s.get("cargaVerificada")), num(gt.get("total"))
        imp, exp = num(s.get("importacao")), num(s.get("exportacao"))
        regions.append({"id": short, "load": rnd(l), "gen": rnd(g), "net_import": rnd((imp or 0) - (exp or 0)) if imp is not None or exp is not None else None})
        load += l or 0
        gen += g or 0
    for k, v in (d.get("internacional") or {}).items():
        v = num(v.get("valor") if isinstance(v, dict) else v)
        if v is not None:
            links.append({"name": {"paraguai": "Paraguay", "uruguai": "Uruguay"}.get(k.lower(), k.capitalize()), "mw": v})
    ts = d.get("Data")
    try:
        tsu = iso(datetime.fromisoformat(ts))
    except Exception:  # noqa: BLE001
        tsu = iso(NOW)
    put("br", {"ts": tsu, "load": load or None, "gen": gen or None, "fuels": fuels, "regions": regions, "links": links,
               "net_import": sum(l["mw"] for l in links) if links else None,
               "fuel_note": f"ONS reports thermal as one total (gas, coal, oil, biomass), shown here as 'Thermal'. Solar includes {fmt_mw(dist)} of estimated distributed (rooftop) solar (MMGD). Hydro includes Brazil's share of Itaipu.",
               "net_import_note": "International exchanges as published by ONS (sign as published: + = into Brazil).",
               "load_note": "ONS verified load (carga verificada) for the National Interconnected System (SIN), summed over the four subsystems.",
               "gen_note": "SIN generation by source, including estimated distributed solar.",
               "source": SRC["ons"]})


def fmt_mw(v):
    return f"{v / 1000:.1f} GW" if v >= 1000 else f"{round(v)} MW"


# ---------------------------------------------------------------- Energinet (Denmark)
def energinet():
    d = get("https://api.energidataservice.dk/dataset/PowerSystemRightNow", params={"limit": 200, "sort": "Minutes1UTC DESC"}).json()
    recs = d.get("records") or []
    if not recs:
        raise ValueError("no records")
    log("  EDS keys:", sorted(recs[0].keys()))
    r = recs[0]
    fuels = {}
    addf(fuels, "Solar", num(r.get("SolarPower")))
    addf(fuels, "Wind", (num(r.get("OffshoreWindPower")) or 0) + (num(r.get("OnshoreWindPower")) or 0))
    therm = (num(r.get("ProductionGe100MW")) or 0) + (num(r.get("ProductionLt100MW")) or 0)
    addf(fuels, "Thermal", therm)
    links = []
    for k, v in r.items():
        if k.startswith("Exchange_") and k != "Exchange_Sum" and "DK1_DK2" not in k and v is not None:
            links.append({"name": k.replace("Exchange_", "").replace("_", "–"), "mw": num(v)})
    ni = num(r.get("Exchange_Sum"))
    gen = sum(v for v in fuels.values() if v and v > 0)
    ser = []
    for x in recs[::-1]:
        gx = sum(num(x.get(k)) or 0 for k in ("SolarPower", "OffshoreWindPower", "OnshoreWindPower", "ProductionGe100MW", "ProductionLt100MW"))
        nx = num(x.get("Exchange_Sum"))
        ser.append((datetime.fromisoformat(x["Minutes1UTC"]).replace(tzinfo=timezone.utc).timestamp(), gx + nx if nx is not None else None, gx))
    put("dk", {"ts": iso(datetime.fromisoformat(r["Minutes1UTC"]).replace(tzinfo=timezone.utc)), "gen": gen,
               "load": gen + ni if ni is not None else None, "net_import": ni, "fuels": fuels, "links": links,
               "fuel_note": "Energinet splits only solar, wind and thermal ('thermal' = central and local thermal plants, mostly biomass, waste and gas).",
               "load_note": "Computed: production + net exchange.", "gen_note": "Energinet real-time production.",
               "source": SRC["eds"]}, ser)


# ---------------------------------------------------------------- Taipower (Taiwan)
TW_FUEL = [("核能", "Nuclear"), ("燃煤", "Coal"), ("汽電共生", "Other"), ("燃氣", "Gas"), ("燃油", "Oil"), ("燃料油", "Oil"), ("輕油", "Oil"),
           ("抽蓄", "Storage"), ("儲能", "Storage"), ("水力", "Hydro"), ("風力", "Wind"), ("太陽能", "Solar"), ("地熱", "Geothermal"),
           ("生質", "Biomass"), ("再生", "Biomass"),
           (r"nuclear", "Nuclear"), (r"coal", "Coal"), (r"lng|gas", "Gas"), (r"co-?gen", "Other"), (r"oil|diesel", "Oil"),
           (r"pumping", "Storage"), (r"storage", "Storage"), (r"hydro", "Hydro"), (r"wind", "Wind"), (r"solar", "Solar")]


def taipower():
    url = "https://service.taipower.com.tw/data/opendata/apply/file/d006001/001.json"
    try:
        raw = get(url, timeout=(45, 120)).content
    except requests.exceptions.Timeout:
        time.sleep(5)
        raw = get(url, timeout=(45, 120)).content
    d = json.loads(raw.decode("utf-8-sig"))
    keys = list(d.keys())
    log("  Taipower keys:", keys[:5], json.dumps(d)[:300])
    when = d.get("DateTime") or next((v for k, v in d.items() if isinstance(v, str) and re.match(r"\d{4}-\d{2}-\d{2}", v)), None)
    rows = d.get("aaData") or []
    fuels, pumping = {}, 0.0
    for r in rows:
        if isinstance(r, dict):   # keys: 機組類型 (type), 機組名稱 (unit), 裝置容量(MW), 淨發電量(MW) (net output), ...
            typ = str(next((v for k, v in r.items() if "類型" in k), ""))
            unit = str(next((v for k, v in r.items() if "名稱" in k), ""))
            out = next((v for k, v in r.items() if k.startswith("淨發電量") and "比" not in k), None)
        elif len(r) >= 5:
            typ, unit, out = str(r[0]), str(r[2]), r[4]
        else:
            continue
        typ = re.sub(r"<[^>]+>", "", typ)
        if "小計" in unit or "subtotal" in unit.lower() or "合計" in unit:
            continue
        v = num(re.sub(r"\(.*?\)", "", str(out)).strip())
        if v is None:
            continue
        f = next((f for pat, f in TW_FUEL if re.search(pat, typ, re.I)), "Other")
        if "負載" in typ or "pumping load" in typ.lower():
            v = -abs(v)
            pumping += v
        addf(fuels, f, v)
    log("  Taipower types:", sorted({str(next((v for k, v in r.items() if "類型" in k), "")) for r in rows if isinstance(r, dict)})[:30])
    if not fuels:
        raise ValueError("no unit rows")
    gen = sum(v for v in fuels.values() if v > 0)
    try:
        ts = iso(datetime.fromisoformat(when.strip().replace(" ", "T")[:16]).replace(tzinfo=timezone(timedelta(hours=8))))
    except Exception:  # noqa: BLE001
        ts = iso(NOW)
    put("tw", {"name": "Taiwan", "country": "Taiwan", "names": ["Taiwan"], "lat": 23.7, "lon": 121.0, "ts": ts,
               "gen": gen, "load": gen + pumping, "net_import": 0, "islanded": True, "fuels": fuels,
               "load_note": "Computed: generation minus storage charging and pumped-storage pumping. Taiwan's grid has no links to other grids.",
               "gen_note": "Sum of Taipower's unit-by-unit net output (includes IPPs and co-generation; 'Co-Gen' shown as Other).",
               "source": {"name": "Taipower open data — generation by unit", "url": "https://data.gov.tw/dataset/8931", "licence": "Open Government Data License, version 1.0 (Taiwan)"}})


# ---------------------------------------------------------------- Hydro-Québec (Québec)
def hydroquebec():
    base = "https://www.hydroquebec.com/data/documents-donnees/donnees-ouvertes/json/"
    pr = get(base + "production.json").json()
    dm = get(base + "demande.json").json()
    def last(d):
        det = d.get("details") or []
        det = [x for x in det if (x.get("valeurs") or {}) and any(v not in (None, 0) for v in x["valeurs"].values())]
        return det[-1] if det else None
    p, q = last(pr), last(dm)
    log("  HQ production:", json.dumps(p)[:300], "demand:", json.dumps(q)[:200])
    if not p:
        raise ValueError("no production rows")
    v = p["valeurs"]
    fuels = {}
    for k, f in (("hydraulique", "Hydro"), ("eolien", "Wind"), ("solaire", "Solar"), ("thermique", "Gas"), ("autres", "Other")):
        addf(fuels, f, num(v.get(k)))
    # production is published later than demand; use the demand for the same time so the two line up
    dby = {x.get("date"): num((x.get("valeurs") or {}).get("demandeTotal")) for x in (dm.get("details") or [])}
    load = dby.get(p.get("date"))
    if load is None and q:
        load = num(q["valeurs"].get("demandeTotal"))
    ts = p.get("date")
    try:
        tsu = iso(datetime.fromisoformat(ts) if "+" in ts[10:] or ts.endswith("Z") else datetime.fromisoformat(ts).replace(tzinfo=ZoneInfo("America/Toronto")))
    except Exception:  # noqa: BLE001
        tsu = iso(NOW)
    gen = num(v.get("total"))
    ser = []
    for x in (pr.get("details") or []):
        try:
            t = datetime.fromisoformat(x["date"]).replace(tzinfo=ZoneInfo("America/Toronto")).timestamp()
            ser.append((t, dby.get(x["date"]), num((x.get("valeurs") or {}).get("total"))))
        except Exception:  # noqa: BLE001
            pass
    put("ca-qc", {"name": "Québec (Hydro-Québec)", "country": "Canada", "names": ["Canada"], "lat": 49.5, "lon": -72.5, "ts": tsu,
                  "gen": gen, "load": load, "fuels": fuels, "net_import": (load - gen) if load is not None and gen is not None else None,
                  "net_import_note": "Computed: demand minus production.",
                  "load_note": "Hydro-Québec total demand in Québec.", "gen_note": "Hydro-Québec production by source ('thermique' shown as gas). Values re-labelled and summarised by RigMap; not endorsed by Hydro-Québec.",
                  "source": {"name": "Hydro-Québec open data — production & demand", "url": "https://www.hydroquebec.com/documents-data/open-data/",
                             "licence": "Hydro-Québec open data licence (CC BY-NC 4.0)"}}, ser)


# ---------------------------------------------------------------- keyed: EIA (US Lower 48 + balancing areas without a free live feed)
EIA_BA = {  # respondent -> (id, name, lat, lon)
    "US48": ("us-l48", "United States — Lower 48", 39.5, -98.5),
    "PJM": ("us-pjm", "PJM (Mid-Atlantic & Midwest)", 39.8, -79.0),
    "SWPP": ("us-swpp", "Southwest Power Pool (SPP)", 37.5, -98.0),
    "ISNE": ("us-isne", "New England (ISO-NE)", 43.5, -71.5),
    "SOCO": ("us-soco", "Southern Company", 32.8, -85.5),
    "TVA": ("us-tva", "Tennessee Valley Authority", 35.8, -86.5),
    "BPAT": ("us-bpat", "Bonneville Power (Pacific NW)", 45.8, -120.5),
    "FPL": ("us-fpl", "Florida Power & Light", 27.0, -81.0),
}
EIA_FUEL = {"COL": "Coal", "NG": "Gas", "NUC": "Nuclear", "OIL": "Oil", "WAT": "Hydro", "SUN": "Solar", "WND": "Wind", "OTH": "Other",
            "BAT": "Storage", "PS": "Storage", "GEO": "Geothermal", "SNB": "Solar", "UNK": "Other"}


def eia():
    key = os.environ.get("EIA_API_KEY")
    if not key:
        log("  EIA_API_KEY not set — skipping")
        return
    base = "https://api.eia.gov/v2/electricity/rto/"
    start = (NOW - timedelta(hours=26)).strftime("%Y-%m-%dT%H")
    def q(path, extra):
        p = [("api_key", key), ("frequency", "hourly"), ("data[0]", "value"), ("start", start),
             ("sort[0][column]", "period"), ("sort[0][direction]", "desc"), ("length", "5000")] + extra
        return get(base + path, params=p, timeout=60).json()["response"]["data"]
    resp = [("facets[respondent][]", r) for r in EIA_BA]
    rd = q("region-data/data/", resp)
    fd = q("fuel-type-data/data/", resp)
    by, fu = {}, {}
    for r in rd:
        by.setdefault(r["respondent"], {}).setdefault(r["period"], {})[r["type"]] = num(r["value"])
    for r in fd:
        fu.setdefault(r["respondent"], {}).setdefault(r["period"], {}).setdefault(EIA_FUEL.get(r["fueltype"], "Other"), 0)
        fu[r["respondent"]][r["period"]][EIA_FUEL.get(r["fueltype"], "Other")] += num(r["value"]) or 0
    for resp_id, (gid, name, lat, lon) in EIA_BA.items():
        try:
            b = by.get(resp_id) or {}
            per = next((k for k in sorted(b, reverse=True) if b[k].get("D") is not None and b[k].get("NG") is not None), None)
            if not per:
                raise ValueError("no complete hour")
            ts = datetime.strptime(per, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
            ti = b[per].get("TI")
            ser = [(datetime.strptime(k, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc).timestamp(), v.get("D"), v.get("NG")) for k, v in b.items()]
            put(gid, {"name": name, "country": "United States", "names": ["United States of America", "United States"], "lat": lat, "lon": lon,
                      "ts": iso(ts), "load": b[per]["D"], "gen": b[per]["NG"], "net_import": -ti if ti is not None else None,
                      "fuels": (fu.get(resp_id) or {}).get(per, {}),
                      "load_note": "EIA-930 hourly demand (hour ending, UTC).", "gen_note": "EIA-930 net generation by energy source.",
                      "net_import_note": "EIA-930 total interchange (sign flipped so + = importing).",
                      "lag_note": "EIA-930 data usually lags real time by 1–2 hours.", "source": SRC["eia"]}, ser)
        except Exception as e:  # noqa: BLE001
            ERR[gid] = f"{type(e).__name__}: {e}"[:200]
            log(f"  {gid}: FAILED {ERR[gid]}")


# ---------------------------------------------------------------- keyed: EMI (New Zealand)
def emi():
    key = os.environ.get("EMI_API_KEY")
    if not key:
        log("  EMI_API_KEY not set — skipping")
        return
    r = get("https://emi.azure-api.net/rtd/", headers={"Ocp-Apim-Subscription-Key": key}).json()
    rows = r if isinstance(r, list) else r.get("value") or r.get("data") or []
    log("  EMI sample:", json.dumps(rows[:1])[:300])
    if not rows:
        raise ValueError("no rows")
    tmax = max(x.get("FiveMinuteIntervalDatetime") or x.get("FiveMinuteIntervalDateTime") or "" for x in rows)
    cur = [x for x in rows if (x.get("FiveMinuteIntervalDatetime") or x.get("FiveMinuteIntervalDateTime")) == tmax]
    load = sum(num(x.get("SPDLoadMegawatt")) or 0 for x in cur)
    gen = sum(num(x.get("SPDGenerationMegawatt")) or 0 for x in cur)
    try:
        ts = iso(datetime.fromisoformat(tmax.replace("Z", "")).replace(tzinfo=ZoneInfo("Pacific/Auckland")) if "Z" not in tmax and "+" not in tmax[10:] else datetime.fromisoformat(tmax.replace("Z", "+00:00")))
    except Exception:  # noqa: BLE001
        ts = iso(NOW)
    put("nz", {"ts": ts, "load": load, "gen": gen, "net_import": 0, "fuels": {},
               "load_note": "Sum of real-time dispatch load at every grid exit point (includes some embedded generation netting).",
               "gen_note": "Sum of real-time dispatch generation at every grid injection point. The EMI real-time feed has no fuel split.",
               "source": SRC["emi"]})


# ---------------------------------------------------------------- history + write
def main():
    prev = {}
    try:
        prev = {g["id"]: g for g in json.loads(LIVE.read_text()).get("grids", [])}
    except Exception:  # noqa: BLE001
        pass
    run("Energy-Charts", energy_charts, ["eu-" + c for c in EC])
    run("Elexon", elexon, ["gb"])
    run("AEMO NEM", aemo_nem, ["au-nem"])
    run("AEMO WEM", aemo_wem, ["au-wem"])
    run("CAISO", caiso, ["us-ciso"])
    run("ERCOT", ercot, ["us-erco"])
    run("NYISO", nyiso, ["us-nyis"])
    run("MISO", miso, ["us-miso"])
    run("IESO", ieso, ["ca-on"])
    run("AESO", aeso, ["ca-ab"])
    run("ONS", ons, ["br"])
    run("Energinet", energinet, ["dk"])
    run("Taipower", taipower, ["tw"])
    run("Hydro-Québec", hydroquebec, ["ca-qc"])
    run("EIA", eia, [v[0] for v in EIA_BA.values()])
    run("EMI", emi, ["nz"])

    grids = {}
    for gid, g in prev.items():          # keep everything we had; a failed fetch marks the old reading stale
        if gid not in OUT:
            if gid in ERR:
                g = {**g, "stale": True, "error": ERR[gid]}
            grids[gid] = g
    for gid, g in OUT.items():
        g.pop("stale", None); g.pop("error", None)
        grids[gid] = g
    order = sorted(grids.values(), key=lambda g: -(g.get("load") or g.get("gen") or 0))
    live = {"_about": "Live grid snapshot for RigMap's Energy tab. Built by scripts/fetch_grid.py every ~15 minutes. "
                      "MW values; net_import positive = importing. Each grid carries its own source, licence and timestamp.",
            "updated": iso(NOW), "grids": order}
    LIVE.write_text(json.dumps(live, ensure_ascii=False, separators=(",", ":")))

    # history: {"step":900,"grids":{id:[[epoch_min, load, gen], ...]}}
    try:
        hist = json.loads(HIST.read_text())
    except Exception:  # noqa: BLE001
        hist = {"step": STEP, "grids": {}}
    H = hist.setdefault("grids", {})
    cutoff = NOW.timestamp() - KEEP
    for gid, g in OUT.items():
        pts = {int(p[0]) * 60: p for p in H.get(gid, [])}
        def addpt(t, l, gn):
            b = int(t // STEP * STEP)
            if b < cutoff or b > NOW.timestamp() + 600:
                return
            old = pts.get(b)
            l = rnd(l) if l is not None else (old[1] if old else None)
            gn = rnd(gn) if gn is not None else (old[2] if old else None)
            pts[b] = [b // 60, l, gn]
        for t, l, gn in SERIES.get(gid, []):
            addpt(t, l, gn)
        try:
            tt = datetime.fromisoformat(g["ts"].replace("Z", "+00:00")).timestamp()
            addpt(tt, g.get("load"), g.get("gen"))
        except Exception:  # noqa: BLE001
            pass
        H[gid] = [v for k, v in sorted(pts.items()) if k >= cutoff]
    for gid in list(H):
        H[gid] = [p for p in H[gid] if p[0] * 60 >= cutoff]
        if not H[gid]:
            del H[gid]
    hist["step"] = STEP
    hist["updated"] = iso(NOW)
    HIST.write_text(json.dumps(hist, separators=(",", ":")))
    ok = len(OUT)
    log(f"\nlive grids this run: {ok}; stale kept: {len(grids) - ok}; failed: {sorted(ERR)}")
    log(f"sizes: live={LIVE.stat().st_size} B, history={HIST.stat().st_size} B")


if __name__ == "__main__":
    main()
