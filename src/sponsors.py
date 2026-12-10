"""Official sponsor registers: download (weekly; US monthly), normalise employer names, match.

  uk  - Home Office Register of licensed sponsors: workers (CSV, Skilled Worker route)
  nl  - IND Public Register of recognised sponsors, regular labour & highly skilled migrants
  us  - US Dept of Labor LCA disclosure data: employers with certified H-1B applications
        (the USCIS H-1B Employer Data Hub went offline in 2025-26)

Manual override: drop a CSV/TXT whose first column is the employer name into
data/sponsors/manual/ named uk_*.csv, nl_*.csv or us_*.csv - it is merged in.
"""
from __future__ import annotations

import csv
import gzip
import io
import os
import re
from datetime import date, datetime

from rapidfuzz import fuzz, process

from common import DATA, load_json, log, save_json

SPONSOR_DIR = DATA / "sponsors"
META = SPONSOR_DIR / "meta.json"
REFRESH_DAYS = 7

UK_PAGE = "https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers"
NL_PAGE = "https://ind.nl/en/public-register-recognised-sponsors/public-register-regular-labour-and-highly-skilled-migrants"
NL_PDF = "https://ind.nl/en/Documents/Public_Register_Regular_Labour_and_Highly_Skilled_Migrants.pdf"


DOL_PAGE = "https://www.dol.gov/agencies/eta/foreign-labor/performance"
REFRESH_DAYS_BY_KEY = {"us": 30}   # US files are large and quarterly


def _us_urls(http):
    """Latest DOL LCA (H-1B) disclosure xlsx links, newest first. Override with US_H1B_URLS."""
    env = os.getenv("US_H1B_URLS") or os.getenv("US_H1B_CSV_URLS")
    if env:
        return [u.strip() for u in env.split(",") if u.strip()]
    urls = []
    try:
        page = http.get_text(DOL_PAGE)
        for href in re.findall(r'href="([^"]*LCA_Disclosure_Data_FY\d{4}_Q\d[^"]*\.xlsx)"', page, re.I):
            urls.append(href if href.startswith("http") else "https://www.dol.gov" + href)
    except Exception as e:  # noqa: BLE001
        log.info("DOL page: %s", e)
    # current DOL location is /media/<file>; keep older folder layouts as fallbacks
    y = date.today().year + (1 if date.today().month >= 10 else 0)
    for fy in (y, y - 1):
        for q in (4, 3, 2, 1):
            name = f"LCA_Disclosure_Data_FY{fy}_Q{q}.xlsx"
            urls += [f"https://www.dol.gov/media/{name}",
                     f"https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/FY{fy % 100}Q{q}/{name}",
                     f"https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/{name}"]
    def key(u):
        m = re.search(r"FY(\d{4})_Q(\d)", u)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    return sorted(dict.fromkeys(urls), key=key, reverse=True)


# --------------------------------------------------------------------------
# name normalisation
# --------------------------------------------------------------------------

_SUFFIX = re.compile(
    r"\b(ltd|limited|llc|l\.l\.c|inc|incorporated|corp|corporation|plc|gmbh|mbh|ag|se|bv|b\.v|nv|n\.v|"
    r"sa|s\.a|sas|sarl|srl|spa|pty|pte|pvt|private|llp|lp|co|company|kg|ug|oy|ab|as|aps|kft|"
    r"holding|holdings|international|intl|india|uk|europe|emea|usa|us|nederland|deutschland|group)\b\.?",
    re.I,
)


