"""Company career boards with public JSON: Greenhouse, Lever, Ashby, SmartRecruiters.
Only HR titles are kept. Each board's success/failure is recorded for the health report."""
from __future__ import annotations

import re

from common import html_to_text, log, raw_job, to_iso_date, polite_sleep
from classify import is_hr_title


def _board_loop(kind, slugs, fn, http, cfg, ctx):
    out = []
    delay = cfg["budgets"]["company_board_delay_sec"]
    for slug in slugs:
        try:
            jobs = fn(http, slug)
            for j in jobs:
                j["board"] = f"{kind}:{slug}"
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


# --------------------------------------------------------------------------- more careers platforms

def _workable_one(http, slug):
    data = http.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{slug}", params={"details": "true"})
    company = data.get("name") or slug
    out = []
    for r in data.get("jobs") or []:
        title = r.get("title") or ""
        if not is_hr_title(title):
            continue
        locs = r.get("locations") or []
        loc0 = locs[0] if locs else {}
        city = r.get("city") or loc0.get("city")
        country = r.get("country") or loc0.get("country")
        out.append(raw_job(
            source="workable",
            source_id=f"{slug}:{r.get('shortcode') or r.get('id')}",
            title=title,
            company=company,
            location=", ".join(filter(None, [city, r.get("state") or loc0.get("region"), country])),
            country_hint=(loc0.get("countryCode") or "").upper() or None,
            city_hint=city,
            url=r.get("url") or r.get("application_url") or f"https://apply.workable.com/{slug}/",
            description=html_to_text(r.get("description")),
            posted=to_iso_date(r.get("published_on") or r.get("created_at")),
            employment_type_raw=r.get("employment_type") or "",
            remote=True if r.get("telecommuting") else None,
            ats=True,
        ))
    return out


def _recruitee_one(http, slug):
    data = http.get_json(f"https://{slug}.recruitee.com/api/offers/")
    out = []
    for r in data.get("offers") or []:
        title = r.get("title") or ""
        if not is_hr_title(title):
            continue
        out.append(raw_job(
            source="recruitee",
            source_id=f"{slug}:{r.get('id')}",
            title=title,
            company=r.get("company_name") or slug.replace("-", " ").title(),
            location=r.get("location") or ", ".join(filter(None, [r.get("city"), r.get("country")])),
            country_hint=(r.get("country_code") or "").upper() or None,
            city_hint=r.get("city"),
            url=r.get("careers_url") or r.get("careers_apply_url") or f"https://{slug}.recruitee.com/",
            description=html_to_text((r.get("description") or "") + " " + (r.get("requirements") or "")),
            posted=to_iso_date(r.get("published_at") or r.get("created_at")),
            employment_type_raw=r.get("employment_type_code") or "",
            remote=True if r.get("remote") else None,
            workplace_raw="hybrid" if r.get("hybrid") else "",
            ats=True,
        ))
    return out


def _personio_one(http, slug):
    import xml.etree.ElementTree as ET
    out = []
    for tld in ("de", "com"):
        try:
            xml = http.get_text(f"https://{slug}.jobs.personio.{tld}/xml?language=en")
            break
        except Exception:  # noqa: BLE001
            xml = None
    if not xml:
        raise RuntimeError("personio feed not found")
    root = ET.fromstring(xml.encode("utf-8"))
    for p in root.iter("position"):
        g = lambda tag: (p.findtext(tag) or "").strip()  # noqa: E731
        title = g("name")
        if not is_hr_title(title):
            continue
        desc = " ".join(html_to_text(jd.findtext("value")) for jd in p.iter("jobDescription"))
        out.append(raw_job(
            source="personio",
            source_id=f"{slug}:{g('id')}",
            title=title,
            company=g("subcompany") or slug.replace("-", " ").title(),
            location=g("office"),
            city_hint=g("office") or None,
            url=f"https://{slug}.jobs.personio.{tld}/job/{g('id')}",
            description=desc,
            posted=to_iso_date(g("createdAt")),
            employment_type_raw=" ".join([g("employmentType"), g("schedule")]),
            ats=True,
        ))
    return out


def _workday_posted(text):
    from datetime import date, timedelta
    t = (text or "").lower()
    if "today" in t:
        return date.today().isoformat()
    if "yesterday" in t:
        return (date.today() - timedelta(days=1)).isoformat()
    m = re.search(r"(\d+)\+?\s*days?", t)
    return (date.today() - timedelta(days=int(m.group(1)))).isoformat() if m else None


