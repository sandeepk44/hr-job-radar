"""Keyed aggregator APIs: Adzuna, Jooble, Reed. Each is skipped if its key is not set."""
from __future__ import annotations

import hashlib
import os

from common import DATA, html_to_text, load_json, log, raw_job, save_json, to_iso_date, polite_sleep

ADZUNA_CURRENCY = {"gb": "GBP", "in": "INR", "us": "USD", "de": "EUR", "nl": "EUR", "ca": "CAD",
                   "au": "AUD", "sg": "SGD", "nz": "NZD", "fr": "EUR", "es": "EUR", "it": "EUR",
                   "pl": "PLN", "at": "EUR", "be": "EUR", "ch": "CHF", "za": "ZAR", "br": "BRL", "mx": "MXN"}


def adzuna(http, cfg, ctx):
    app_id, app_key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        return None  # skipped
    b = cfg["budgets"]
    max_days = 30 if ctx["first_run"] else 4
    countries = ["in"] + cfg["abroad"]["adzuna_countries"]
    # Two query styles per country: the HR category, and a keyword sweep for titles
    # that land in other categories (e.g. "Talent Partner" filed under IT).
    queries = [
        {"category": "hr-jobs"},
        {"what_or": "recruiter recruitment recruiting sourcer resourcing headhunter"},
        {"what_phrase": "talent acquisition"},
    ]
    out, calls = [], 0
    for cc in countries:
        for q in queries:
            for page in range(1, b["adzuna_pages_per_query"] + 1):
                if calls >= b["adzuna_calls"]:
                    break
                params = {"app_id": app_id, "app_key": app_key, "results_per_page": 50,
                          "max_days_old": max_days, "sort_by": "date", **q}
                try:
                    data = http.get_json(f"https://api.adzuna.com/v1/api/jobs/{cc}/search/{page}", params=params)
                except Exception as e:  # noqa: BLE001
                    log.warning("adzuna %s %s p%s: %s", cc, q, page, e)
                    break
                calls += 1
                results = data.get("results") or []
                for r in results:
                    loc = r.get("location") or {}
                    if str(r.get("salary_is_predicted")) == "1":  # Adzuna estimates; not real
                        r["salary_min"] = r["salary_max"] = None
                    area = loc.get("area") or []
                    out.append(raw_job(
                        source="adzuna",
                        source_id=str(r.get("id")),
                        title=r.get("title") and html_to_text(r["title"]),
                        company=(r.get("company") or {}).get("display_name", ""),
                        location=loc.get("display_name", ""),
                        country_hint=cc.upper(),
                        city_hint=area[-1] if len(area) >= 3 else None,
                        url=r.get("redirect_url", ""),
                        description=html_to_text(r.get("description")),
                        posted=to_iso_date(r.get("created")),
                        employment_type_raw=" ".join(filter(None, [r.get("contract_time"), r.get("contract_type")])),
                        salary_min=r.get("salary_min"),
                        salary_max=r.get("salary_max"),
                        currency=ADZUNA_CURRENCY.get(cc) if r.get("salary_min") else None,
                        salary_period="year" if r.get("salary_min") else None,
                    ))
                if len(results) < 50:
                    break
                polite_sleep(0.5)
    return out


def _jooble_keys():
    """JOOBLE_KEYS="in=KEY1,ae=KEY2,sa=KEY3" (one key per Jooble country site).
    JOOBLE_API_KEY is used on jooble.org (United States) only - keys are refused on other country sites."""
    keys = {}
    for part in (os.getenv("JOOBLE_KEYS") or "").replace(";", ",").split(","):
        if "=" in part:
            cc, k = part.split("=", 1)
            if cc.strip() and k.strip():
                keys[cc.strip().lower()] = k.strip()
    return keys, os.getenv("JOOBLE_API_KEY")


