"""End-to-end run with fake HTTP responses shaped like each real API."""
import json
import sys
from argparse import Namespace
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import main  # noqa: E402
import sponsors  # noqa: E402

D0 = date.today().isoformat()
EPOCH = int(__import__("time").time()) - 3600

FIXTURES = {
    "himalayas.app": {"jobs": [
        {"title": "Talent Acquisition Partner", "companyName": "Acme Remote", "employmentType": "Full Time",
         "locationRestrictions": [], "description": "<p>Hire great people</p>", "pubDate": EPOCH,
         "applicationLink": "https://himalayas.app/a", "guid": "https://himalayas.app/a",
         "minSalary": 40000, "maxSalary": 60000, "currency": "USD", "salaryPeriod": "annual"},
        {"title": "Technical Recruiter", "companyName": "USCo", "employmentType": "Full Time",
         "locationRestrictions": ["United States"], "description": "US only", "pubDate": EPOCH,
         "applicationLink": "https://himalayas.app/b", "guid": "https://himalayas.app/b"},
    ]},
    "remotive.com": {"jobs": [
        {"id": 1, "url": "https://remotive.com/1", "title": "Recruiting Operations Specialist", "company_name": "Globex",
         "job_type": "contract", "publication_date": D0 + "T10:00:00", "candidate_required_location": "APAC",
         "salary": "$50k - $70k", "description": "<p>Remote APAC</p>"},
    ]},
    "jobicy.com": {"jobs": [
        {"id": 9, "url": "https://jobicy.com/9", "jobTitle": "Senior Full-Cycle Recruiter", "companyName": "Coco",
         "jobGeo": "USA", "jobType": ["Full-Time"], "jobDescription": "<p>US</p>", "pubDate": D0 + "T12:51:19+00:00"},
    ]},
    "remoteok.com": [{"legal": "notice"},
                     {"id": 5, "position": "Backend Engineer", "company": "X", "date": D0 + "T00:00:00+00:00"},
                     {"id": 6, "position": "Recruiter", "company": "Y", "location": "Worldwide",
                      "url": "https://remoteok.com/6", "date": D0 + "T00:00:00+00:00", "description": "Global"}],
    "arbeitnow.com": {"data": [
        {"slug": "s1", "company_name": "Berlin GmbH", "title": "Recruiter (m/w/d)", "remote": False,
         "url": "https://arbeitnow.com/s1", "job_types": ["Full Time"], "location": "Berlin", "created_at": EPOCH,
         "description": "We are looking for a recruiter to join our team in Berlin. You will work with hiring managers on all roles. We offer visa sponsorship and relocation support. Salary EUR 62,000 per year."},
        {"slug": "s2", "company_name": "Koch", "title": "Koch (m/w/d)", "remote": False, "url": "x", "location": "Berlin",
         "created_at": EPOCH, "description": ""},
    ], "links": {"next": None}},
    "boards-api.greenhouse.io/v1/boards/stripe": {"meta": {"name": "Stripe"}, "jobs": [
        {"id": 11, "title": "Recruiting Lead, India", "location": {"name": "Bengaluru, India"},
         "absolute_url": "https://stripe.com/jobs/11", "content": "&lt;p&gt;Lead recruiting in India&lt;/p&gt;",
         "first_published": D0 + "T05:00:00-04:00"},
        {"id": 12, "title": "Talent Acquisition Partner", "location": {"name": "London, UK"},
         "absolute_url": "https://stripe.com/jobs/12", "content": "&lt;p&gt;Partner with leaders&lt;/p&gt;",
         "first_published": D0 + "T05:00:00-04:00"},
        {"id": 13, "title": "Software Engineer", "location": {"name": "Dublin"}, "absolute_url": "x", "content": ""},
    ]},
    "boards-api.greenhouse.io/v1/boards/badslug": Exception("404 Not Found"),
    "api.lever.co/v0/postings/razorpay": [
        {"id": "r1", "text": "Talent Acquisition Specialist", "categories": {"location": "Gurgaon", "commitment": "Full-time"},
         "hostedUrl": "https://jobs.lever.co/razorpay/r1", "descriptionPlain": "Hiring", "createdAt": EPOCH * 1000,
         "country": "IN", "workplaceType": "onsite"},
    ],
    "api.ashbyhq.com/posting-api/job-board/openai": {"jobs": [
        {"id": "a1", "title": "Talent Partner", "location": "Dubai", "isRemote": False, "employmentType": "FullTime",
         "jobUrl": "https://jobs.ashbyhq.com/openai/a1", "descriptionPlain": "Join us in Dubai",
         "publishedAt": D0 + "T00:00:00.000+00:00"},
        {"id": "a2", "title": "Recruiter", "location": "New York, NY", "isRemote": False, "employmentType": "FullTime",
         "jobUrl": "https://jobs.ashbyhq.com/openai/a2", "descriptionPlain": "Applicants must be authorized to work in the US without sponsorship.",
         "publishedAt": D0 + "T00:00:00.000+00:00"},
    ]},
    "api.adzuna.com": {"results": [
        {"id": 777, "title": "Recruitment Manager", "description": "Hiring for plant", "created": D0 + "T03:00:00Z",
         "redirect_url": "https://adzuna/777", "company": {"display_name": "Tata Steel"},
         "location": {"display_name": "Pune, Maharashtra", "area": ["India", "Maharashtra", "Pune"]},
         "salary_min": 900000, "salary_max": 1200000, "salary_is_predicted": "0", "contract_time": "full_time"},
    ]},
    "jooble.org": {"jobs": [
        {"id": 31, "title": "Recruitment Manager", "location": "Dubai", "snippet": "Employment visa provided. AED 18,000 per month",
         "salary": "AED 15,000 - 18,000 per month", "link": "https://jooble/31", "company": "Gulf Co", "updated": D0 + "T00:00:00"},
    ]},
    "reed.co.uk": {"results": [
        {"jobId": 41, "employerName": "Stripe Payments UK Ltd", "jobTitle": "Talent Acquisition Partner", "locationName": "London",
         "minimumSalary": 60000, "maximumSalary": 70000, "date": date.today().strftime("%d/%m/%Y"),
         "jobDescription": "Partner with leaders", "jobUrl": "https://reed/41"},
    ]},
}


