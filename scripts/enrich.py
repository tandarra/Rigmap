"""Enrich rigs with spec-sheet links, photos and operator logos.

For each rig (unless the CSV already sets spec_url / image):
  * spec page: find a link on the operator's fleet page whose text matches the
    rig name, then try common URL patterns; a page counts only if it returns
    200 and mentions the rig name.
  * photo: the spec page's og:image (operator's own photo), else the best
    free photo: Wikidata image (P18), a Commons category named after the rig, or
    a strict Commons search (author + licence kept for attribution).
  * data/photos.csv overrides everything (add your own / licensed photos there).
Operator logos: apple-touch-icon / icon links from the operator homepage.

Writes data/enrich.json. Runs in GitHub Actions (needs open internet).
"""
import csv, json, re, time, pathlib, html
from urllib.parse import urljoin, quote

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (compatible; tandarra-rigmap/1.0; +https://github.com/tandarra/rigmap)"}
S = requests.Session(); S.headers.update(UA)

rigs = list(csv.DictReader(open(ROOT / "data/rigs.csv")))
ops = json.loads((ROOT / "data/operators.json").read_text())
out_path = ROOT / "data/enrich.json"
out = json.loads(out_path.read_text()) if out_path.exists() else {}
out.setdefault("rigs", {}); out.setdefault("operators", {})

PATTERNS = {
    "transocean": ["https://www.deepwater.com/fleet/{s}", "https://www.deepwater.com/fleet/{s2}"],
    "valaris": ["https://www.valaris.com/fleet/{s}", "https://www.valaris.com/fleet/{s}/", "https://www.valaris.com/our-fleet/{s}"],
    "noble": ["https://noblecorp.com/rig/{s}/"],
    "seadrill": ["https://www.seadrill.com/fleet/{s}/", "https://www.seadrill.com/our-fleet/{s}/", "https://www.seadrill.com/rig/{s}/"],
    "borr": ["https://www.borrdrilling.com/fleet/{s}/", "https://www.borrdrilling.com/rig/{s}/", "https://www.borrdrilling.com/rigs/{s}/"],
    "shelf": ["https://www.shelfdrilling.com/rig/{s}/", "https://www.shelfdrilling.com/fleet/{s}/"],
    "odfjell": ["https://www.odfjelldrilling.com/our-fleet/{s}/", "https://www.odfjelldrilling.com/our-fleet/our-fleet2/{s}/"],
    "stena": ["https://www.stena-drilling.com/fleet/{s}/", "https://www.stena-drilling.com/{s}/"],
    "constellation": [],
}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def get(url, **kw):
    try:
        r = S.get(url, timeout=20, allow_redirects=True, **kw)
        time.sleep(0.4)
        return r
    except Exception:
        return None


page_cache = {}
def page(url):
    if url not in page_cache:
        r = get(url)
        page_cache[url] = r.text if r is not None and r.status_code == 200 and "html" in r.headers.get("content-type", "") else None
    return page_cache[url]


def mentions(text, name):
    return text is not None and norm(name) in norm(re.sub(r"<[^>]+>", " ", text))


def og_image(text, base):
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', text or "", re.I) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image', text or "", re.I)
    if not m:
        return None
    u = urljoin(base, html.unescape(m.group(1)))
    return None if re.search(r"logo|favicon|default", u, re.I) else u


def links_on(url):
    t = page(url)
    if not t:
        return []
    return [(urljoin(url, html.unescape(h)), re.sub(r"<[^>]+>|\s+", " ", txt).strip())
            for h, txt in re.findall(r'<a[^>]+href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', t, re.I | re.S)]


def find_spec(rig):
    op = ops[rig["operator"]]
    n = norm(rig["name"])
    for href, txt in links_on(op["fleet_url"]):
        if norm(txt) == n or norm(href.rstrip("/").split("/")[-1]) == n:
            if mentions(page(href), rig["name"]):
                return href
    s = slug(rig["name"])
    s2 = slug(re.sub(r"^(deepwater|transocean|valaris|noble|west|stena|deepsea)\s+", "", rig["name"], flags=re.I))
    for p in PATTERNS.get(rig["operator"], []):
        u = p.format(s=s, s2=s2)
        if mentions(page(u), rig["name"]):
            return u
    return None


