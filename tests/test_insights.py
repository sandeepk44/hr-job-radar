import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import insights as I  # noqa: E402


def test_tags():
    t = I.tag_posting("Talent Acquisition Partner", "Full-cycle recruiting using Workday and LinkedIn Recruiter. "
                      "Experience with ChatGPT and AI sourcing tools. Bachelor's degree in Human Resources; CIPD preferred. "
                      "Valid driving licence required. We are a SaaS company.")
    assert "Full-cycle recruiting" in t["sk"]
    assert {"Workday", "LinkedIn Recruiter"} <= set(t["tl"])
    assert "Generative AI / ChatGPT / Copilot" in t["ai"]
    assert "HR / people degree" in t["ql"] and "CIPD" in t["ct"]
    assert "Driving licence" in t["rq"] and "Technology / SaaS" in t["in"]


def test_no_false_degree_or_industry():
    t = I.tag_posting("Recruiter", "You will be reporting to the Head of TA. We offer medical insurance and a high energy team. "
                      "Experience in industrial relations.")
    assert "ql" not in t and "in" not in t
    assert "Data & metrics" not in t.get("sk", [])


def test_channels():
    assert I.channels(["greenhouse"], "https://boards.greenhouse.io/x/1") == ["careers"]
    assert I.channels(["adzuna", "lever"], "https://adzuna.in/x") == ["aggregator", "careers"]
    assert I.channels(["web"], "https://www.linkedin.com/jobs/view/1") == ["linkedin"]
    assert I.channels(["web"], "https://careers.acme.com/job/1") == ["careers"]
    assert I.channels(["web"], "https://www.stepstone.de/job/1") == ["board"]


def test_loose_key():
    a = {"title": "Talent Acquisition Partner (m/f/d)", "company": "Acme GmbH", "country": "DE"}
    b = {"title": "Talent Acquisition Partner - Remote", "company": "ACME Group", "country": "DE"}
    assert I.loose_key(a) == I.loose_key(b)