def norm_name(name: str) -> str:
    s = (name or "").lower()
    s = re.sub(r"\b((?:[a-z]\.){2,})", lambda m: m.group(1).replace(".", ""), s)  # b.v. -> bv
    s = s.replace("&", " and ").replace("+", " and ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    s = _SUFFIX.sub(" ", s)
    s = re.sub(r"\bthe\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _split_trading(name: str):
    # "ABC Ltd T/A XYZ", "ABC trading as XYZ"
    parts = re.split(r"\bt/a\b|\btrading as\b|\bt\.a\.\b", name, flags=re.I)
    return [p.strip() for p in parts if p.strip()]


# --------------------------------------------------------------------------
# download
# --------------------------------------------------------------------------

def _fetch_uk(http):
    page = http.get_text(UK_PAGE)
    m = re.search(r'https://assets\.publishing\.service\.gov\.uk/[^"\']+?\.csv', page)
    if not m:
        raise RuntimeError("UK register CSV link not found on gov.uk page")
    text = http.get_bytes(m.group(0)).decode("utf-8-sig", errors="replace")
    names = set()
    for row in csv.DictReader(io.StringIO(text)):
        route = (row.get("Route") or "")
        if "Skilled Worker" not in route and "Scale-up" not in route:
            continue
        for n in _split_trading(row.get("Organisation Name") or ""):
            names.add(n)
    return names


def _fetch_nl(http):
    names = set()

    def pick(cells):
        # the row holds the organisation name and its 8-digit KvK number, in either order
        for c in cells:
            c = c.strip()
            if c and not re.fullmatch(r"[\d\s.]+", c) and len(c) > 1:
                return c
        return None

    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(http.get_text(NL_PAGE), "html.parser")
        for tr in soup.select("table tr"):
            n = pick([c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])])
            if n and n.lower() not in ("organisation", "organization", "name", "kvk number", "kvk"):
                names.add(n)
    except Exception as e:  # noqa: BLE001
        log.warning("IND html failed (%s), trying PDF", e)
    if len(names) < 1000:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(http.get_bytes(NL_PDF)))
        for page in reader.pages:
            for line in (page.extract_text() or "").splitlines():
                line = line.strip()
                m = re.match(r"^(.*?\S)\s+(\d{8})$", line) or re.match(r"^(\d{8})\s+(.*\S)$", line)
                if m:
                    n = pick([m.group(1), m.group(2)])
                    if n:
                        names.add(n)
    if len(names) < 1000:
        raise RuntimeError(f"IND register parse found only {len(names)} names")
    return names


def _fetch_us(http):
    from openpyxl import load_workbook
    tried = []
    names = set()
    for url in _us_urls(http)[:12]:
        if names:
            break  # quarterly files are cumulative for the fiscal year: the newest one is enough
        try:
            data = http.get_bytes(url, timeout=600)
        except Exception as e:  # noqa: BLE001
            log.info("LCA file %s: %s", url, e)
            continue
        tried.append(url)
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        rows = ws.iter_rows(values_only=True)
        header = [str(h or "").strip().upper() for h in next(rows)]
        try:
            i_name = header.index("EMPLOYER_NAME")
        except ValueError:
            continue
        i_status = header.index("CASE_STATUS") if "CASE_STATUS" in header else None
        i_visa = header.index("VISA_CLASS") if "VISA_CLASS" in header else None
        for r in rows:
            if i_status is not None and not str(r[i_status] or "").lower().startswith("certified"):
                continue
            if i_visa is not None and "H-1B" not in str(r[i_visa] or "").upper():
                continue
            if r[i_name]:
                names.add(str(r[i_name]))
        wb.close()
        del data
        log.info("LCA %s -> %d employers so far", url.rsplit("/", 1)[-1], len(names))
    if not names:
        raise RuntimeError("no DOL LCA file could be read (set repo variable US_H1B_URLS to the xlsx link, "
                           "or add data/sponsors/manual/us_*.csv)")
    return names


FETCHERS = {"uk": _fetch_uk, "nl": _fetch_nl, "us": _fetch_us}


def _store(key, names):
    normed = sorted({norm_name(n) for n in names if norm_name(n)})
    with gzip.open(SPONSOR_DIR / f"{key}.txt.gz", "wt", encoding="utf-8") as f:
        f.write("\n".join(normed))
    return len(normed)