def commons(name, typ, ops_name=""):
    q = f'"{name}" {"drilling rig" if typ != "drillship" else "drillship"}'
    r = get("https://commons.wikimedia.org/w/api.php", params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": q,
        "gsrnamespace": 6, "gsrlimit": 8, "prop": "imageinfo", "iiprop": "url|extmetadata|mime",
        "iiurlwidth": 1280})
    if r is None or r.status_code != 200:
        return None
    pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    toks = [t for t in re.findall(r"[a-z0-9]+", name.lower()) if t not in ("the", "of")]
    for p in pages:
        title = p["title"].lower()
        ii = (p.get("imageinfo") or [{}])[0]
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        rigword = re.search(r"rig|jack|drill|semi|platform|" + re.escape(norm(ops_name)), norm(title))
        if all(t in norm(title) for t in toks) and (len(toks) >= 2 and rigword or len(toks) >= 2 and len(norm(name)) >= 10 or rigword and len(toks) >= 1 and re.search(r"rig|jack|drill", norm(title))):
            md = ii.get("extmetadata", {})
            strip = lambda v: re.sub(r"<[^>]+>", "", (md.get(v) or {}).get("value", "")).strip()
            return {"image": ii.get("thumburl") or ii.get("url"), "image_page": ii.get("descriptionurl"),
                    "image_credit": strip("Artist")[:120], "image_license": strip("LicenseShortName")}
    return None


# ---------- extra free photo sources: Wikidata (P18) and Commons ship/rig categories ----------
KIND_RE = re.compile(r"drill|rig\b|jack.?up|semi.?sub|platform|fpso|fso\b|flng|fsru|floating|ship|vessel|tanker|offshore|oil|gas|lng|plant|terminal|refinery|methanol", re.I)
COMMONS = "https://commons.wikimedia.org/w/api.php"


def commons_file_info(fname):
    r = get(COMMONS, params={"action": "query", "format": "json", "titles": f"File:{fname}", "prop": "imageinfo",
                             "iiprop": "url|extmetadata|mime", "iiurlwidth": 1280})
    try:
        pg = list(r.json()["query"]["pages"].values())[0]
        ii = pg["imageinfo"][0]
    except Exception:
        return None
    if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
        return None
    md = ii.get("extmetadata", {})
    strip = lambda v: re.sub(r"<[^>]+>", "", (md.get(v) or {}).get("value", "")).strip()
    return {"image": ii.get("thumburl") or ii.get("url"), "image_page": ii.get("descriptionurl"),
            "image_credit": strip("Artist")[:120] or "Wikimedia Commons", "image_license": strip("LicenseShortName")}


def wikidata_image(name):
    """Exact-name Wikidata item that is a rig/vessel/facility and has an image (P18)."""
    r = get("https://www.wikidata.org/w/api.php", params={"action": "wbsearchentities", "format": "json", "language": "en",
            "type": "item", "limit": 7, "search": name})
    if r is None or r.status_code != 200:
        return None
    for hit in r.json().get("search", []):
        labels = [hit.get("label", "")] + [hit.get("match", {}).get("text", "")]
        if not any(norm(l) == norm(name) for l in labels) or not KIND_RE.search(hit.get("description", "")):
            continue
        e = get("https://www.wikidata.org/w/api.php", params={"action": "wbgetentities", "format": "json", "ids": hit["id"], "props": "claims"})
        try:
            claims = e.json()["entities"][hit["id"]]["claims"]
            fname = claims["P18"][0]["mainsnak"]["datavalue"]["value"]
        except Exception:
            continue
        info = commons_file_info(fname)
        if info:
            info["wikidata"] = f"https://www.wikidata.org/wiki/{hit['id']}"
            return info
    return None


