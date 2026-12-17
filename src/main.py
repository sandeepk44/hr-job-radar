"""Daily pipeline: fetch -> keep HR titles -> classify -> sponsorship/visa evaluation
-> merge with the existing feed -> write docs/data/jobs.json for the dashboard.

Run locally:  python src/main.py            (keyless sources only unless keys are set)
              python src/main.py --no-sponsors   (skip register downloads)
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "sources"))

import classify as C  # noqa: E402
import insights as INS  # noqa: E402
import language as LANG  # noqa: E402
import sponsors  # noqa: E402
import visa  # noqa: E402
from common import CONFIG, DOCS_DATA, Http, load_json, log, save_json, today_iso  # noqa: E402
from sources import aggregators, ats, discovery, remote_boards, web_search  # noqa: E402

SOURCES = [
    ("web_search", web_search.web_search),   # first: discovers careers sites polled below
    ("adzuna", aggregators.adzuna),
    ("jooble", aggregators.jooble),
    ("reed", aggregators.reed),
    ("himalayas", remote_boards.himalayas),
    ("remotive", remote_boards.remotive),
    ("jobicy", remote_boards.jobicy),
    ("remoteok", remote_boards.remoteok),
    ("arbeitnow", remote_boards.arbeitnow),
    ("discovery", discovery.probe),          # probes employers seen above + sponsor registers for careers sites
    ("greenhouse", ats.greenhouse),
    ("lever", ats.lever),
    ("ashby", ats.ashby),
    ("smartrecruiters", ats.smartrecruiters),
    ("workable", ats.workable),
    ("recruitee", ats.recruitee),
    ("personio", ats.personio),
    ("workday", ats.workday),
    ("breezy", ats.breezy),
    ("oracle", ats.oracle),
]

FEED = DOCS_DATA / "jobs.json"
WEB_SKIP = (load_json(CONFIG / "web_search.json", {}) or {}).get("skip_domains", [])
ATS_SOURCES = {"greenhouse", "lever", "ashby", "smartrecruiters", "workable", "recruitee", "personio", "workday", "breezy", "oracle"}


SECRET_ENV = ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "JOOBLE_API_KEY", "JOOBLE_KEYS", "REED_API_KEY",
              "TAVILY_API_KEY", "SERPER_API_KEY")


def redact(obj):
    """Remove API keys from anything written to the public site (errors can contain request URLs)."""
    import json as _json
    import os as _os
    import re as _re
    text = _json.dumps(obj, ensure_ascii=False)
    secrets = []
    for name in SECRET_ENV:
        v = _os.getenv(name) or ""
        secrets += [x.split("=", 1)[-1] for x in _re.split(r"[,;]", v) if x.strip()]
    for sec in sorted({x.strip() for x in secrets if len(x.strip()) >= 6}, key=len, reverse=True):
        text = text.replace(sec, "***")
    text = _re.sub(r"(/api/)[0-9a-f]{8}-[0-9a-f-]{27,}", r"\1***", text)          # Jooble key in URL path
    text = _re.sub(r"(app_key|app_id|api_key|apikey|key)=[^&\s\"']+", r"\1=***", text, flags=_re.I)
    return _json.loads(text)


def _key(*parts) -> str:
    s = "|".join(sponsors.norm_name(p or "") for p in parts)
    return hashlib.sha1(s.encode()).hexdigest()[:12]


def build_job(raw: dict, cfg: dict, rules: dict, registry, today: str) -> dict | None:
    title = raw["title"]
    full_desc = raw.get("description") or ""
    func = C.ta_function(title, full_desc)
    if not func:
        return None  # outside Talent Acquisition / recruiting-tech scope
    country = C.detect_country(raw["location"], raw.get("country_hint"))
    if raw.get("country_hint") == "IN" and country not in ("IN",) and C.india_city(raw["location"] + " " + (raw.get("city_hint") or "")):
        country = "IN"
    wm, wm_inferred = C.work_model(raw)
    city = C.city_from_location(raw["location"], country, raw.get("city_hint"))
    if wm == "remote" and country != "IN":
        city = None
    scope = C.remote_scope(raw) if wm == "remote" else None
    clause = C.sponsorship_clause(title + "\n" + (raw.get("description") or ""))

    # salary
    smin, smax, cur, per = raw.get("salary_min"), raw.get("salary_max"), raw.get("currency"), raw.get("salary_period")
    if not (smin or smax) and raw.get("salary_text"):
        p = visa.parse_salary_text(raw["salary_text"])
        if p:
            smin, smax, cur, per = p
    try:
        smin = float(smin) if smin else None
        smax = float(smax) if smax else smin
    except (TypeError, ValueError):
        smin = smax = None
    cur = (cur or "").upper() or None
    if (smin or smax) and not cur:
        cur = (rules["countries"].get(country) or {}).get("currency")
    if raw.get("source") == "jooble" and country == "IN" and cur is None and smin:
        cur = "INR"

    ymin, ymax = C.experience_range(full_desc)
    rtype, rbasis, tsize = C.role_type(title, full_desc)
    job = {
        "id": _key(title, raw["company"], city or raw["location"]),
        "title": title,
        "company": raw["company"] or "Unknown",
        "location": raw["location"],
        "country": country,
        "country_name": (rules["countries"].get(country) or {}).get("name") or country or "",
        "city": city,
        "url": raw["url"],
        "sources": [raw["source"]],
        "board": raw.get("board"),
        "posted": raw.get("posted") or today,
        "function": func,
        "seniority": C.seniority(title, ymin),
        "exp_min": ymin, "exp_max": ymax,
        "role_type": rtype, "role_basis": rbasis, "team_size": tsize,
        "employment_type": C.employment_type(raw),
        "work_model": wm,
        "work_model_inferred": wm_inferred,
        "remote_scope": scope,
        "clause": clause,
        "salary_min": smin, "salary_max": smax, "currency": cur, "salary_period": per,
        "salary_min_annual": visa.annual(smin, per), "salary_max_annual": visa.annual(smax, per),
        "description": (raw.get("description") or "")[: cfg["feed"]["description_chars"]],
    }
    lg = LANG.language_signals(title + "\n" + full_desc)
    job.update(
        lang=lg["lang"],
        english_workplace=lg["english_workplace"],
        local_language_required=lg["local_language_required"],
        english_role=lg["lang"] == "en" and not [l for l in lg["local_language_required"] if l != "en"],
        region="India" if country == "IN" else LANG.region_of(country),
        emea_non_english=country in LANG.EMEA_NON_ENGLISH,
    )
    ev = visa.evaluate(job, raw, rules, registry, today)
    if ev.get("bucket") == "hidden":
        return None
    job.update(ev)
    job["urls"] = [raw["url"]]
    job["tags"] = INS.tag_posting(title, full_desc, raw["company"] or "")
    job["full_text"] = len(full_desc) >= 900
    # flatten clause for the client
    job["sponsor_evidence"] = clause.get("evidence")
    job["clause"] = clause["clause"]
    job["relocation"] = clause["relocation"]
    return job


def finalize_insights(jobs: list) -> None:
    """Tags for older entries, and where each posting was found. The same job often appears on a
    careers site and on an aggregator under a slightly different company name, so channels are
    shared across a looser match (title + first word of company + country) as well."""
    groups = {}
    for j in jobs:
        if "tags" not in j:
            j["tags"] = INS.tag_posting(j.get("title", ""), j.get("description") or "", j.get("company") or "")
            j["full_text"] = len(j.get("description") or "") >= 900
        if not j.get("urls"):
            j["urls"] = [j["url"]] if j.get("url") else []
        j["channels"] = INS.channels(j.get("sources"), j.get("url"), j.get("urls"))
        groups.setdefault(INS.loose_key(j), []).append(j)
    for g in groups.values():
        if len(g) > 1:
            union = sorted({c for j in g for c in j["channels"]})
            for j in g:
                j["channels"] = union


def merge(existing: dict, new_jobs: list, boards_ok: set, max_age: int, today: str) -> dict:
    cutoff = (date.fromisoformat(today) - timedelta(days=max_age)).isoformat()
    current_ids = set()
    for j in new_jobs:
        current_ids.add(j["id"])
        old = existing.get(j["id"])
        if old:
            j["first_seen"] = old.get("first_seen", today)
            j["sources"] = sorted(set(old.get("sources", [])) | set(j["sources"]))
            j["urls"] = sorted(set(old.get("urls") or [old.get("url")]) | set(j.get("urls") or [j["url"]]) - {None})
            if len(old.get("description") or "") > len(j.get("description") or ""):
                j["description"] = old["description"]
            if old.get("full_text") and not j.get("full_text"):
                j["tags"], j["full_text"] = old.get("tags", j.get("tags")), True
            j["posted"] = min(filter(None, [old.get("posted"), j.get("posted")]))
        else:
            j["first_seen"] = today
        j["last_seen"] = today
        existing[j["id"]] = j
    out = {}
    for jid, j in existing.items():
        if jid not in current_ids:  # re-check older entries against the current scope rules
            f = C.ta_function(j.get("title", ""), j.get("description", ""))
            if not f:
                continue
            if j.get("sources") == ["web"] and (not web_search.plausible_job_title(j.get("title", ""))
                                                 or not web_search.looks_like_job(j.get("url", ""), j.get("title", ""), j.get("description") or "")
                                                 or web_search._skip(j.get("url", ""), WEB_SKIP)):
                continue
            j["city"] = C.city_from_location(j.get("location", ""), j.get("country")) if j.get("country") != "IN" else j.get("city")
            j["function"] = f
            if "lang" not in j:
                lg = LANG.language_signals(j.get("title", "") + "\n" + (j.get("description") or ""))
                j.update(lang=lg["lang"], english_workplace=lg["english_workplace"],
                         local_language_required=lg["local_language_required"],
                         english_role=lg["lang"] == "en" and not [l for l in lg["local_language_required"] if l != "en"],
                         region="India" if j.get("country") == "IN" else LANG.region_of(j.get("country")),
                         emea_non_english=j.get("country") in LANG.EMEA_NON_ENGLISH)
        if (j.get("posted") or j.get("first_seen") or today) < cutoff:
            continue
        if j.get("board") in boards_ok and jid not in current_ids:
            continue  # the company board was read successfully and the job is gone -> closed
        out[jid] = j
    return out


def run(args) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_json(CONFIG / "search.json")
    rules = load_json(CONFIG / "visa_rules.json")
    companies = load_json(CONFIG / "companies.json", {})
    today = today_iso()

    old_feed = load_json(FEED, {}) or {}
    existing = {j["id"]: j for j in old_feed.get("jobs", [])}
    http = Http()
    ctx = {"first_run": not existing, "companies": companies, "boards": {}, "feed_jobs": list(existing.values())}

    sponsor_meta = {}
    if not args.no_sponsors:
        sponsor_meta = sponsors.refresh(http, force=args.force_sponsors)
    registry = sponsors.Registry()

    health = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sources": {}}
    raws = []
    ctx["raws"] = raws
    only = set(args.only.split(",")) if args.only else None
    for name, fn in SOURCES:
        if only and name not in only:
            continue
        t0 = time.time()
        if name in ATS_SOURCES and not ctx.get("_merged"):
            web_search.merge_discovered(ctx["companies"])  # include careers sites found by web search
            ctx["_merged"] = True
        try:
            res = fn(http, cfg, ctx)
            if res is None:
                health["sources"][name] = {"ok": True, "skipped": "no API key set"}
                continue
            raws.extend(res)
            health["sources"][name] = {"ok": True, "fetched": len(res), "seconds": round(time.time() - t0, 1)}
        except Exception as e:  # noqa: BLE001
            health["sources"][name] = {"ok": False, "error": str(e)[:200]}
            log.warning("source %s failed: %s", name, e)

    jobs, kept_by_source = [], {}
    for raw in raws:
        try:
            j = build_job(raw, cfg, rules, registry, today)
        except Exception as e:  # noqa: BLE001
            log.warning("build failed for %s: %s", raw.get("url"), e)
            continue
        if j:
            jobs.append(j)
            kept_by_source[raw["source"]] = kept_by_source.get(raw["source"], 0) + 1
    for name, n in kept_by_source.items():
        health["sources"].setdefault(name, {})["kept"] = n

    # in-run dedupe (same job from several sources): keep richest, union sources
    by_id = {}
    for j in jobs:
        o = by_id.get(j["id"])
        if not o:
            by_id[j["id"]] = j
            continue
        richer = j if len(j.get("description") or "") > len(o.get("description") or "") else o
        other = o if richer is j else j
        richer["sources"] = sorted(set(richer["sources"]) | set(other["sources"]))
        richer["urls"] = sorted(set(richer.get("urls") or []) | set(other.get("urls") or []))
        rank = visa.LEVELS
        if other.get("sponsor_level") and (not richer.get("sponsor_level") or
                                            rank[other["sponsor_level"]][0] > rank[richer["sponsor_level"]][0]):
            richer["sponsor_level"] = other["sponsor_level"]
        by_id[j["id"]] = richer

    boards_ok = {k for k, v in ctx["boards"].items() if v.get("ok")}
    merged = merge(existing, list(by_id.values()), boards_ok, cfg["max_age_days"], today)
    final = sorted(merged.values(), key=lambda j: (j.get("posted") or "", j.get("first_seen") or ""), reverse=True)
    finalize_insights(final)

    counts = {}
    for j in final:
        counts[j["bucket"]] = counts.get(j["bucket"], 0) + 1
    feed = {
        "generated_at": health["run_at"],
        "count": len(final),
        "counts": counts,
        "levels": {k: v[1] for k, v in visa.LEVELS.items()},
        "languages": LANG.LANG_NAMES,
        "jobs": final,
    }
    save_json(FEED, feed, compact=True)
    health["boards"] = ctx["boards"]
    health["jooble_by_country"] = ctx.get("jooble", {})
    health["web_search"] = ctx.get("web_search", {})
    health["discovery"] = ctx.get("discovery", {})
    web_search.record_board_health(ctx["boards"])
    health["discovered_boards"] = len(load_json(web_search.BOARDS, {}) or {})
    health["sponsor_registers"] = sponsor_meta or load_json(sponsors.META, {})
    health["http_calls"] = http.calls
    health["new_today"] = sum(1 for j in final if j.get("first_seen") == today)
    health["counts"] = counts
    save_json(DOCS_DATA / "health.json", redact(health))
    log.info("feed written: %d jobs %s (new today: %d)", len(final), counts, health["new_today"])
    ok_sources = sum(1 for v in health["sources"].values() if v.get("ok") and not v.get("skipped"))
    return 0 if ok_sources else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-sponsors", action="store_true", help="skip sponsor register refresh")
    ap.add_argument("--force-sponsors", action="store_true", help="re-download sponsor registers now")
    ap.add_argument("--only", help="comma list of sources to run, e.g. himalayas,remotive")
    sys.exit(run(ap.parse_args()))
