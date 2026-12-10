"""Keyed aggregator APIs: Adzuna, Jooble, Reed. Each is skipped if its key is not set."""
from __future__ import annotations

import os

from common import html_to_text, log, raw_job, to_iso_date, polite_sleep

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
        {"what_or": "recruiter recruitment talent hrbp sourcer payroll"},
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


def jooble(http, cfg, ctx):
    key = os.getenv("JOOBLE_API_KEY")
    if not key:
        return None
    b = cfg["budgets"]
    locations = [(c, "IN") for c in cfg["india"]["cities_to_query"]] + \
                [(c, None) for c in cfg["abroad"]["jooble_locations"]]
    terms = ["recruiter", "human resources"]
    out, calls = [], 0
    for loc, cc in locations:
        for term in terms:
            if calls >= b["jooble_calls"]:
                break
            try:
                data = http.post_json(f"https://jooble.org/api/{key}", {"keywords": term, "location": loc, "page": "1"})
            except Exception as e:  # noqa: BLE001
                log.warning("jooble %s %s: %s", loc, term, e)
                continue
            calls += 1
            for r in data.get("jobs") or []:
                out.append(raw_job(
                    source="jooble",
                    source_id=str(r.get("id")),
                    title=html_to_text(r.get("title")),
                    company=r.get("company") or "",
                    location=r.get("location") or loc,
                    country_hint=cc,
                    url=r.get("link", ""),
                    description=html_to_text(r.get("snippet")),
                    posted=to_iso_date(r.get("updated")),
                    employment_type_raw=r.get("type") or "",
                    salary_text=r.get("salary") or "",
                ))
            polite_sleep(0.5)
    return out


def reed(http, cfg, ctx):
    key = os.getenv("REED_API_KEY")
    if not key:
        return None
    b = cfg["budgets"]
    terms = ["recruiter", "talent acquisition", "HR business partner", "HR manager", "people partner", "human resources"]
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
