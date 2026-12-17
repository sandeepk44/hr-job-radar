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
from classify import detect_country, ta_function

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
    ("breezy", re.compile(r"^https?://([A-Za-z0-9-]+)\.breezy\.hr")),
]
_ORACLE = re.compile(r"^https?://([A-Za-z0-9.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[a-z]{2}(?:-[A-Z]{2})?/sites/([A-Za-z0-9_]+)")
_WORKDAY = re.compile(r"^https?://([A-Za-z0-9-]+\.wd\d+\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Z]{2}/)?([A-Za-z0-9_-]+)")
_BAD_SLUGS = {"jobs", "embed", "api", "v1", "search", "en", "www", "careers", "job", "apply", "j", "o", "p"}


def board_from_url(url: str):
    """Returns (kind, slug) for a careers-platform URL, else None."""
    if not url:
        return None
    m = _WORKDAY.match(url)
    if m:
        return "workday", f"https://{m.group(1)}/{m.group(2)}"
    m = _ORACLE.match(url)
    if m:
        return "oracle", f"https://{m.group(1)}/{m.group(2)}"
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
    """Four interleaved query sets:
      A careers platforms with job APIs  x  roles x sponsorship phrases  -> discovers boards
      B open web: roles x regions with visa wording                       -> sponsor-friendly jobs
      C EMEA (non-English-speaking): roles x cities x English wording     -> English-speaking roles
      D careers platforms without APIs (SuccessFactors, iCIMS, Taleo...)  -> hidden postings
      E India: roles x Indian cities on careers platforms                 -> careers-site-only jobs in India
    """
    roles = wcfg["roles"]
    a = [{"q": f"{p} {r}", "sites": wcfg["career_site_domains"]} for r in roles for p in wcfg["sponsorship_phrases"]]
    b = [{"q": f"{r} {reg} \"visa sponsorship\" OR \"employment visa\" OR \"visa provided\"", "sites": None}
         for reg in wcfg["regions"] for r in roles]
    em = wcfg.get("emea_english", {})
    c = [{"q": f"{r} {city} {ph}", "sites": None}
         for i, city in enumerate(em.get("cities", [])) for j, r in enumerate(roles)
         for ph in [em.get("phrases", ["English"])[(i + j) % max(1, len(em.get("phrases", [1])))]]]
    hid = wcfg.get("hidden_platforms", {}).get("domains", [])
    d = [{"q": f"\"{r}\"", "sites": [dom]} for dom in hid for r in roles[:6]]
    ind = wcfg.get("india_careers", {})
    ind_sites = ind.get("sites") or wcfg["career_site_domains"]
    e = [{"q": f"\"{r}\" {city}", "sites": ind_sites} for city in ind.get("cities", []) for r in roles]
    sets = [b, e, a, c, d]
    out, i = [], 0
    while any(i < len(x) for x in sets):
        for x in sets:
            if i < len(x):
                out.append(x[i])
        i += 1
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


def plausible_job_title(t: str) -> bool:
    """Reject social posts and article headlines that happen to mention recruiting."""
    if not t or len(t) > 110 or t.endswith(("...", "…", "?", "!")):
        return False
    words = t.split()
    if len(words) > 14:
        return False
    return not re.search(r"\b(i|my|we're hiring\?|how to|why|tips|guide|scam|red flags|salary in|salaries|interview questions|"
                         r"reddit|thread|news|blog|best|top \d+|software for|templates?|examples?|checklist|vs|ways|webinar|"
                         r"report|ebook|whitepaper|course|certification program)\b|^\d+\s", t, re.I)


# --------------------------------------------------------------------------- is it a job posting?
# Web search returns blogs, guides, vendor pages, agency homepages, "Top 10" lists and job-search
# result pages alongside real postings. A web result is kept only when it looks like ONE job.
_NONJOB_HOST = re.compile(r"^(blog|blogs|docs|help|support|events?|news|learn|academy|community|press|resources|insights)\.", re.I)
_NONJOB_PATH = re.compile(
    r"/(blog|blogs|insights?|news|press|press-releases|articles?|guides?|resources|learn|knowledge|docs|documentation|compare|"
    r"product-updates|products?|solutions|services|who-we-serve|dossier|list|company-profiles?|category|categories|tag|tags|"
    r"events?|webinars?|podcasts?|career-advice|advice|immigration-resources|business-activities|recruiters|integrations|app-platform|"
    r"pricing|about|about-us|contact|privacy|pages|people|profiles?|profil|our-team|team-members?|candidates?|cv|resumes?|legal|terms|theme|files|downloads?|case-stud(y|ies)|whitepapers?|ebooks?|glossary|"
    r"wiki|faq|h1b1-singapore-jobs|visa-sponsorship-jobs|visa-sponsorship-jobs-in|relocation|locations|jobs/role|jobs/locations)(/|$)|\.pdf$", re.I)
_JOB_PATH = re.compile(
    r"/(jobs?|job-details?|jobdetail|jobdetails|job-description|careers?/job|offer|offers|postings?|positions?|openings?|vacanc(y|ies)|"
    r"apply|stellenangebote?|emploi|opportunity|requisition|req)(/|-|$)|jobdetail\.ftl|applyforjob|careersection|/j/[A-Z0-9]|"
    r"[?&](job|jobid|gh_jid|id|req)=|/jid-|/\d{4,}(-|/|$)|-\d{5,}(/|$)", re.I)
