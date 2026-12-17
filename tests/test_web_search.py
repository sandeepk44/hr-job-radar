import json
import sys
from argparse import Namespace
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import main  # noqa: E402
import sponsors  # noqa: E402
from sources import web_search as W, ats, remote_boards, aggregators  # noqa: E402

D0 = date.today().isoformat()


def test_board_from_url():
    assert W.board_from_url("https://boards.greenhouse.io/careem/jobs/123") == ("greenhouse", "careem")
    assert W.board_from_url("https://job-boards.greenhouse.io/acme/jobs/9") == ("greenhouse", "acme")
    assert W.board_from_url("https://boards.greenhouse.io/embed/job_app?for=foo&token=1") == ("greenhouse", "foo")
    assert W.board_from_url("https://jobs.lever.co/kitopi/abc-123") == ("lever", "kitopi")
    assert W.board_from_url("https://apply.workable.com/gulfco/j/ABC123/") == ("workable", "gulfco")
    assert W.board_from_url("https://acme.recruitee.com/o/hr-manager") == ("recruitee", "acme")
    assert W.board_from_url("https://acme.jobs.personio.de/job/123") == ("personio", "acme")
    assert W.board_from_url("https://emirates.wd3.myworkdayjobs.com/en-US/External/job/Dubai/HR-Manager_R1") == \
        ("workday", "https://emirates.wd3.myworkdayjobs.com/External")
    assert W.board_from_url("https://www.example.com/careers/hr") is None


def test_clean_title():
    assert W.clean_title("HR Manager at Gulf Co | Careers") == ("HR Manager", "Gulf Co")
    assert W.clean_title("Job Application for Talent Partner at Acme")[0] == "Talent Partner"


def test_query_rotation():
    cfg = json.loads((Path(__file__).resolve().parent.parent / "config" / "web_search.json").read_text())
    qs = W.build_queries(cfg)
    st = {}
    a = W.todays_slice(qs, 15, st)
    b = W.todays_slice(qs, 15, st)
    assert len(a) == 15 and a[0] != b[0] and st["cursor"] == 30


class Resp:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


TAVILY = {"results": [
    {"url": "https://boards.greenhouse.io/careem/jobs/1", "title": "Talent Partner", "content": "visa sponsorship"},
    {"url": "https://emirates.wd3.myworkdayjobs.com/External/job/Dubai/HR-Business-Partner_R1", "title": "HR BP", "content": ""},
    {"url": "https://careers.gulfbank.com/jobs/hr-manager-123", "title": "Recruitment Manager at Gulf Bank | Careers",
     "content": "Kuwait. Employment visa provided with accommodation."},
    {"url": "https://careers.other.com/job/1", "title": "Payroll Manager at Other", "content": "Visa sponsorship available."},
    {"url": "https://www.linkedin.com/jobs/view/1", "title": "Recruiter at X", "content": "visa sponsorship available"},
]}
WORKDAY_LIST = {"jobPostings": [{"title": "Talent Acquisition Partner", "externalPath": "/job/Dubai/HR-Business-Partner_R1",
                                 "locationsText": "Dubai", "postedOn": "Posted Today"}]}
WORKDAY_DETAIL = {"jobPostingInfo": {"jobDescription": "<p>Visa sponsorship is available. Relocation package.</p>",
                                     "location": "Dubai", "country": {"descriptor": "United Arab Emirates"}}}
GREENHOUSE = {"jobs": [{"id": 1, "title": "Talent Partner", "location": {"name": "Dubai, UAE"},
                        "absolute_url": "https://boards.greenhouse.io/careem/jobs/1", "content": "We offer visa sponsorship",
                        "first_published": D0 + "T00:00:00Z"}]}


class S:
    def post(self, url, json=None, timeout=None, headers=None):
        if "tavily" in url:
            return Resp(TAVILY)
        if "myworkdayjobs" in url:
            return Resp(WORKDAY_LIST)
        raise Exception("404 " + url)


class FakeHttp:
    def __init__(self):
        self.s, self.calls = S(), 0

    def get_json(self, url, **kw):
        if "greenhouse.io/v1/boards/careem" in url:
            return GREENHOUSE
        if "myworkdayjobs.com/wday/cxs" in url:
            return WORKDAY_DETAIL
        raise Exception("404 " + url)

    def post_json(self, url, payload, **kw):
        raise Exception("404")

    def get_text(self, url, **kw):
        raise Exception("404")