def _workday_one(http, base):
    """base = https://<tenant>.wdN.myworkdayjobs.com/<site>"""
    m = re.match(r"^https?://(([A-Za-z0-9-]+)\.wd\d+\.myworkdayjobs\.com)/([A-Za-z0-9_-]+)", base)
    if not m:
        raise RuntimeError("bad workday url")
    host, tenant, site = m.group(1), m.group(2), m.group(3)
    api = f"https://{host}/wday/cxs/{tenant}/{site}"
    seen, out = set(), []
    for term in ("recruiter", "talent acquisition", "recruitment", "people analytics"):
        r = http.s.post(f"{api}/jobs", json={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": term},
                        timeout=30, headers={"Content-Type": "application/json", "Accept": "application/json"})
        http.calls += 1
        r.raise_for_status()
        for jp in r.json().get("jobPostings") or []:
            path, title = jp.get("externalPath"), jp.get("title") or ""
            if not path or path in seen or not is_hr_title(title):
                continue
            seen.add(path)
            desc, country, loc = "", None, jp.get("locationsText") or ""
            if len(seen) <= 20:
                try:
                    d = http.get_json(f"{api}{path}").get("jobPostingInfo") or {}
                    desc = html_to_text(d.get("jobDescription"))
                    country = (d.get("country") or {}).get("descriptor")
                    loc = d.get("location") or loc
                except Exception:  # noqa: BLE001
                    pass
            out.append(raw_job(
                source="workday",
                source_id=f"{base}:{path}",
                title=title,
                company=tenant.replace("-", " ").title(),
                location=", ".join(filter(None, [loc, country])),
                url=f"https://{host}/{site}{path}",
                description=desc,
                posted=_workday_posted(jp.get("postedOn")),
                employment_type_raw=jp.get("timeType") or "",
                ats=True,
            ))
    return out


def workable(http, cfg, ctx):
    return _board_loop("workable", ctx["companies"].get("workable", []), _workable_one, http, cfg, ctx)


def recruitee(http, cfg, ctx):
    return _board_loop("recruitee", ctx["companies"].get("recruitee", []), _recruitee_one, http, cfg, ctx)


def personio(http, cfg, ctx):
    return _board_loop("personio", ctx["companies"].get("personio", []), _personio_one, http, cfg, ctx)


def workday(http, cfg, ctx):
    return _board_loop("workday", ctx["companies"].get("workday", []), _workday_one, http, cfg, ctx)


def _breezy_one(http, slug):
    data = http.get_json(f"https://{slug}.breezy.hr/json")
    out = []
    for r in data if isinstance(data, list) else []:
        title = r.get("name") or ""
        if not is_hr_title(title):
            continue
        loc = r.get("location") or {}
        country = loc.get("country") or {}
        out.append(raw_job(
            source="breezy",
            source_id=f"{slug}:{r.get('id')}",
            title=title,
            company=(r.get("company") or {}).get("name") or slug.replace("-", " ").title(),
            location=", ".join(filter(None, [loc.get("city"), (loc.get("state") or {}).get("name") if isinstance(loc.get("state"), dict) else loc.get("state"), country.get("name")])),
            country_hint=(country.get("id") or "").upper() or None,
            city_hint=loc.get("city"),
            url=r.get("url") or f"https://{slug}.breezy.hr/",
            description=html_to_text(r.get("description")),
            posted=to_iso_date(r.get("published_date")),
            employment_type_raw=(r.get("type") or {}).get("name", "") if isinstance(r.get("type"), dict) else str(r.get("type") or ""),
            remote=True if loc.get("is_remote") else None,
            ats=True,
        ))
    return out


def _oracle_one(http, base):
    """base = https://<host>.oraclecloud.com/<siteNumber>  (Oracle Recruiting Cloud candidate experience)"""
    m = re.match(r"^https?://([^/]+)/([A-Za-z0-9_]+)$", base)
    if not m:
        raise RuntimeError("bad oracle base")
    host, site = m.group(1), m.group(2)
    api = f"https://{host}/hcmRestApi/resources/latest"
    seen, out = set(), []
    for kw in ("recruiter", "talent acquisition", "recruitment"):
        d = http.get_json(f"{api}/recruitingCEJobRequisitions",
                          params={"onlyData": "true", "expand": "requisitionList.secondaryLocations",
                                  "finder": f'findReqs;siteNumber={site},keyword="{kw}",limit=25,sortBy=POSTING_DATES_DESC'})
        items = (d.get("items") or [{}])[0].get("requisitionList") or []
        for r in items:
            rid, title = str(r.get("Id")), r.get("Title") or ""
            if rid in seen or not is_hr_title(title):
                continue
            seen.add(rid)
            desc = r.get("ShortDescriptionStr") or ""
            try:
                dd = http.get_json(f"{api}/recruitingCEJobRequisitionDetails",
                                   params={"expand": "all", "onlyData": "true", "finder": f'ById;Id="{rid}",siteNumber={site}'})
                it = (dd.get("items") or [{}])[0]
                desc = html_to_text(" ".join(filter(None, [it.get("ExternalDescriptionStr"), it.get("ExternalQualificationsStr"),
                                                          it.get("ExternalResponsibilitiesStr")]))) or desc
            except Exception:  # noqa: BLE001
                pass
            out.append(raw_job(
                source="oracle",
                source_id=f"{base}:{rid}",
                title=title,
                company=host.split(".")[0].upper(),
                location=", ".join(filter(None, [r.get("PrimaryLocation"), r.get("PrimaryLocationCountry")])),
                country_hint=(r.get("PrimaryLocationCountry") or "").upper()[:2] or None,
                url=f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{rid}",
                description=desc,
                posted=to_iso_date(r.get("PostedDate")),
                employment_type_raw=r.get("JobSchedule") or r.get("WorkerType") or "",
                workplace_raw=r.get("WorkplaceType") or "",
                ats=True,
            ))
    return out


def breezy(http, cfg, ctx):
    return _board_loop("breezy", ctx["companies"].get("breezy", []), _breezy_one, http, cfg, ctx)


def oracle(http, cfg, ctx):
    return _board_loop("oracle", ctx["companies"].get("oracle", []), _oracle_one, http, cfg, ctx)
