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
    f = {k: rnd(v) for k, v in (g.get("fuels") or {}).items() if v is not None and abs(v) >= 0.5}
    g["fuels"] = dict(sorted(f.items(), key=lambda kv: -kv[1]))
    if g.get("gen") is None and f:
        g["gen"] = sum(v for v in f.values() if v > 0)
        g.setdefault("gen_note", "Sum of the fuels the source lists (storage discharge counted; charging not subtracted).")
    for k in ("load", "gen", "net_import"):
        if g.get(k) is not None:
            g[k] = rnd(g[k])
    if g.get("links"):
        g["links"] = [{**l, "mw": rnd(l["mw"])} for l in g["links"] if l.get("mw") is not None]
    return g


# Map centroid for the on-map badge, and the names the energy map's country filter uses.
META = {
    "au-nem": ("National Electricity Market (eastern & southern Australia)", "Australia", ["Australia"], -33.0, 147.0),
    "au-wem": ("Wholesale Electricity Market (south-west WA)", "Australia", ["Australia"], -31.9, 116.2),
    "gb": ("Great Britain", "United Kingdom", ["United Kingdom", "Wales"], 53.5, -1.8),
    "nz": ("New Zealand", "New Zealand", ["New Zealand"], -40.5, 175.0),
    "us-ciso": ("California (CAISO)", "United States", ["United States of America", "United States"], 37.0, -119.5),
    "us-erco": ("Texas (ERCOT)", "United States", ["United States of America", "United States"], 31.0, -99.0),
    "us-nyis": ("New York (NYISO)", "United States", ["United States of America", "United States"], 42.9, -75.5),
    "us-miso": ("Midcontinent (MISO)", "United States", ["United States of America", "United States"], 41.5, -90.5),
    "us-l48": ("United States — Lower 48", "United States", ["United States of America", "United States"], 39.5, -98.5),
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
    "ba": ("Bosnia and Herzegovina", ["Bosnia and Herzegovina"], 44.2, 17.8), "me": ("Montenegro", ["Montenegro"], 42.8, 19.3),
    "mk": ("North Macedonia", ["North Macedonia", "Macedonia"], 41.6, 21.7), "al": ("Albania", ["Albania"], 41.1, 20.1),
    "xk": ("Kosovo", ["Kosovo"], 42.6, 20.9), "lu": ("Luxembourg", ["Luxembourg"], 49.8, 6.1), "cy": ("Cyprus", ["Cyprus"], 35.0, 33.2),
    "ua": ("Ukraine", ["Ukraine"], 49.0, 31.4), "md": ("Moldova", ["Moldova"], 47.2, 28.5), "ge": ("Georgia", ["Georgia"], 42.2, 43.5),
    "tr": ("Turkey", ["Turkey", "Türkiye"], 39.0, 35.2), "mt": ("Malta", ["Malta"], 35.9, 14.4),
}
SRC = {
    "ec": {"name": "Energy-Charts (Fraunhofer ISE), from ENTSO-E and national TSOs", "url": "https://www.energy-charts.info/", "licence": "CC BY 4.0"},
    "aemo": {"name": "AEMO NEM data dashboard", "url": "https://aemo.com.au/energy-systems/electricity/national-electricity-market-nem/data-nem/data-dashboard-nem",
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


def energy_charts():
    for code, (name, names, lat, lon) in EC.items():
        gid = "eu-" + code
        try:
            r = get(f"https://api.energy-charts.info/public_power?country={code}", timeout=40)
            d = r.json()
            ts = d.get("unix_seconds") or []
            pts = d.get("production_types") or []
            if not ts or not pts:
                raise ValueError("empty")
            by = {p["name"]: p.get("data") or [] for p in pts}
            gens = [(n, v) for n, v in by.items() if not EC_SKIP.search(n)]
            load = by.get("Load") or by.get("Load (incl. self-consumption)") or []
            xb = by.get("Cross border electricity trading") or []
            def ok(i):
                have = sum(1 for _, v in gens if i < len(v) and v[i] is not None)
                return have >= max(1, len(gens) // 2) and (not load or (i < len(load) and load[i] is not None))
            idx = next((i for i in range(len(ts) - 1, -1, -1) if ok(i)), None)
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
        time.sleep(1.2)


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
def aemo_nem():
    d = get("https://visualisations.aemo.com.au/aemo/apps/api/report/ELEC_NEM_SUMMARY").json()
    rows = d.get("ELEC_NEM_SUMMARY") or []
    if not rows:
        raise ValueError("no ELEC_NEM_SUMMARY rows; keys=" + ",".join(d.keys()))
    log("  NEM summary keys:", sorted(rows[0].keys()))
    regions, ts = [], None
    L = G = SS = 0.0
    for r in rows:
        load, sch, semi, ni = num(r.get("TOTALDEMAND")), num(r.get("SCHEDULEDGENERATION")), num(r.get("SEMISCHEDULEDGENERATION")), num(r.get("NETINTERCHANGE"))
        gen = (sch or 0) + (semi or 0)
        regions.append({"id": r.get("REGIONID"), "load": rnd(load), "gen": rnd(gen), "net_import": rnd(-ni) if ni is not None else None,
                        "price": num(r.get("PRICE") or r.get("RRP"))})
        L += load or 0; G += gen; SS += semi or 0
        t = r.get("SETTLEMENTDATE")
        ts = ts or t
    # AEMO times are market time (AEST, UTC+10, no daylight saving)
    tsu = iso(datetime.fromisoformat(ts.replace("Z", "")).replace(tzinfo=timezone(timedelta(hours=10)))) if ts else iso(NOW)
    links = []
    for k in ("ELEC_NEM_SUMMARY_INTERCONNECTOR", "INTERCONNECTORFLOWS"):
        for r in d.get(k) or []:
            links.append({"name": r.get("INTERCONNECTORID") or r.get("NAME"), "mw": num(r.get("METEREDMWFLOW") or r.get("MWFLOW") or r.get("VALUE"))})
    for k, v in d.items():
        if k != "ELEC_NEM_SUMMARY" and isinstance(v, list) and v:
            log(f"  extra key {k}: {json.dumps(v[0])[:300]}")
    g = {"ts": tsu, "load": L, "gen": G, "net_import": 0, "fuels": {}, "regions": regions,
         "gen_split": {"Scheduled": rnd(G - SS), "Semi-scheduled (wind & solar farms)": rnd(SS)},
         "load_note": "Operational demand met by scheduled and semi-scheduled generation. Rooftop solar (often several GW at midday) is behind the meter and not counted.",
         "gen_note": "Scheduled + semi-scheduled generation. AEMO's dashboard summary gives no fuel split; semi-scheduled is mostly wind and solar farms.",
         "source": SRC["aemo"]}
    if links:
        g["links"] = links
    # fuel mix, if the dashboard's fuel endpoint answers
    for path in ("FUEL_MIX", "FUELMIX", "GENERATION_MIX", "FUEL_TYPE"):
        try:
            r = S.get(f"https://visualisations.aemo.com.au/aemo/apps/api/report/{path}", timeout=20)
            log(f"  probe {path}: {r.status_code} {r.text[:200]!r}")
        except Exception as e:  # noqa: BLE001
            log(f"  probe {path}: {e}")
    ser = []
    try:
        r = S.post("https://visualisations.aemo.com.au/aemo/apps/api/report/5MIN", json={"timeScale": ["30MIN"]}, timeout=40)
        r.raise_for_status()
        rows5 = r.json().get("5MIN") or []
        tot = {}
        for x in rows5:
            if x.get("PERIODTYPE") not in (None, "ACTUAL"):
                continue
            t = datetime.fromisoformat(x["SETTLEMENTDATE"].replace("Z", "")).replace(tzinfo=timezone(timedelta(hours=10))).timestamp()
            tot.setdefault(t, {})[x.get("REGIONID")] = num(x.get("TOTALDEMAND"))
        ser = [(t, sum(v or 0 for v in rr.values()), None) for t, rr in sorted(tot.items()) if len(rr) >= 5]
        log(f"  NEM 5MIN history points: {len(ser)}")
    except Exception as e:  # noqa: BLE001
        log(f"  NEM 5MIN history failed: {e}")
    put("au-nem", g, ser)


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
                    if k.strip().upper() in ("AS_AT", "TRADING_INTERVAL", "INTERVAL", "DISPATCH_INTERVAL"):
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
            g = {"ts": iso(when(last)), "load": gen, "gen": gen, "net_import": 0, "fuels": {},
                 "load_note": "The WEM is an islanded grid with no interconnectors, so load equals generation (excluding rooftop solar, which is behind the meter).",
                 "gen_note": "Total sent-out generation from AEMO WA's near-real-time feed. No fuel split in this feed.",
                 "source": SRC["aemowa"]}
            if sg is not None or nsg is not None:
                g["gen_split"] = {"Scheduled": rnd(sg), "Non-scheduled (mostly wind & solar farms)": rnd(nsg)}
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
    fuels = {}
    for k, v in ivs[tlast].items():
        addf(fuels, ER_FUEL.get(k.lower(), "Other"), num(v.get("gen") if isinstance(v, dict) else v))
    ts = datetime.fromisoformat(tlast)
    load = None
    try:
        sd = get("https://www.ercot.com/api/1/services/read/dashboards/supply-demand.json").json()
        rows = [r for r in (sd.get("data") or []) if num(r.get("demand")) is not None and r.get("timestamp")]
        rows = [r for r in rows if datetime.fromisoformat(r["timestamp"]) <= datetime.now(timezone.utc)]
        if rows:
            load = num(rows[-1]["demand"])
    except Exception as e:  # noqa: BLE001
        log("  ERCOT supply-demand failed:", e)
    ser = []
    for day in days[-2:]:
        for tt, row in data[day].items():
            gi = sum((num(v.get("gen") if isinstance(v, dict) else v) or 0) for v in row.values())
            ser.append((datetime.fromisoformat(tt).timestamp(), None, gi))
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
    u = "https://api.misoenergy.org/MISORTWDDataBroker/DataBrokerServices.asmx"
    fm = get(u, params={"messageType": "getfuelmix", "returnType": "json"}).json()
    log("  MISO fuelmix:", json.dumps(fm)[:300])
    fuels = {}
    ts = None
    for f in fm.get("Fuel", {}).get("Type", []):
        cat = f.get("CATEGORY", "")
        k = {"Coal": "Coal", "Natural Gas": "Gas", "Nuclear": "Nuclear", "Wind": "Wind", "Solar": "Solar", "Hydro": "Hydro", "Storage": "Storage"}.get(cat, "Other")
        addf(fuels, k, num(f.get("ACT")))
        ts = ts or f.get("INTERVALEST")
    load = None
    try:
        tl = get(u, params={"messageType": "gettotalload", "returnType": "json"}).json()
        fivem = (tl.get("LoadInfo") or {}).get("FiveMinTotalLoad") or []
        if fivem:
            load = num(fivem[-1].get("Load", {}).get("Value") if isinstance(fivem[-1].get("Load"), dict) else fivem[-1].get("Value"))
        log("  MISO load sample:", json.dumps(fivem[-1:])[:300])
    except Exception as e:  # noqa: BLE001
        log("  MISO load failed:", e)
    imp = None
    try:
        it = get(u, params={"messageType": "getimporttotal5", "returnType": "json"}).json()
        log("  MISO import:", json.dumps(it)[:300])
        rows = (it.get("ImportTotal") or {}).get("Import") or it.get("Import") or []
        if isinstance(rows, list) and rows:
            imp = num(rows[-1].get("Value") or rows[-1].get("VALUE"))
    except Exception as e:  # noqa: BLE001
        log("  MISO import failed:", e)
    try:
        tsu = iso(datetime.strptime(ts, "%Y-%m-%d %I:%M:%S %p").replace(tzinfo=ZoneInfo("America/New_York")))  # MISO 'EST'
    except Exception:  # noqa: BLE001
        tsu = iso(NOW)
    put("us-miso", {"ts": tsu, "load": load, "fuels": fuels, "net_import": imp,
                    "load_note": "MISO five-minute total load.", "gen_note": "MISO real-time fuel mix.", "source": SRC["miso"]})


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
            h, e = num(o.findtext("OutputHour")), num(o.findtext("EnergyMW"))
            if h is not None and e is not None:
                totals.setdefault(int(h), {}).setdefault(fuel, 0)
                totals[int(h)][fuel] += e
    if not totals:
        raise ValueError("no generator output rows")
    hr = max(totals)
    m = {"NUCLEAR": "Nuclear", "GAS": "Gas", "HYDRO": "Hydro", "WIND": "Wind", "SOLAR": "Solar", "BIOFUEL": "Biomass", "OTHER": "Other"}
    fuels = {}
    for k, v in totals[hr].items():
        addf(fuels, m.get(k, "Other"), v)
    # IESO hours are Eastern Standard Time all year (hour ending)
    t0 = datetime.fromisoformat(date).replace(tzinfo=timezone(timedelta(hours=-5))) + timedelta(hours=hr)
    load = None
    try:
        dm = get("https://reports-public.ieso.ca/public/Demand/PUB_Demand.csv").text.splitlines()
        rows = [l.split(",") for l in dm if re.match(r"^\d{4}-\d{2}-\d{2},", l)]
        log("  IESO demand last rows:", rows[-2:])
        for r in rows:
            if r[0] == date and int(r[1]) == hr:
                load = num(r[3])   # Date,Hour,Market Demand,Ontario Demand
    except Exception as e:  # noqa: BLE001
        log("  IESO demand failed:", e)
    ser = [((datetime.fromisoformat(date).replace(tzinfo=timezone(timedelta(hours=-5))) + timedelta(hours=h)).timestamp(), None,
            sum(v for v in totals[h].values() if v > 0)) for h in sorted(totals)]
    put("ca-on", {"ts": iso(t0), "load": load, "fuels": fuels,
                  "net_import": (load - sum(v for v in fuels.values() if v > 0)) if load else None,
                  "net_import_note": "Computed: Ontario demand minus transmission-connected generation (includes losses and embedded generation effects).",
                  "load_note": "IESO hourly Ontario demand (hour ending).", "gen_note": "Transmission-connected generator output for the latest completed hour.",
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
    fuels = {}
    sec = re.search(r"GENERATION\s*\|(.*?)\|\s*INTERCHANGE", txt, re.S | re.I)
    if sec:
        for f, tng in re.findall(r"\|\s*(GAS|HYDRO|ENERGY STORAGE|SOLAR|WIND|OTHER|DUAL FUEL|COAL)\s*\|\s*-?[\d,]+\s*\|\s*(-?[\d,]+)", "|" + sec.group(1), re.I):
            addf(fuels, {"GAS": "Gas", "HYDRO": "Hydro", "ENERGY STORAGE": "Storage", "SOLAR": "Solar", "WIND": "Wind", "OTHER": "Other",
                         "DUAL FUEL": "Gas", "COAL": "Coal"}[f.upper()], num(tng))
    links = []
    for name in ("British Columbia", "Montana", "Saskatchewan"):
        v = val(name)
        if v is not None:
            links.append({"name": name, "mw": -v})  # AESO: positive = export
    log(f"  AESO parsed load={load} gen={gen} ni={ni} fuels={fuels} links={links}")
    if load is None:
        log("  AESO text sample:", txt[:1500])
        raise ValueError("could not read AIL")
    put("ca-ab", {"ts": ts, "load": load, "gen": gen, "fuels": fuels, "net_import": -ni if ni is not None else None, "links": links,
                  "load_note": "Alberta Internal Load (AIL).", "gen_note": "Total net generation (TNG) by fuel.", "source": SRC["aeso"]})


# ---------------------------------------------------------------- ONS (Brazil)
def ons():
    d = get("https://integra.ons.org.br/api/energiaagora/GetBalancoEnergetico/null").json()
    log("  ONS keys:", list(d.keys())[:20], json.dumps(d)[:400])
    fuels, load, links, regions = {}, 0.0, [], []
    sin = d.get("sin") or d.get("SIN") or {}
    for sub in ("sudesteECentroOeste", "sul", "nordeste", "norte"):
        s = d.get(sub) or {}
        gt = s.get("geracao") or {}
        regions.append({"id": sub, "load": rnd(num(s.get("cargaVerificada"))), "gen": rnd(num(gt.get("total")))})
    g = sin.get("geracao") if sin else None
    if not g:
        g = {}
        for sub in ("sudesteECentroOeste", "sul", "nordeste", "norte"):
            for k, v in ((d.get(sub) or {}).get("geracao") or {}).items():
                g[k] = (g.get(k) or 0) + (num(v) or 0)
    for k, v in g.items():
        f = {"hidraulica": "Hydro", "termica": "Other", "eolica": "Wind", "nuclear": "Nuclear", "solar": "Solar"}.get(k)
        if f:
            addf(fuels, f, num(v))
    load = num(sin.get("cargaVerificada")) if sin else None
    if load is None:
        load = sum(r["load"] or 0 for r in regions) or None
    inter = d.get("internacional") or {}
    for k, v in inter.items():
        links.append({"name": k.capitalize(), "mw": num(v)})
    ts = d.get("Data") or d.get("data") or d.get("instante")
    try:
        tsu = iso(datetime.fromisoformat(ts.replace("Z", "+00:00")))
    except Exception:  # noqa: BLE001
        tsu = iso(NOW)
    put("br", {"ts": tsu, "load": load, "fuels": fuels, "regions": regions, "links": links,
               "net_import": sum(l["mw"] or 0 for l in links) if links else None,
               "fuel_note": "ONS reports thermal as one total (gas, coal, oil, biomass), shown here as 'Other'.",
               "load_note": "ONS verified load for the National Interconnected System (SIN).", "gen_note": "SIN generation by source.",
               "source": SRC["ons"]})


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
    addf(fuels, "Other", therm)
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
               "fuel_note": "Energinet splits only solar, wind and other ('other' = central and local thermal plants, mostly biomass, waste and gas).",
               "load_note": "Computed: production + net exchange.", "gen_note": "Energinet real-time production.",
               "source": SRC["eds"]}, ser)


# ---------------------------------------------------------------- keyed: EIA (US Lower 48)
def eia():
    key = os.environ.get("EIA_API_KEY")
    if not key:
        log("  EIA_API_KEY not set — skipping")
        return
    base = "https://api.eia.gov/v2/electricity/rto/"
    p = {"api_key": key, "frequency": "hourly", "data[0]": "value", "facets[respondent][]": "US48",
         "sort[0][column]": "period", "sort[0][direction]": "desc", "length": 200}
    rd = get(base + "region-data/data/", params=p).json()["response"]["data"]
    by = {}
    for r in rd:
        by.setdefault(r["period"], {})[r["type"]] = num(r["value"])
    per = next(k for k in sorted(by, reverse=True) if "D" in by[k] and "NG" in by[k])
    fd = get(base + "fuel-type-data/data/", params={**p, "facets[respondent][]": "US48", "facets[period][]": per}).json()["response"]["data"]
    m = {"COL": "Coal", "NG": "Gas", "NUC": "Nuclear", "OIL": "Oil", "WAT": "Hydro", "SUN": "Solar", "WND": "Wind", "OTH": "Other", "BAT": "Storage", "PS": "Storage", "GEO": "Geothermal"}
    fuels = {}
    for r in fd:
        if r.get("period") == per:
            addf(fuels, m.get(r["fueltype"], "Other"), num(r["value"]))
    ts = datetime.strptime(per, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    ser = [(datetime.strptime(k, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc).timestamp(), v.get("D"), v.get("NG")) for k, v in by.items()]
    put("us-l48", {"ts": iso(ts), "load": by[per]["D"], "gen": by[per]["NG"], "net_import": -(by[per].get("TI") or 0) if by[per].get("TI") is not None else None, "fuels": fuels,
                   "load_note": "EIA-930 hourly demand, Lower 48 states (hour ending, UTC).", "gen_note": "EIA-930 net generation by energy source.",
                   "lag_note": "EIA-930 data usually lags real time by 1–2 hours.", "source": SRC["eia"]}, ser)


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
    run("EIA", eia, ["us-l48"])
    run("EMI", emi, ["nz"])

    grids = {}
    for gid, g in prev.items():          # keep everything we had; mark stale
        if gid not in OUT:
            g = {**g, "stale": True}
            if gid in ERR:
                g["error"] = ERR[gid]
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
