"""Open-web discovery of HR jobs that mention visa / work-permit sponsorship.

Each day a slice of a rotating query list is sent to a search API (Tavily or Serper).
  * Results on a known careers platform -> the company's board is added to
    data/discovered_boards.json and polled daily by the free board fetchers (full text).
  * Other results (company career pages etc.) are kept as "web" jobs only if the title is
    an HR role and the title/snippet itself mentions sponsorship.
"""
from __future__ import annotations

import os
import re
from datetime import date
from urllib.parse import urlparse, parse_qs

from common import CONFIG, DATA, load_json, log, raw_job, save_json, polite_sleep, today_iso
from classify import is_hr_title, sponsorship_clause, detect_country

STATE = DATA / "web_search_state.json"
BOARDS = DATA / "discovered_boards.json"

# --------------------------------------------------------------------------- URL -> board

_PATTERNS = [
    ("greenhouse", re.compile(r"^https?://(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?!embed)([A-Za-z0-9_-]+)")),
    ("lever", re.compile(r"^https?://jobs\.(?:eu\.)?lever\.co/([A-Za-z0-9_.-]+)")),
    ("ashby", re.compile(r"^https?://jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)")),
    ("smartrecruiters", re.compile(r"^https?://(?:jobs|careers)\.smartrecruiters\.com/([A-Za-z0-9_-]+)")),
    ("workable", re.compile(r"^https?://apply\.workable\.com/([A-Za-z0-9_-]+)")),
    ("recruitee", re.compile(r"^https?://([A-Za-z0-9-]+)\.recruitee\.com")),
    ("personio", re.compile(r"^https?://([A-Za-z0-9-]+)\.jobs\.personio\.(?:de|com)")),
]
_WORKDAY = re.compile(r"^https?://([A-Za-z0-9-]+\.wd\d+\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Z]{2}/)?([A-Za-z0-9_-]+)")
_BAD_SLUGS = {"jobs", "embed", "api", "v1", "search", "en", "www", "careers", "job", "apply", "j", "o", "p"}


def board_from_url(url: str):
    """Returns (kind, slug) for a careers-platform URL, else None."""
    if not url:
        return None
    m = _WORKDAY.match(url)
    if m:
        return "workday", f"https://{m.group(1)}/{m.group(2)}"
    if "greenhouse.io/embed/job_app" in url:
        q = parse_qs(urlparse(url).query)
        if q.get("for"):
            return "greenhouse", q["for"][0]
    for kind, rx in _PATTERNS:
        m = rx.match(url)
        if m and m.group(1).lower() not in _BAD_SLUGS:
            return kind, m.group(1)
    return None


# --------------------------------------------------------------------------- query plan

def build_queries(wcfg):
    sites = wcfg["career_site_domains"]
    a = [{"q": f"{p} {r}", "sites": sites} for r in wcfg["roles"] for p in wcfg["sponsorship_phrases"]]
    b = [{"q": f"{r} {reg} \"visa sponsorship\" OR \"employment visa\" OR \"visa provided\"", "sites": None}
         for reg in wcfg["regions"] for r in wcfg["roles"]]
    out = []
    for i in range(max(len(a), len(b))):  # interleave career-site and open-web queries
        if i < len(b):
            out.append(b[i])
        if i < len(a):
            out.append(a[i])
    return out


def todays_slice(queries, per_day, state):
    start = state.get("cursor", 0) % max(1, len(queries))
    picked = [queries[(start + i) % len(queries)] for i in range(min(per_day, len(queries)))]
    state["cursor"] = (start + len(picked)) % max(1, len(queries))
    return picked


# --------------------------------------------------------------------------- providers