def commons_category_image(name):
    """A Commons category named after the rig/vessel, e.g. 'Category:West Hercules (ship, 2008)'."""
    r = get(COMMONS, params={"action": "query", "format": "json", "list": "search", "srsearch": f'intitle:"{name}"',
                             "srnamespace": 14, "srlimit": 6})
    if r is None or r.status_code != 200:
        return None
    for hit in r.json().get("query", {}).get("search", []):
        title = hit["title"].split(":", 1)[1]
        base = re.sub(r"\s*\(.*\)$", "", title)
        if norm(base) != norm(name):
            continue
        ok = re.search(r"\((ship|rig|platform|fpso|drillship|vessel)", title, re.I)
        if not ok:   # check the category's own parent categories
            pc = get(COMMONS, params={"action": "query", "format": "json", "titles": hit["title"], "prop": "categories", "cllimit": 30})
            try:
                parents = " ".join(c["title"] for pg in pc.json()["query"]["pages"].values() for c in pg.get("categories", []))
            except Exception:
                parents = ""
            ok = KIND_RE.search(parents)
        if not ok:
            continue
        m = get(COMMONS, params={"action": "query", "format": "json", "list": "categorymembers", "cmtitle": hit["title"],
                                 "cmtype": "file", "cmlimit": 10})
        try:
            files = [x["title"].split(":", 1)[1] for x in m.json()["query"]["categorymembers"]]
        except Exception:
            files = []
        for f in files:
            if re.search(r"map|logo|diagram|plan|\.svg$|\.pdf$|\.tif", f, re.I):
                continue
            info = commons_file_info(f)
            if info:
                return info
    return None


def free_photo(name):
    return wikidata_image(name) or commons_category_image(name)


# manual photo overrides: data/photos.csv (id,image,image_credit,image_license,image_page) — always win
MANUAL = {}
mp = ROOT / "data/photos.csv"
if mp.exists():
    for row in csv.DictReader(open(mp)):
        if row.get("id") and row.get("image"):
            MANUAL[row["id"]] = {k: row.get(k, "") for k in ("image", "image_credit", "image_license", "image_page")} | {"manual": True}


for op_id, op in ops.items():
    home = f"https://www.{op['domain']}/" if not op["domain"].startswith("www") else f"https://{op['domain']}/"
    t = page(home) or page(f"https://{op['domain']}/")
    logo = None
    if t:
        for rel in ("apple-touch-icon", "icon"):
            m = re.search(rf'<link[^>]+rel=["\'][^"\']*{rel}[^"\']*["\'][^>]+href=["\']([^"\']+)', t, re.I)
            if m:
                logo = urljoin(home, html.unescape(m.group(1))); break
    if logo:
        out["operators"].setdefault(op_id, {})["logo"] = logo
    print("operator", op_id, logo)

for rig in rigs:
    e = out["rigs"].setdefault(rig["id"], {})
    if not rig.get("spec_url") and not e.get("spec_url"):
        u = find_spec(rig)
        if u:
            e["spec_url"] = u
    spec = rig.get("spec_url") or e.get("spec_url")
    if not rig.get("image") and not e.get("image"):
        img = og_image(page(spec), spec) if spec else None
        if img:
            e.update({"image": img, "image_credit": ops[rig["operator"]]["name"], "image_page": spec})
        else:
            c = free_photo(rig["name"]) or commons(rig["name"], rig["type"], ops[rig["operator"]]["name"].split()[0])
            if c:
                e.update(c)
    if rig["id"] in MANUAL:
        e.update(MANUAL[rig["id"]])
    print(rig["id"], "spec" if e.get("spec_url") else "-", "img" if e.get("image") else "-")
    out["rigs"][rig["id"]] = e

# production facilities: Wikipedia article image first, then strict Commons search
FAC_WORD = {"fpso": "FPSO", "fso": "FSO", "flng": "FLNG", "fsru": "FSRU", "cpf": "platform", "semi": "platform", "tlp": "platform",
            "spar": "platform", "platform": "platform", "lng_plant": "LNG", "gas_plant": "gas plant", "terminal": "terminal"}
FAC_RE = r"fpso|fso|flng|fsru|platform|rig|lng|spar|tlp|terminal|plant|oilfield|field|offshore|vessel|production"