_NONJOB_TITLE = re.compile(
    r"^(\d+\s|top\s|best\s|how\s|what\s|why\s|when\s|where\s|who\s|which\s|is\s|are\s|can\s|should\s|do\s|does\s|guide|getting started|"
    r"found\s\d+)|\bjobs\b|\b(vs\.?|versus|alternatives?|template|pricing|privacy notice|headquarters|integrations?|dashboards?|"
    r"best practices|key differences|product updates|funnel|webinar|conference|summit|takes on|appointed|expands|announces|"
    r"recruitment agenc(y|ies)|staffing agenc(y|ies)|agency (for|in)|recruitment specialists|recruitment and visa|visa services|"
    r"executive search (in|for)|headhunters? \w+,|consultants based|companies based|firms based|software (for|in|budget)|explained|everything you|"
    r"strategies|trends|insights|report|statistics|salary guide|how long)\b|\(20\d\d\)|\s[-–]\s\d{1,2}\s\w{3}\s20\d\d", re.I)
_JOB_TEXT = re.compile(
    r"apply (now|today|for this)|job description|responsibilit|requirements|qualifications|full[- ]time|part[- ]time|permanent|"
    r"fixed[- ]term|contract (role|position)|salary|years of experience|about the role|the role|what you('|’)ll do|you will|"
    r"we are (looking|seeking)|we're (looking|seeking)|ideal candidate|job type|employment type|reporting to|location:|"
    r"hybrid|on-?site|join our|posted \d|closing date|deadline", re.I)


def looks_like_job(url: str, title: str, snippet: str = "") -> bool:
    """True when a web result looks like a single job posting rather than an article, list or homepage."""
    try:
        u = urlparse(url or "")
    except ValueError:
        return False
    host, path = u.netloc.lower().removeprefix("www."), u.path or "/"
    if _NONJOB_HOST.search(host) or _NONJOB_PATH.search(path) or _NONJOB_TITLE.search(title or ""):
        return False
    if "google.com" in host and "goto" in path:      # Google Jobs listing: the job title already passed the checks above
        return not re.search(r"^[A-Z][a-z]+ [A-Z][a-z]+ [-–] ", title or "")   # "Jane Doe - Recruiter" is a profile, not a job
    if "/companies/" in path and not re.search(r"/jobs?/", path):
        return False                                    # a company profile on a job site, not a posting
    if path.strip("/") == "":
        return False                                    # a site's home page is never one job
    if _JOB_PATH.search(path + ("?" + u.query if u.query else "")) or board_from_url(url):
        return True
    return len(_JOB_TEXT.findall(snippet or "")) >= 2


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
    providers = [(name, os.getenv(env), fn) for name, env, fn in
                 (("tavily", "TAVILY_API_KEY", _tavily), ("serper", "SERPER_API_KEY", _serper)) if os.getenv(env)]
    if not wcfg or not providers:
        return None

    state = load_json(STATE, {})
    month = date.today().strftime("%Y-%m")
    if state.get("month") != month:
        state["month"], state["used"] = month, {}
    state.setdefault("used", {})
    boards = load_json(BOARDS, {})
    all_queries = build_queries(wcfg)
    report = {"providers": {}, "queries": 0, "results": 0, "new_boards": [], "web_jobs": 0,
              "query_cycle_length": len(all_queries)}
    ctx["web_search"] = report
    out, seen_urls = [], set()
    n = wcfg.get("results_per_query", 10)

    for provider, key, fn in providers:
        cap = wcfg.get("monthly_cap", {}).get(provider, 450)
        used = state["used"].get(provider, 0)
        per_day = min(wcfg.get("queries_per_day_by_provider", {}).get(provider, wcfg.get("queries_per_day", 15)),
                      max(0, cap - used))
        pr = {"queries": 0, "used_this_month": used, "monthly_cap": cap}
        report["providers"][provider] = pr
        for q in todays_slice(all_queries, per_day, state):
            try:
                results = fn(http, key, q, q["sites"], wcfg["skip_domains"], n)
            except Exception as e:  # noqa: BLE001
                pr.setdefault("errors", []).append(str(e)[:120])
                log.warning("web search %s: %s", provider, e)
                if any(code in str(e) for code in ("401", "403", "432", "429")):
                    break
                continue
            finally:
                state["used"][provider] = state["used"].get(provider, 0) + 1
                pr["queries"] += 1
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
                    if bid not in boards and len(boards) < wcfg.get("max_discovered_boards", 1500):
                        boards[bid] = {"kind": kind, "slug": slug, "found": today_iso(), "via": q["q"][:80], "fails": 0}
                        report["new_boards"].append(bid)
                    continue  # the board fetcher reads the full posting
                if _skip(url, wcfg["skip_domains"]):
                    continue
                title, company = clean_title(r.get("title"))
                snippet = r.get("snippet") or ""
                if not plausible_job_title(title) or not looks_like_job(url, r.get("title") or title, snippet) \
                        or not ta_function(title, snippet):
                    continue  # keep every recruiting / TA result; sponsorship is judged later like any job
                india_cities = wcfg.get("india_careers", {}).get("cities", [])
                region_hint = next((reg for reg in wcfg["regions"] + wcfg.get("emea_english", {}).get("cities", []) + india_cities
                                    if reg.lower() in q["q"].lower()), "")
                text_country = detect_country(title + " " + snippet)   # the result's own words win
                if region_hint in india_cities and text_country in (None, "IN"):
                    text_country = None
                    region_hint = f"{region_hint}, India"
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
        pr["used_this_month"] = state["used"].get(provider, 0)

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
