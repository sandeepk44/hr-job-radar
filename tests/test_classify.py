import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import classify as C  # noqa: E402
import visa  # noqa: E402
from sponsors import norm_name, is_agency  # noqa: E402


def test_hr_titles_included():
    for t in ["Senior Technical Recruiter", "Talent Acquisition Partner", "HRBP - Engineering", "HR Business Partner",
              "People Operations Manager", "Head of People", "Total Rewards Analyst", "Payroll Specialist",
              "Learning & Development Manager", "HRIS Analyst (Workday)", "Personalreferent (m/w/d)",
              "Recruiting Coordinator", "Chief People Officer", "Employee Relations Lead", "HR Executive",
              "Sourcer, APAC", "Workday HCM Engineer", "Campus Hiring Specialist", "HR-adviseur"]:
        assert C.is_hr_title(t), t


def test_non_hr_titles_excluded():
    for t in ["Software Engineer", "Warehouse Operative £12 per hr", "Data Scientist", "Account Executive",
              "Patient Recruitment Specialist", "Workers Comp Claims Adjuster", "Delivery Driver 40 hrs",
              "Customer Onboarding Specialist", "Product Manager", "Nurse - 12hr shifts"]:
        assert not C.is_hr_title(t), t


def test_function_and_seniority():
    assert C.ta_function("Senior Technical Recruiter") == "Recruiter / Talent Acquisition"
    assert C.ta_function("People Analytics Lead") == "Talent / People Analytics & Recruiting Tech"
    assert C.ta_function("Talent Engineer") == "Talent / People Analytics & Recruiting Tech"
    assert C.ta_function("Sourcer, APAC") == "Sourcing & Talent Research"
    assert C.ta_function("Recruiting Coordinator") == "Recruiting Operations & Coordination"
    assert C.ta_function("Campus Recruiter") == "Campus & Early Careers"
    assert C.ta_function("Executive Search Researcher") == "Executive Search & Leadership Hiring"
    assert C.ta_function("Recruitment Consultant") == "Agency / RPO Recruitment"
    assert C.ta_function("Employer Branding Manager") == "Employer Brand & Talent Attraction"
    assert C.ta_function("HR Business Partner") is None
    assert C.ta_function("HR Generalist", "Own recruitment, sourcing and interviews for all hiring") == "HR with Recruitment Scope"
    assert C.ta_function("Compensation Analyst") is None
    assert C.ta_function("Talent Management Partner") is None
    assert C.ta_function("Recruiting now: Care Assistant") is None
    assert C.ta_function("Software Engineer, Recruiting Platform") is None
    assert C.seniority("Head of Talent") == "Director+"
    assert C.seniority("HR Manager") == "Manager"
    assert C.seniority("Sr. Recruiter") == "Senior"
    assert C.seniority("HR Intern") == "Intern"
    assert C.seniority("Recruiter") == "Mid"


def test_language():
    import language as L
    r = L.language_signals("Join our international team in Amsterdam. Our working language is English and no Dutch is required. You will own recruitment.")
    assert r["lang"] == "en" and r["english_workplace"] and r["local_language_required"] == []
    assert L.language_signals("Fluent German and English required for our recruiter in Berlin with the team.")["local_language_required"] == ["de"]
    assert L.detect("Wir suchen eine/n Recruiter (m/w/d) für unser Team in München. Sie sind verantwortlich für die Personalgewinnung.") == "de"
    assert L.detect("Wij zoeken een recruiter voor ons team in Utrecht. Je bent verantwoordelijk voor de werving van collega's.") == "nl"
    assert L.region_of("DE") == "Europe (non-English-speaking)" and L.region_of("AE") == "Gulf & Middle East"


def test_discovery_slugs_and_probe(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "sources"))
    from sources import discovery as D
    assert D.slug_candidates("Booking.com B.V.") == ["bookingcom", "booking-com", "booking"]
    assert D.slug_candidates("Adyen N.V.") == ["adyen"]

    class H:
        def get_json(self, url, params=None, timeout=None, **kw):
            if url == "https://boards-api.greenhouse.io/v1/boards/adyen":
                return {"name": "Adyen"}
            if url == "https://apply.workable.com/api/v1/widget/accounts/acmegulf":
                return {"name": "Some Other Company"}   # name mismatch -> rejected
            raise Exception("404")
    monkeypatch.setattr(D, "CACHE", tmp_path / "c.json")
    monkeypatch.setattr(D, "BOARDS", tmp_path / "b.json")
    ctx = {"raws": [{"company": "Adyen N.V."}, {"company": "Acme Gulf"}, {"company": "Hays Recruitment"}], "feed_jobs": []}
    D.probe(H(), {"discovery": {"registers_in_order": []}}, ctx)
    boards = json.loads((tmp_path / "b.json").read_text())
    assert list(boards) == ["greenhouse:adyen"]
    cache = json.loads((tmp_path / "c.json").read_text())
    assert "hays recruitment" not in cache and cache["acme gulf"]["hit"] is None


def test_location():
    assert C.detect_country("Bangalore, Karnataka") == "IN"
    assert C.city_from_location("Gurgaon, Haryana", "IN") == "Gurugram"
    assert C.detect_country("London, UK") == "GB"
    assert C.detect_country("Dubai - United Arab Emirates") == "AE"
    assert C.detect_country("San Francisco, CA") == "US"
    assert C.detect_country("Toronto, ON") == "CA"
    assert C.detect_country("Amsterdam") == "NL"
    assert C.detect_country("Somewhere", "DE") == "DE"