class FakeHttp:
    calls = 0

    def _find(self, url):
        self.calls += 1
        best = None
        for k in FIXTURES:
            if k in url and (best is None or len(k) > len(best)):
                best = k
        if best is None:
            raise Exception(f"404 {url}")
        v = FIXTURES[best]
        if isinstance(v, Exception):
            raise v
        return json.loads(json.dumps(v))

    def get_json(self, url, **kw):
        if "smartrecruiters" in url:
            return {"content": []}
        return self._find(url)

    def post_json(self, url, payload, **kw):
        return self._find(url)


def test_end_to_end(tmp_path, monkeypatch):
    for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "JOOBLE_API_KEY", "REED_API_KEY"):
        monkeypatch.setenv(k, "x")
    monkeypatch.setenv("JOOBLE_KEYS", "ae=testkeyae1,in=testkeyin1")
    sp = tmp_path / "sponsors"
    (sp / "manual").mkdir(parents=True)
    (sp / "manual" / "uk_test.csv").write_text("Organisation Name\nStripe Payments UK Ltd\n")
    monkeypatch.setattr(sponsors, "SPONSOR_DIR", sp)
    monkeypatch.setattr(main, "FEED", tmp_path / "jobs.json")
    monkeypatch.setattr(main, "DOCS_DATA", tmp_path)
    monkeypatch.setattr(main, "Http", FakeHttp)
    from sources import ats, remote_boards, aggregators
    for m in (ats, remote_boards, aggregators):
        monkeypatch.setattr(m, "polite_sleep", lambda s: None)
    monkeypatch.setattr(aggregators, "DATA", tmp_path)
    from sources import discovery, web_search
    monkeypatch.setattr(discovery, "CACHE", tmp_path / "probe_cache.json")
    monkeypatch.setattr(discovery, "BOARDS", tmp_path / "boards.json")
    monkeypatch.setattr(discovery, "SPONSOR_DIR", tmp_path / "sponsors")
    monkeypatch.setattr(web_search, "BOARDS", tmp_path / "boards.json")
    monkeypatch.setattr(web_search, "STATE", tmp_path / "ws.json")
    companies = {"greenhouse": ["stripe", "badslug"], "lever": ["razorpay"], "ashby": ["openai"], "smartrecruiters": []}
    real_load = main.load_json
    monkeypatch.setattr(main, "load_json", lambda p, d=None: companies if p.name == "companies.json" else real_load(p, d))

    assert main.run(Namespace(no_sponsors=True, force_sponsors=False, only=None)) == 0
    feed = json.loads((tmp_path / "jobs.json").read_text())
    health = json.loads((tmp_path / "health.json").read_text())
    jobs = {(j["title"], j["company"]): j for j in feed["jobs"]}
    for k in jobs:
        print(k, jobs[k]["bucket"], jobs[k].get("sponsor_level"), jobs[k]["country"], jobs[k]["city"])

    # India
    assert jobs[("Recruiting Lead, India", "Stripe")]["bucket"] == "india"
    assert jobs[("Recruiting Lead, India", "Stripe")]["city"] == "Bengaluru"
    assert jobs[("Talent Acquisition Specialist", "Razorpay")]["city"] == "Gurugram"
    assert jobs[("Recruitment Manager", "Tata Steel")]["city"] == "Pune"
    # remote from India
    assert jobs[("Talent Acquisition Partner", "Acme Remote")]["bucket"] == "remote_india"
    assert jobs[("Recruiting Operations Specialist", "Globex")]["bucket"] == "remote_india"
    assert jobs[("Recruiting Operations Specialist", "Globex")]["employment_type"] == "contract"
    assert ("Technical Recruiter", "USCo") not in jobs          # US-only remote hidden
    assert ("Senior Full-Cycle Recruiter", "Coco") not in jobs
    # abroad
    gb = jobs[("Talent Acquisition Partner", "Stripe Payments UK Ltd")]
    assert gb["bucket"] == "abroad" and gb["sponsor_level"] == "licensed"
    assert gb["salary_check"]["status"] == "meets"
    assert jobs[("Talent Acquisition Partner", "Stripe")]["sponsor_level"] == "licensed"   # partial-name match
    de = jobs[("Recruiter (m/w/d)", "Berlin GmbH")]
    assert de["sponsor_level"] == "stated" and de["relocation"]
    ae = jobs[("Recruitment Manager", "Gulf Co")]
    assert ae["sponsor_level"] == "stated" and ae["currency"] == "AED"
    assert jobs[("Talent Partner", "Openai")]["sponsor_level"] == "employer_standard"
    assert jobs[("Recruiter", "Openai")]["sponsor_level"] == "excluded"
    # language + scope
    assert jobs[("Recruiter (m/w/d)", "Berlin GmbH")]["lang"] == "en"
    assert jobs[("Recruiter (m/w/d)", "Berlin GmbH")]["region"] == "Europe (non-English-speaking)"
    assert jobs[("Recruiter (m/w/d)", "Berlin GmbH")]["emea_non_english"] is True
    assert all(j["function"] != "Other HR" for j in feed["jobs"])
    # health
    assert health["boards"]["greenhouse:badslug"]["ok"] is False
    assert health["boards"]["greenhouse:stripe"]["ok"] is True
    assert health["jooble_by_country"]["ae"]["host"] == "ae.jooble.org"
    assert "skipped" in health["jooble_by_country"]["sa"]          # no key for Saudi site
    assert json.loads((tmp_path / "jooble_usage.json").read_text())

    # second run: a closed board job disappears, others persist
    FIXTURES["boards-api.greenhouse.io/v1/boards/stripe"]["jobs"] = FIXTURES["boards-api.greenhouse.io/v1/boards/stripe"]["jobs"][1:]
    main.run(Namespace(no_sponsors=True, force_sponsors=False, only=None))
    feed2 = json.loads((tmp_path / "jobs.json").read_text())
    titles = {j["title"] for j in feed2["jobs"]}
    assert "Recruiting Lead, India" not in titles
    assert "Recruitment Manager" in titles