def _tavily(http, key, q, sites, skip, n):
    body = {"query": q["q"], "search_depth": "basic", "max_results": n, "time_range": "month"}
    if sites:
        body["include_domains"] = sites
    else:
        body["exclude_domains"] = skip
    r = http.s.post("https://api.tavily.com/search", json=body, timeout=40,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    http.calls += 1
    r.raise_for_status()
    return [{"url": x.get("url"), "title": x.get("title") or "", "snippet": x.get("content") or "",
             "date": x.get("published_date")} for x in r.json().get("results") or []]


def _serper(http, key, q, sites, skip, n):
    query = q["q"]
    if sites:
        query += " (" + " OR ".join(f"site:{s}" for s in sites) + ")"
    r = http.s.post("https://google.serper.dev/search", json={"q": query, "num": n, "tbs": "qdr:m"}, timeout=40,
                    headers={"X-API-KEY": key, "Content-Type": "application/json"})
    http.calls += 1
    r.raise_for_status()
    return [{"url": x.get("link"), "title": x.get("title") or "", "snippet": x.get("snippet") or "",
             "date": x.get("date")} for x in r.json().get("organic") or []]


# --------------------------------------------------------------------------- helpers

_TITLE_TAIL = re.compile(r"\s*[|\-–—]\s*(careers?|jobs?|job application|lever|greenhouse|workable|ashby|smartrecruiters|"
                         r"recruitee|personio|workday|apply now|hiring).*$", re.I)


def clean_title(t: str):
    t = re.sub(r"^(job application for|apply for|job:)\s+", "", t or "", flags=re.I)
    company = None
    m = re.match(r"^(.*?)\s+(?:at|@)\s+(.+?)(?:\s*[|\-–—].*)?$", t)
    if m and len(m.group(1)) > 3:
        t, company = m.group(1), m.group(2)
    t = _TITLE_TAIL.sub("", t).strip(" -|")
    return t.strip(), (company or "").strip() or None


def _domain_company(url):
    host = urlparse(url).netloc.lower().removeprefix("www.")
    parts = [p for p in host.split(".") if p not in ("careers", "jobs", "career", "apply", "work", "join")]
    return parts[0].replace("-", " ").title() if parts else host


def _skip(url, skip):
    host = urlparse(url or "").netloc.lower()
    if any(host == d or host.endswith("." + d) for d in skip):
        return True
    return bool(re.search(r"/search|[?&](q|keywords|query)=|/jobs/?$|/careers/?$", url or "", re.I))


# --------------------------------------------------------------------------- main

def web_search(http, cfg, ctx):
    wcfg = load_json(CONFIG / "web_search.json", {})
    tkey, skey = os.getenv("TAVILY_API_KEY"), os.getenv("SERPER_API_KEY")
    if not wcfg or not (tkey or skey):
        return None
    provider, key, fn = ("tavily", tkey, _tavily) if tkey else ("serper", skey, _serper)

    state = load_json(STATE, {})
    month = date.today().strftime("%Y-%m")
    if state.get("month") != month:
        state["month"], state["used_this_month"] = month, 0
    cap = wcfg.get("monthly_cap", {}).get(provider, 450)
    per_day = min(wcfg.get("queries_per_day", 15), max(0, cap - state.get("used_this_month", 0)))
    report = {"provider": provider, "queries": 0, "results": 0, "new_boards": [], "web_jobs": 0,
              "used_this_month": state.get("used_this_month", 0), "monthly_cap": cap}
    ctx["web_search"] = report
    if per_day <= 0:
        report["note"] = "monthly cap reached"
        save_json(STATE, state)
        return []

    boards = load_json(BOARDS, {})
    queries = todays_slice(build_queries(wcfg), per_day, state)
    out, seen_urls = [], set()
    n = wcfg.get("results_per_query", 10)
    for q in queries:
        try:
            results = fn(http, key, q, q["sites"], wcfg["skip_domains"], n)
        except Exception as e:  # noqa: BLE001
            report.setdefault("errors", []).append(str(e)[:120])
            log.warning("web search %s: %s", provider, e)
            if "401" in str(e) or "403" in str(e) or "432" in str(e):
                break
            continue
        finally:
            state["used_this_month"] = state.get("used_this_month", 0) + 1
            report["queries"] += 1
        report["results"] += len(results)
        for r in results:
            url = r.get("url") or ""
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            b = board_from_url(url)
            if b:
                kind, slug = b
                bid = f"{kind}:{slug}"
                if bid not in boards and len(boards) < wcfg.get("max_discovered_boards", 400):
                    boards[bid] = {"kind": kind, "slug": slug, "found": today_iso(), "via": q["q"][:80], "fails": 0}
                    report["new_boards"].append(bid)
                continue  # the board fetcher reads the full posting
            if _skip(url, wcfg["skip_domains"]):
                continue
            title, company = clean_title(r.get("title"))
            snippet = r.get("snippet") or ""
            if not is_hr_title(title):
                continue
            if sponsorship_clause(title + "\n" + snippet)["clause"] != "offered":
                continue
            region_hint = next((reg for reg in wcfg["regions"] if reg.lower() in q["q"].lower()), "")
            text_country = detect_country(title + " " + snippet)   # the result's own words win
            out.append(raw_job(
                source="web",
                source_id=url,
                title=title,
                company=company or _domain_company(url),
                location="" if text_country else region_hint,
                country_hint=text_country or detect_country(region_hint),
                url=url,
                description=snippet,
                posted=(r.get("date") or "")[:10] if re.match(r"\d{4}-\d{2}-\d{2}", r.get("date") or "") else None,
            ))
            report["web_jobs"] += 1
        polite_sleep(1.0)

    report["used_this_month"] = state["used_this_month"]
    save_json(STATE, state)
    save_json(BOARDS, boards)
    return out


def merge_discovered(companies: dict) -> dict:
    """Add healthy discovered boards to the configured company lists (in place)."""
    boards = load_json(BOARDS, {})
    for bid, b in boards.items():
        if b.get("fails", 0) >= 3:
            continue
        lst = companies.setdefault(b["kind"], [])
        if b["slug"] not in lst:
            lst.append(b["slug"])
    return companies


def record_board_health(board_results: dict):
    """Count consecutive failures so dead discovered boards are dropped after 3 runs."""
    boards = load_json(BOARDS, {})
    if not boards:
        return
    for bid, b in boards.items():
        res = board_results.get(bid)
        if res is None:
            continue
        b["fails"] = 0 if res.get("ok") else b.get("fails", 0) + 1
        b["hr_jobs"] = res.get("hr_jobs", 0)
    save_json(BOARDS, boards)