def test_remote_scope():
    assert C.remote_scope({"source": "himalayas", "remote_scope": []}) == "india_ok"
    assert C.remote_scope({"source": "remotive", "remote_scope": ["USA Only"]}) == "restricted"
    assert C.remote_scope({"source": "jobicy", "remote_scope": ["APAC"]}) == "india_ok"
    assert C.remote_scope({"source": "x", "remote_scope": [], "location": "Remote - Worldwide"}) == "india_ok"


def test_employment_type():
    assert C.employment_type({"employment_type_raw": "Contract", "title": "Recruiter"}) == "contract"
    assert C.employment_type({"employment_type_raw": "", "title": "HR Intern"}) == "internship"
    assert C.employment_type({"employment_type_raw": "part_time", "title": "HR"}) == "part_time"
    assert C.employment_type({"employment_type_raw": "permanent full_time", "title": "HR"}) == "full_time"


def test_sponsorship_clause():
    assert C.sponsorship_clause("We are unable to offer visa sponsorship for this role.")["clause"] == "excluded"
    assert C.sponsorship_clause("Visa sponsorship is not available.")["clause"] == "excluded"
    assert C.sponsorship_clause("Candidates must have the right to work in the UK.")["clause"] == "excluded"
    assert C.sponsorship_clause("Visa sponsorship is available for the right candidate.")["clause"] == "offered"
    assert C.sponsorship_clause("We can sponsor a Skilled Worker visa.")["clause"] == "offered"
    assert C.sponsorship_clause("Employment visa will be provided along with flight tickets")["clause"] == "offered"
    r = C.sponsorship_clause("Generous relocation package offered.")
    assert r["clause"] == "not_mentioned" and r["relocation"]
    assert C.sponsorship_clause("Great team, flexible hours.")["clause"] == "not_mentioned"


def test_salary_parse():
    assert visa.parse_salary_text("£40,000 - £45,000 a year") == (40000, 45000, "GBP", "year")
    assert visa.parse_salary_text("AED 15k-20k per month") == (15000, 20000, "AED", "month")
    assert visa.parse_salary_text("12-18 LPA") == (1200000, 1800000, "INR", "year")
    assert visa.annual(5000, "month") == 60000


def test_names():
    assert norm_name("Stripe Payments UK Ltd") == "stripe payments"
    assert norm_name("Booking.com B.V.") == "booking com"
    assert is_agency("Hays Specialist Recruitment Ltd")
    assert not is_agency("Stripe")


def test_city_cleanup_and_web_titles():
    assert C.city_from_location("Basildon, CM11DB, UK", "GB") == "Basildon"
    assert C.city_from_location("Amsterdam, Nederland", "NL") == "Amsterdam"
    assert C.city_from_location("UK", "GB") is None
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "sources"))
    from sources.web_search import plausible_job_title as ok
    assert ok("Talent Acquisition Partner") and ok("Senior Recruiter (m/w/d)")
    assert not ok("that's got all the classic red flags. Genuine Dubai employers recruit ...")
    assert not ok("How to become a recruiter in Dubai")


def test_experience_range():
    from classify import experience_range as er
    assert er("Requires 3-5 years of experience in full-cycle recruiting.") == (3, 5)
    assert er("Minimum of 8 years' experience in talent acquisition") == (8, None)
    assert er("5+ years of recruiting experience; 2+ years managing a team") == (5, None)
    assert er("We have been in business for over 50 years. You bring 4 years of experience in recruiting.") == (4, None)
    assert er("at least three years of experience in HR") == (3, None)
    assert er("Founded 20 years ago, we hire globally.") == (None, None)


def test_role_type():
    from classify import role_type as rt
    long_ic = "Partner with hiring managers to fill technical roles end-to-end, source candidates and close offers. " * 6
    assert rt("Talent Acquisition Manager", "You will manage a team of 6 recruiters and own hiring.")[0] == "manager"
    assert rt("Talent Acquisition Manager", long_ic)[0] == "ic"
    assert rt("Head of Talent Acquisition", "")[0] == "leader"
    assert rt("Lead Recruiter", "Full-cycle recruiting.")[0] == "lead"
    assert rt("Recruiter", "Join a team of 20 people. Pipeline Management: track candidates.")[0] == "ic"
    assert rt("Talent Partner", "Build and lead a team of 4 sourcers.") == ("manager", "description", 4)


def test_remote_scope_from_description():
    from classify import remote_scope as rs
    r = lambda loc, d, t="Recruiter": rs({"location": loc, "title": t, "description": d})
    assert r("Remote", "Remote (US) or hybrid in Mountain View") == "restricted"
    assert r("Remote", "You must be based in Europe, or in a timezone within CET+3.") == "restricted"
    assert r("Remote", "This position is 100% remote and open to candidates based in India.") == "india_ok"
    assert r("Remote", "Great team, ping us.") == "unknown"
    assert r("Uruguay", "Hiring top remote talent worldwide.") == "restricted"
    assert r("UK", "Remote - globally distributed workforce. Looking for a Head of People based in the United Kingdom.") == "restricted"
    assert r("Worldwide (remote)", "Work from anywhere.") == "india_ok"
    assert r("Remote", "Join us! Remote within India.") == "india_ok"


def test_user_excluded_titles():
    from classify import ta_function as f
    for t in ["US IT Recruiter", "Sr. US IT Recruiter", "Bench Sales Recruiter - US Staffing", "Manager, HRBP",
              "HR Business Partner - Talent Acquisition", "Human Resource Business Partner", "People Business Partner",
              "Payroll Specialist", "HR & Payroll Analyst", "Compensation Analyst", "26-5029: Talent Acquisition Specialist / US IT Recruiter"]:
        assert f(t, "") is None, t
    assert f("Contract Employee - Recruitment Sourcing - contract (Third Party payroll)", "") is not None
    assert f("Talent Acquisition Partner", "") is not None