def test_web_search_end_to_end(tmp_path, monkeypatch):
    for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "JOOBLE_API_KEY", "JOOBLE_KEYS", "REED_API_KEY", "SERPER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-x")
    monkeypatch.setattr(W, "STATE", tmp_path / "ws.json")
    monkeypatch.setattr(W, "BOARDS", tmp_path / "boards.json")
    monkeypatch.setattr(sponsors, "SPONSOR_DIR", tmp_path / "sp")
    monkeypatch.setattr(main, "FEED", tmp_path / "jobs.json")
    monkeypatch.setattr(main, "DOCS_DATA", tmp_path)
    monkeypatch.setattr(main, "Http", FakeHttp)
    for m in (ats, remote_boards, aggregators, W):
        monkeypatch.setattr(m, "polite_sleep", lambda s: None)
    real_load = main.load_json
    empty = {"greenhouse": [], "lever": [], "ashby": [], "smartrecruiters": [], "workable": [], "recruitee": [], "personio": [], "workday": []}
    monkeypatch.setattr(main, "load_json", lambda p, d=None: dict(empty) if p.name == "companies.json" else real_load(p, d))
    monkeypatch.setattr(W, "BOARDS", tmp_path / "boards.json")
    from sources import discovery
    monkeypatch.setattr(discovery, "BOARDS", tmp_path / "boards.json")
    monkeypatch.setattr(discovery, "CACHE", tmp_path / "probe_cache.json")
    monkeypatch.setattr(discovery, "SPONSOR_DIR", tmp_path / "sponsors")
    main.run(Namespace(no_sponsors=True, force_sponsors=False, only="web_search,greenhouse,workday"))

    boards = json.loads((tmp_path / "boards.json").read_text())
    assert "greenhouse:careem" in boards and "workday:https://emirates.wd3.myworkdayjobs.com/External" in boards
    feed = json.loads((tmp_path / "jobs.json").read_text())
    jobs = {(j["title"], j["company"]): j for j in feed["jobs"]}
    for k, j in jobs.items():
        print(k, j["bucket"], j["sponsor_level"], j["country"], j["sources"])
    assert jobs[("Recruitment Manager", "Gulf Bank")]["sponsor_level"] == "stated"
    assert jobs[("Recruitment Manager", "Gulf Bank")]["country"] == "KW"
    assert ("Payroll Manager", "Other") not in jobs                 # outside TA scope
    assert not any("linkedin" in j["url"] for j in feed["jobs"])  # skipped domain
    assert jobs[("Talent Partner", "Careem")]["sponsor_level"] == "stated"   # discovered board polled same run
    wd = jobs[("Talent Acquisition Partner", "Emirates")]
    assert wd["country"] == "AE" and wd["sponsor_level"] == "stated"
    health = json.loads((tmp_path / "health.json").read_text())
    assert health["web_search"]["providers"]["tavily"]["queries"] == 15


def test_looks_like_job():
    from sources.web_search import looks_like_job as L
    # not jobs
    assert not L("https://blog.tascoutsourcing.com/insights/uae-golden-visa-talent-acquisition-strategies",
                 "How UAE Golden Visa Programs Are Changing Talent Acquisition Strategies")
    assert not L("https://www.dover.com/blog/sourcer-vs-recruiter", "Sourcer vs Recruiter: Key Differences (2026)")
    assert not L("https://revenuebase.ai/companies/it-recruiting-firms/netherlands/eindhoven", "Top 9 IT recruiting firms based in Eindhoven")
    assert not L("https://migratemate.co/visa-sponsorship-jobs/recruiting-manager", "Recruiting Manager Jobs in USA with Visa Sponsorship")
    assert not L("https://www.deeprec.ai", "Deep Tech Recruitment | AI and ML Recruitment Agency")
    assert not L("https://footasylum.teamtailor.com/people/4495151-zoe-vose", "Zoe Vose - Talent Acquisition Specialist")
    assert not L("https://events.sijthoffmedia.nl/peopleanalytics2026", "People Analytics 2026")
    # jobs
    assert L("https://bloomberg.avature.net/careers/JobDetail/Senior-Recruiter-Engineering-Pune/46516", "Senior Recruiter, Engineering - Pune")
    assert L("https://www.arbeitnow.com/jobs/companies/robco/senior-talent-acquisition-partner-munich-287852", "Senior Talent Acquisition Partner – RobCo")
    assert L("https://wipo.taleo.net/careersection/wp_2/jobdetail.ftl?job=26340-FT_LT", "Job Description - Talent Acquisition Manager")
    assert L("https://www.google.com/goto?url=abc", "Senior Technical Recruiter")
    assert L("https://algoleap.zohorecruit.com/jobs/Careers/660523000160230768/US-Recruiter", "US Recruiter in Hyderabad")