def refresh(http, force=False):
    """Re-download registers older than REFRESH_DAYS. Failures keep the old cached copy."""
    SPONSOR_DIR.mkdir(parents=True, exist_ok=True)
    meta = load_json(META, {})
    for key, fn in FETCHERS.items():
        info = meta.get(key, {})
        last = info.get("updated")
        fresh = last and (datetime.utcnow() - datetime.fromisoformat(last)).days < REFRESH_DAYS_BY_KEY.get(key, REFRESH_DAYS)
        if fresh and not force and (SPONSOR_DIR / f"{key}.txt.gz").exists():
            continue
        try:
            n = _store(key, fn(http))
            meta[key] = {"updated": datetime.utcnow().isoformat(timespec="seconds"), "count": n, "ok": True}
            log.info("sponsor register %s: %d names", key, n)
        except Exception as e:  # noqa: BLE001
            meta[key] = {**info, "ok": False, "error": str(e)[:200], "last_attempt": datetime.utcnow().isoformat(timespec="seconds")}
            log.warning("sponsor register %s failed: %s", key, e)
    save_json(META, meta)
    return meta


# --------------------------------------------------------------------------
# matching
# --------------------------------------------------------------------------

class Registry:
    def __init__(self):
        self.sets: dict[str, set[str]] = {}
        self.blocks: dict[str, dict[str, list[str]]] = {}
        for key in FETCHERS:
            names = set()
            p = SPONSOR_DIR / f"{key}.txt.gz"
            if p.exists():
                with gzip.open(p, "rt", encoding="utf-8") as f:
                    names.update(l for l in f.read().splitlines() if l)
            for mp in (SPONSOR_DIR / "manual").glob(f"{key}_*"):
                with open(mp, encoding="utf-8-sig", errors="replace") as f:
                    for row in csv.reader(f):
                        if row and norm_name(row[0]):
                            names.add(norm_name(row[0]))
            self.sets[key] = names
            blk: dict[str, list[str]] = {}
            for n in names:
                blk.setdefault(n.split(" ")[0], []).append(n)
            self.blocks[key] = blk
        self._cache: dict[tuple[str, str], str | None] = {}

    def loaded(self, key) -> bool:
        return bool(self.sets.get(key))

    def match(self, key: str, company: str) -> str | None:
        """Returns the matched register name, or None."""
        n = norm_name(company)
        if not n or not self.sets.get(key):
            return None
        ck = (key, n)
        if ck in self._cache:
            return self._cache[ck]
        res = None
        if n in self.sets[key]:
            res = n
        elif len(n) >= 4:
            cands = self.blocks[key].get(n.split(" ")[0], [])
            if cands:
                hit = process.extractOne(n, cands, scorer=fuzz.token_sort_ratio, score_cutoff=92)
                if hit:
                    res = hit[0]
                elif len(n.split(" ")[0]) >= 5:
                    # "stripe" vs register "stripe payments": all words present, at most 2 extra.
                    toks = set(n.split(" "))
                    subs = [c for c in cands if toks <= set(c.split(" ")) and len(c.split(" ")) <= len(toks) + 2]
                    if subs:
                        res = min(subs, key=len)
        self._cache[ck] = res
        return res


AGENCIES = re.compile(
    r"\b(hays|michael page|page personnel|page executive|robert half|robert walters|randstad|adecco|manpower|"
    r"kelly services|hudson|harvey nash|morgan mckinley|cpl|sthree|huxley|gi group|teamlease|quess|abc consultants|"
    r"korn ferry|spencer stuart|egon zehnder|heidrick|kforce|allegis|aerotek|tek systems|teksystems|reed specialist|"
    r"search consultancy|staffing|recruitment (ltd|limited|agency|solutions|services|group)|recruiting (agency|solutions)|"
    r"consultants? (llp|ltd)|headhunt|talent solutions|executive search|people solutions)\b",
    re.I,
)


def is_agency(company: str) -> bool:
    return bool(AGENCIES.search(company or ""))
