"""Company career boards with public JSON: Greenhouse, Lever, Ashby, SmartRecruiters.
Only HR titles are kept. Each board's success/failure is recorded for the health report."""
from __future__ import annotations

from common import html_to_text, log, raw_job, to_iso_date, polite_sleep
from classify import is_hr_title


def _board_loop(kind, slugs, fn, http, cfg, ctx):
    out = []
    delay = cfg["budgets"]["company_board_delay_sec"]
    for slug in slugs:
        try:
            jobs = fn(http, slug)
            out.extend(jobs)
            ctx["boards"][f"{kind}:{slug}"] = {"ok": True, "hr_jobs": len(jobs)}
        except Exception as e:  # noqa: BLE001
            ctx["boards"][f"{kind}:{slug}"] = {"ok": False, "error": str(e)[:160]}
            log.info("%s %s failed: %s", kind, slug, e)
        polite_sleep(delay)
    return out


def _greenhouse_one(http, slug):
    data = http.get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"})
    company = data.get("meta", {}).get("name") if isinstance(data.get("meta"), dict) else None
    out = []
    for r in data.get("jobs") or []:
        title = r.get("title") or ""
        if not is_hr_title(title):
            continue
        out.append(raw_job(
            source="greenhouse",
            source_id=f"{slug}:{r.get('id')}",
            title=title,
            company=r.get("company_name") or company or slug.replace("-", " ").title(),
            location=(r.get("location") or {}).get("name", ""),
            url=r.get("absolute_url") or "",
            description=html_to_text(r.get("content")),
            posted=to_iso_date(r.get("first_published") or r.get("updated_at")),
            ats=True,
        ))
    return out


def _lever_one(http, slug):
    data = http.get_json(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"})
    out = []
    for r in data if isinstance(data, list) else []:
        title = r.get("text") or ""
        if not is_hr_title(title):
            continue
        cat = r.get("categories") or {}
        sal = r.get("salaryRange") or {}
        interval = (sal.get("interval") or "").lower()
        desc = r.get("descriptionPlain") or html_to_text(r.get("description"))
        for lst in r.get("lists") or []:
            desc += "\n" + html_to_text(lst.get("content"))
        desc += "\n" + (r.get("additionalPlain") or "")
        out.append(raw_job(
            source="lever",
            source_id=f"{slug}:{r.get('id')}",
            title=title,
            company=slug.replace("-", " ").title(),
            location=cat.get("location") or ", ".join(cat.get("allLocations") or []),
            country_hint=(r.get("country") or None),
            url=r.get("hostedUrl") or r.get("applyUrl") or "",
            description=desc,
            posted=to_iso_date(r.get("createdAt")),
            employment_type_raw=cat.get("commitment") or "",
            workplace_raw=r.get("workplaceType") or "",
            remote=True if (r.get("workplaceType") or "").lower() == "remote" else None,
            salary_min=sal.get("min"),
            salary_max=sal.get("max"),
            currency=sal.get("currency"),
            salary_period="year" if "year" in interval or "annual" in interval else ("month" if "month" in interval else None),
            ats=True,
        ))
    return out


def _ashby_one(http, slug):
    data = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", params={"includeCompensation": "true"})
    out = []
    for r in data.get("jobs") or []:
        title = r.get("title") or ""
        if not is_hr_title(title) or r.get("isListed") is False:
            continue
        addr = ((r.get("address") or {}).get("postalAddress") or {})
        locs = [r.get("location") or ""] + [s.get("location", "") for s in (r.get("secondaryLocations") or [])]
        out.append(raw_job(
            source="ashby",
            source_id=f"{slug}:{r.get('id') or r.get('jobUrl')}",
            title=title,
            company=slug.replace("-", " ").title(),
            location=" / ".join(l for l in locs if l),
            city_hint=addr.get("addressLocality"),
            url=r.get("jobUrl") or r.get("applyUrl") or "",
            description=r.get("descriptionPlain") or html_to_text(r.get("descriptionHtml")),
            posted=to_iso_date(r.get("publishedAt")),
            employment_type_raw=r.get("employmentType") or "",
            workplace_raw=r.get("workplaceType") or "",
            remote=True if r.get("isRemote") else None,
            salary_text=((r.get("compensation") or {}).get("compensationTierSummary") or ""),
            ats=True,
        ))
    return out


def _smartrecruiters_one(http, slug):
    out, offset = [], 0
    while offset < 1000:
        data = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings",
                             params={"limit": 100, "offset": offset})
        content = data.get("content") or []
        for r in content:
            title = r.get("name") or ""
            if not is_hr_title(title):
                continue
            loc = r.get("location") or {}
            desc = ""
            try:  # detail call only for HR matches (few)
                d = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{r.get('id')}")
                secs = ((d.get("jobAd") or {}).get("sections") or {})
                desc = "\n".join(html_to_text((secs.get(k) or {}).get("text")) for k in
                                 ("jobDescription", "qualifications", "additionalInformation", "companyDescription"))
            except Exception:  # noqa: BLE001
                pass
            out.append(raw_job(
                source="smartrecruiters",
                source_id=f"{slug}:{r.get('id')}",
                title=title,
                company=(r.get("company") or {}).get("name") or slug,
                location=", ".join(filter(None, [loc.get("city"), loc.get("region"), loc.get("country")])),
                country_hint=(loc.get("country") or "").upper() or None,
                city_hint=loc.get("city"),
                url=f"https://jobs.smartrecruiters.com/{slug}/{r.get('id')}",
                description=desc,
                posted=to_iso_date(r.get("releasedDate")),
                employment_type_raw=(r.get("typeOfEmployment") or {}).get("label", ""),
                remote=True if loc.get("remote") else None,
                workplace_raw="hybrid" if loc.get("hybrid") else "",
                ats=True,
            ))
        if len(content) < 100:
            break
        offset += 100
    return out


def greenhouse(http, cfg, ctx):
    return _board_loop("greenhouse", ctx["companies"].get("greenhouse", []), _greenhouse_one, http, cfg, ctx)


def lever(http, cfg, ctx):
    return _board_loop("lever", ctx["companies"].get("lever", []), _lever_one, http, cfg, ctx)


def ashby(http, cfg, ctx):
    return _board_loop("ashby", ctx["companies"].get("ashby", []), _ashby_one, http, cfg, ctx)


def smartrecruiters(http, cfg, ctx):
    return _board_loop("smartrecruiters", ctx["companies"].get("smartrecruiters", []), _smartrecruiters_one, http, cfg, ctx)
