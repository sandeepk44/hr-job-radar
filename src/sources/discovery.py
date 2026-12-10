"""Careers-site discovery by direct probing (no search quota needed).

Many jobs live only on a company's own careers site (Greenhouse, Lever, Ashby, Workable,
Recruitee, SmartRecruiters, Breezy) and are thinly indexed by search engines. For each
candidate employer we guess its board name and ask each platform's public API whether that
board exists. Hits are saved to data/discovered_boards.json and then polled daily.

Candidate employers, in priority order:
  1. employers seen in today's job results and the existing feed (they are hiring now)
  2. official visa-sponsor registers: Dutch IND (all recognised sponsors), then US H-1B and UK
Results (hit or miss) are cached in data/probe_cache.json; misses are retried after 90 days.
"""
from __future__ import annotations

import gzip
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from rapidfuzz import fuzz

from common import DATA, load_json, log, save_json, today_iso
from sponsors import SPONSOR_DIR, is_agency, norm_name

CACHE = DATA / "probe_cache.json"
BOARDS = DATA / "discovered_boards.json"
RETRY_DAYS = 90


def slug_candidates(company: str) -> list[str]:
    n = norm_name(company)
    if not n or len(n) < 3:
        return []
    words = n.split()
    out = ["".join(words)]
    if len(words) > 1:
        out.append("-".join(words))
        if len(words[0]) >= 5:
            out.append(words[0])
    return [s for s in dict.fromkeys(out) if 3 <= len(s) <= 40 and re.fullmatch(r"[a-z0-9-]+", s)]


def _name_ok(found: str | None, company: str) -> bool:
    if not found:
        return False
    return fuzz.token_set_ratio(norm_name(found), norm_name(company)) >= 85


# Each probe returns True (board exists and belongs to this company), or False.
def _greenhouse(http, slug, company):
    d = http.get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}", timeout=15)
    return _name_ok(d.get("name"), company)


def _lever(http, slug, company):
    d = http.get_json(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json", "limit": 1}, timeout=15)
    # Lever returns no company name: accept only exact full-name slugs to avoid collisions
    return isinstance(d, list) and slug.replace("-", "") == norm_name(company).replace(" ", "") and len(slug) >= 5


def _ashby(http, slug, company):
    d = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=15)
    return "jobs" in d and slug.replace("-", "") == norm_name(company).replace(" ", "") and len(slug) >= 5


def _workable(http, slug, company):
    d = http.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{slug}", timeout=15)
    return _name_ok(d.get("name"), company)


def _recruitee(http, slug, company):
    d = http.get_json(f"https://{slug}.recruitee.com/api/offers/", timeout=15)
    offers = d.get("offers") or []
    return bool(offers) and _name_ok(offers[0].get("company_name") or slug, company)


def _smartrecruiters(http, slug, company):
    d = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings", params={"limit": 1}, timeout=15)
    content = d.get("content") or []
    return bool(content) and _name_ok((content[0].get("company") or {}).get("name"), company)


def _breezy(http, slug, company):
    d = http.get_json(f"https://{slug}.breezy.hr/json", timeout=15)
    return isinstance(d, list) and len(d) > 0 and slug.replace("-", "") == norm_name(company).replace(" ", "")


PROBES = [("greenhouse", _greenhouse), ("lever", _lever), ("ashby", _ashby), ("workable", _workable),
          ("recruitee", _recruitee), ("smartrecruiters", _smartrecruiters), ("breezy", _breezy)]


def _register_names(key: str, limit: int) -> list[str]:
    p = SPONSOR_DIR / f"{key}.txt.gz"
    if not p.exists():
        return []
    with gzip.open(p, "rt", encoding="utf-8") as f:
        names = [l for l in f.read().splitlines() if l]
    return names[:limit] if limit else names


def candidate_employers(feed_jobs: list, raws: list, cfg: dict) -> list[str]:
    seen, out = set(), []

    def add(name):
        n = norm_name(name or "")
        if n and n not in seen and not is_agency(name) and n not in ("unknown", "confidential"):
            seen.add(n)
            out.append(name)

    for r in raws:                      # hiring right now
        add(r.get("company"))
    for j in feed_jobs:
        add(j.get("company"))
    for key in cfg.get("registers_in_order", ["nl", "us", "uk"]):
        for n in _register_names(key, cfg.get("register_limit", {}).get(key, 0)):
            add(n)
    return out


def probe(http, cfg, ctx):
    pcfg = cfg.get("discovery", {})
    budget = pcfg.get("probe_requests_per_day", 900)
    cache = load_json(CACHE, {})
    boards = load_json(BOARDS, {})
    max_boards = pcfg.get("max_discovered_boards", 1500)
    retry_before = (date.today() - timedelta(days=RETRY_DAYS)).isoformat()

    todo = []
    for company in candidate_employers(ctx.get("feed_jobs", []), ctx.get("raws", []), pcfg):
        key = norm_name(company)
        c = cache.get(key)
        if c and (c.get("hit") or c.get("checked", "") > retry_before):
            continue
        todo.append(company)
        if len(todo) * len(PROBES) * 2 >= budget:
            break

    found = []

    def check(company):
        for slug in slug_candidates(company):
            for kind, fn in PROBES:
                try:
                    if fn(http, slug, company):
                        return company, kind, slug
                except Exception:  # noqa: BLE001  (404 = no board)
                    continue
        return company, None, None

    with ThreadPoolExecutor(max_workers=8) as ex:
        for company, kind, slug in ex.map(check, todo):
            cache[norm_name(company)] = {"checked": today_iso(), "hit": f"{kind}:{slug}" if kind else None}
            if kind:
                bid = f"{kind}:{slug}"
                if bid not in boards and len(boards) < max_boards:
                    boards[bid] = {"kind": kind, "slug": slug, "found": today_iso(), "via": f"probe:{company}"[:80], "fails": 0}
                    found.append(bid)

    save_json(CACHE, cache)
    save_json(BOARDS, boards)
    ctx["discovery"] = {"companies_checked": len(todo), "boards_found": found, "cache_size": len(cache)}
    log.info("discovery: checked %d employers, found %d new careers sites", len(todo), len(found))
    return []
