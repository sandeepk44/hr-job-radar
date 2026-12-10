"""Keyless boards: Himalayas, Remotive, Jobicy, RemoteOK (remote-first) and Arbeitnow (EU)."""
from __future__ import annotations

from common import html_to_text, log, raw_job, to_iso_date, polite_sleep
from classify import is_hr_title


def himalayas(http, cfg, ctx):
    terms = ["recruiter", "talent acquisition", "human resources", "people operations", "HR business partner"]
    pages_budget = cfg["budgets"]["himalayas_pages"]
    per_term = max(1, pages_budget // len(terms))
    out, seen = [], set()
    for term in terms:
        for page in range(1, per_term + 1):
            try:
                data = http.get_json("https://himalayas.app/jobs/api/search", params={"q": term, "page": page})
            except Exception as e:  # noqa: BLE001
                log.warning("himalayas %s p%s: %s", term, page, e)
                break
            jobs = data.get("jobs") or []
            for r in jobs:
                gid = r.get("guid") or r.get("applicationLink")
                if gid in seen:
                    continue
                seen.add(gid)
                restr = r.get("locationRestrictions") or []
                period = (r.get("salaryPeriod") or "").lower()
                out.append(raw_job(
                    source="himalayas",
                    source_id=str(gid),
                    title=r.get("title") or "",
                    company=r.get("companyName") or "",
                    location=", ".join(restr) if restr else "Worldwide (remote)",
                    url=r.get("applicationLink") or gid or "",
                    description=html_to_text(r.get("description") or r.get("excerpt")),
                    posted=to_iso_date(r.get("pubDate")),
                    employment_type_raw=r.get("employmentType") or "",
                    remote=True,
                    remote_scope=restr,
                    salary_min=r.get("minSalary"),
                    salary_max=r.get("maxSalary"),
                    currency=r.get("currency"),
                    salary_period="year" if period.startswith("ann") or period.startswith("year") else (period or None),
                ))
            if len(jobs) < 20:
                break
            polite_sleep(1.0)
    return out


def remotive(http, cfg, ctx):
    # Remotive asks clients to call at most a few times a day: one call.
    data = http.get_json("https://remotive.com/api/remote-jobs", params={"category": "hr"})
    out = []
    for r in data.get("jobs") or []:
        scope = r.get("candidate_required_location") or ""
        out.append(raw_job(
            source="remotive",
            source_id=str(r.get("id")),
            title=r.get("title") or "",
            company=r.get("company_name") or "",
            location=scope or "Remote",
            url=r.get("url") or "",
            description=html_to_text(r.get("description")),
            posted=to_iso_date(r.get("publication_date")),
            employment_type_raw=r.get("job_type") or "",
            remote=True,
            remote_scope=[s.strip() for s in scope.split(",") if s.strip()],
            salary_text=r.get("salary") or "",
        ))
    return out


def jobicy(http, cfg, ctx):
    data = http.get_json("https://jobicy.com/api/v2/remote-jobs", params={"count": 100, "industry": "hr"})
    out = []
    for r in data.get("jobs") or []:
        geo = r.get("jobGeo") or ""
        period = (r.get("salaryPeriod") or "").lower()
        out.append(raw_job(
            source="jobicy",
            source_id=str(r.get("id")),
            title=html_to_text(r.get("jobTitle")),
            company=r.get("companyName") or "",
            location=geo or "Remote",
            url=r.get("url") or "",
            description=html_to_text(r.get("jobDescription") or r.get("jobExcerpt")),
            posted=to_iso_date(r.get("pubDate")),
            employment_type_raw=" ".join(r.get("jobType") or []),
            remote=True,
            remote_scope=[s.strip() for s in geo.split(",") if s.strip()],
            salary_min=r.get("salaryMin") or r.get("annualSalaryMin"),
            salary_max=r.get("salaryMax") or r.get("annualSalaryMax"),
            currency=r.get("salaryCurrency"),
            salary_period="year" if period.startswith("year") or period.startswith("ann") else (period or None),
        ))
    return out


def remoteok(http, cfg, ctx):
    # RemoteOK terms: link back to remoteok.com (done in the dashboard footer + each job URL).
    data = http.get_json("https://remoteok.com/api", headers={"Accept": "application/json"})
    out = []
    for r in data if isinstance(data, list) else []:
        if not isinstance(r, dict) or "position" not in r:
            continue  # first element is the legal notice
        title = r.get("position") or ""
        if not is_hr_title(title):
            continue
        loc = r.get("location") or ""
        out.append(raw_job(
            source="remoteok",
            source_id=str(r.get("id")),
            title=title,
            company=r.get("company") or "",
            location=loc or "Remote",
            url=r.get("url") or r.get("apply_url") or "",
            description=html_to_text(r.get("description")),
            posted=to_iso_date(r.get("date") or r.get("epoch")),
            remote=True,
            remote_scope=[s.strip() for s in loc.split(",") if s.strip()],
            salary_min=r.get("salary_min") or None,
            salary_max=r.get("salary_max") or None,
            currency="USD" if r.get("salary_min") else None,
            salary_period="year" if r.get("salary_min") else None,
        ))
    return out


def arbeitnow(http, cfg, ctx):
    out = []
    for page in range(1, cfg["budgets"]["arbeitnow_pages"] + 1):
        try:
            data = http.get_json("https://www.arbeitnow.com/api/job-board-api", params={"page": page})
        except Exception as e:  # noqa: BLE001
            log.warning("arbeitnow p%s: %s", page, e)
            break
        jobs = data.get("data") or []
        for r in jobs:
            title = r.get("title") or ""
            if not is_hr_title(title):
                continue
            out.append(raw_job(
                source="arbeitnow",
                source_id=str(r.get("slug")),
                title=title,
                company=r.get("company_name") or "",
                location=r.get("location") or "",
                country_hint="DE",
                url=r.get("url") or "",
                description=html_to_text(r.get("description")),
                posted=to_iso_date(r.get("created_at")),
                employment_type_raw=" ".join(r.get("job_types") or []),
                remote=bool(r.get("remote")),
                sponsor_flag=True if r.get("visa_sponsorship") else None,
            ))
        if not jobs or not (data.get("links") or {}).get("next", True):
            break
        polite_sleep(1.0)
    return out