def wiki_image(name, word):
    r = get("https://en.wikipedia.org/w/api.php", params={"action": "query", "format": "json", "list": "search",
            "srsearch": f"{name} {word}", "srlimit": 3})
    if r is None or r.status_code != 200:
        return None
    toks = [t for t in re.findall(r"[a-z0-9]+", name.lower()) if len(t) > 2 and t not in ("the", "and", "fpso", "lng", "plant")]
    for hit in r.json().get("query", {}).get("search", []):
        title = hit["title"]
        if not toks or not all(t in norm(title) for t in toks[:2]):
            continue
        q = get("https://en.wikipedia.org/w/api.php", params={"action": "query", "format": "json", "titles": title,
                "prop": "pageimages|pageprops", "piprop": "thumbnail|name", "pithumbsize": 1280})
        if q is None or q.status_code != 200:
            continue
        for pg in q.json().get("query", {}).get("pages", {}).values():
            th, fname = pg.get("thumbnail", {}).get("source"), pg.get("pageimage")
            if not th or not fname or re.search(r"map|logo|locator|flag|\.svg", fname, re.I):
                continue
            t_ok = re.search(r"oil.?field|gas.?field|\bfield\b|platform|fpso|flng|\blng\b|terminal|gas.?plant|\bspar\b|\bpdq\b", title, re.I)
            i_ok = re.search(r"fpso|flng|platform|oil.?rig|\blng\b|spar|semisub|terminal", fname, re.I)
            if not t_ok or re.search(r"map|zoom|chart|schematic|basin|diagram|controversy", fname, re.I) or not (i_ok or re.search(r"oil|gas|lng", title, re.I)):
                continue   # article isn't about an oil/gas facility, or the image is a map/diagram
            info = {"image": th, "image_page": f"https://commons.wikimedia.org/wiki/File:{quote(fname)}",
                    "image_credit": "Wikimedia Commons", "image_license": "", "wiki": f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"}
            m = get("https://commons.wikimedia.org/w/api.php", params={"action": "query", "format": "json", "titles": f"File:{fname}",
                    "prop": "imageinfo", "iiprop": "extmetadata"})
            try:
                md = list(m.json()["query"]["pages"].values())[0]["imageinfo"][0]["extmetadata"]
                strip = lambda v: re.sub(r"<[^>]+>", "", (md.get(v) or {}).get("value", "")).strip()
                info["image_credit"] = strip("Artist")[:120] or "Wikimedia Commons"
                info["image_license"] = strip("LicenseShortName")
            except Exception:
                pass
            return info
    return None


def commons_strict(name, word):
    c = commons(name, "platform", word)
    if c and re.search(FAC_RE, (c.get("image_page") or "").lower()):
        return c
    return None


facs_path = ROOT / "data/facilities.csv"
if facs_path.exists():
    out["facilities"] = {k: v for k, v in out.get("facilities", {}).items() if v.get("wiki") or v.get("wikidata") or v.get("manual")}  # re-check weak matches
    for fac in csv.DictReader(open(facs_path)):
        fe = out["facilities"].setdefault(fac["id"], {})
        if not fe.get("image") and fac["type"] not in ("cpp", "hub"):
            word = FAC_WORD.get(fac["type"], "")
            short = re.sub(r"\s*\(.*?\)", "", fac["name"]).strip()
            c = free_photo(short) or wiki_image(short, word) or commons_strict(short, word)
            if c:
                fe.update(c)
        if fac["id"] in MANUAL:
            fe.update(MANUAL[fac["id"]])
        print("facility", fac["id"], "img" if fe.get("image") else "-")

from collections import Counter
dupes = Counter(v.get("image") for v in out["rigs"].values() if v.get("image"))
for v in out["rigs"].values():
    if v.get("image") and dupes[v["image"]] > 1 and not v.get("manual"):
        for k in ("image", "image_credit", "image_page", "image_license"):
            v.pop(k, None)

out["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
out_path.write_text(json.dumps(out, indent=1, sort_keys=True))
n_img = sum(1 for v in out["rigs"].values() if v.get("image"))
n_spec = sum(1 for v in out["rigs"].values() if v.get("spec_url"))
print(f"done: {n_spec} spec pages, {n_img} images")
