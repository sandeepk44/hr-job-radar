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
    assert C.hr_function("Senior Technical Recruiter") == "Talent Acquisition & Recruiting"
    assert C.hr_function("HRBP") == "HR Business Partner / Generalist"
    assert C.hr_function("Compensation Analyst") == "Compensation, Benefits & Payroll"
    assert C.hr_function("HRIS Analyst") == "HR Tech & People Analytics"
    assert C.hr_function("Director of Human Resources") != "Talent Acquisition & Recruiting"
    assert C.hr_function("Sourcer, APAC") == "Talent Acquisition & Recruiting"
    assert C.seniority("Head of Talent") == "Director+"
    assert C.seniority("HR Manager") == "Manager"
    assert C.seniority("Sr. Recruiter") == "Senior"
    assert C.seniority("HR Intern") == "Intern"
    assert C.seniority("Recruiter") == "Mid"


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