def test_nl_register_parser():
    html = "<table><tr><th>Organisation</th><th>KvK number</th></tr>" + "".join(
        f"<tr><td>Company {i} B.V.</td><td>{10000000 + i}</td></tr>" for i in range(1200)) + "</table>"

    class H:
        def get_text(self, url, timeout=60):
            return html
    names = sponsors._fetch_nl(H())
    assert "Company 5 B.V." in names and not any(n.isdigit() for n in names)


def test_us_lca_parser(monkeypatch):
    import io
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active
    ws.append(["CASE_NUMBER", "CASE_STATUS", "VISA_CLASS", "EMPLOYER_NAME"])
    ws.append(["1", "Certified", "H-1B", "Stripe, Inc."])
    ws.append(["2", "Denied", "H-1B", "Nope LLC"])
    ws.append(["3", "Certified", "E-3 Australian", "Aussie Co"])
    buf = io.BytesIO(); wb.save(buf)
    monkeypatch.setenv("US_H1B_URLS", "https://x/LCA_Disclosure_Data_FY2026_Q4.xlsx")

    class H:
        def get_bytes(self, url, timeout=120):
            return buf.getvalue()
    assert sponsors._fetch_us(H()) == {"Stripe, Inc."}


def test_redact(monkeypatch):
    fake = "00000000-1111-2222-3333-444444444444"   # made-up key
    monkeypatch.setenv("JOOBLE_API_KEY", fake)
    monkeypatch.setenv("JOOBLE_KEYS", "ae=abcdef123456,sa=zzzzzz999999")
    monkeypatch.setenv("ADZUNA_APP_KEY", "adzsecret99")
    h = {"e": f"403 for url: https://in.jooble.org/api/{fake}",
         "f": "https://api.adzuna.com/v1/api/jobs/in/search/1?app_id=1&app_key=adzsecret99", "g": "key abcdef123456"}
    out = json.dumps(main.redact(h))
    for sec in (fake, "adzsecret99", "abcdef123456"):
        assert sec not in out