def jooble(http, cfg, ctx):
    keys, default_key = _jooble_keys()
    if not keys and not default_key:
        return None
    jcfg = cfg["jooble"]
    usage_path = DATA / "jooble_usage.json"
    usage = load_json(usage_path, {})
    cap = jcfg.get("lifetime_cap_per_key", 480)
    per_day = jcfg.get("calls_per_country_per_day", 2)
    report = ctx.setdefault("jooble", {})
    out = []
    for cc, loc in jcfg["countries"].items():
        # Jooble keys are tied to one country site; the plain JOOBLE_API_KEY is used on jooble.org (US) only
        key = keys.get(cc) or (default_key if cc == "us" else None)
        if not key:
            report[cc] = {"skipped": f"add a key from https://{cc}.jooble.org/api/about to JOOBLE_KEYS as {cc}=KEY"}
            continue
        kid = hashlib.sha1(key.encode()).hexdigest()[:8]
        host = "jooble.org" if cc == "us" else f"{cc}.jooble.org"
        got, calls, err = 0, 0, None
        for term in jcfg["terms"]:
            if calls >= per_day:
                break
            if usage.get(kid, 0) >= cap:
                err = f"key reached safety cap ({cap} calls) - get a new key or raise lifetime_cap_per_key"
                break
            try:
                data = http.post_json(f"https://{host}/api/{key}", {"keywords": term, "location": loc, "page": "1"})
            except Exception as e:  # noqa: BLE001
                err = str(e).replace(key, "***")[:120]
                usage[kid] = usage.get(kid, 0) + 1
                break
            calls += 1
            usage[kid] = usage.get(kid, 0) + 1
            for r in data.get("jobs") or []:
                got += 1
                out.append(raw_job(
                    source="jooble",
                    source_id=f"{cc}:{r.get('id')}",
                    title=html_to_text(r.get("title")),
                    company=r.get("company") or "",
                    location=r.get("location") or loc,
                    country_hint=None if cc == "us" else cc.upper(),
                    url=r.get("link", ""),
                    description=html_to_text(r.get("snippet")),
                    posted=to_iso_date(r.get("updated")),
                    employment_type_raw=r.get("type") or "",
                    salary_text=r.get("salary") or "",
                ))
            polite_sleep(0.5)
        report[cc] = {"host": host, "calls": calls, "jobs": got, "key_used_total": usage.get(kid, 0),
                      **({"error": err} if err else {})}
    save_json(usage_path, usage)
    return out


def reed(http, cfg, ctx):
    key = os.getenv("REED_API_KEY")
    if not key:
        return None
    b = cfg["budgets"]
    terms = ["recruiter", "talent acquisition", "resourcing", "sourcer", "recruitment coordinator", "people analytics",
             "recruitment consultant", "HR business partner"]
    out, calls = [], 0
    for term in terms:
        for skip in (0, 100):
            if calls >= b["reed_calls"]:
                break
            try:
                data = http.get_json("https://www.reed.co.uk/api/1.0/search",
                                     params={"keywords": term, "resultsToTake": 100, "resultsToSkip": skip},
                                     auth=(key, ""))
            except Exception as e:  # noqa: BLE001
                log.warning("reed %s: %s", term, e)
                break
            calls += 1
            results = data.get("results") or []
            for r in results:
                out.append(raw_job(
                    source="reed",
                    source_id=str(r.get("jobId")),
                    title=r.get("jobTitle") or "",
                    company=r.get("employerName") or "",
                    location=r.get("locationName") or "",
                    country_hint="GB",
                    url=r.get("jobUrl", ""),
                    description=html_to_text(r.get("jobDescription")),
                    posted=to_iso_date(r.get("date")),
                    salary_min=r.get("minimumSalary"),
                    salary_max=r.get("maximumSalary"),
                    currency=r.get("currency") or ("GBP" if r.get("minimumSalary") else None),
                    salary_period="year" if r.get("minimumSalary") else None,
                ))
            if len(results) < 100:
                break
            polite_sleep(0.5)
    return out
