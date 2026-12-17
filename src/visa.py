"""Decide, per job: which bucket it belongs to (India / abroad with sponsorship /
remote from India), the strength of the sponsorship evidence, and a salary check
against the statutory threshold where one exists."""
from __future__ import annotations

import re
from datetime import date

from sponsors import is_agency

LEVELS = {
    # key: (rank, label shown in the dashboard)
    "stated": (5, "Sponsorship stated in posting"),
    "employer_standard": (4, "Employer-sponsored visa is standard here"),
    "licensed": (3, "Employer is a licensed visa sponsor"),
    "salary_eligible": (3, "Salary meets Blue Card threshold"),
    "h1b_history": (2, "Employer has filed H-1B petitions"),
    "relocation": (1, "Relocation support mentioned"),
    "unverified": (0, "No sponsorship evidence"),
    "excluded": (-1, "Posting excludes sponsorship"),
}

# ---------------------------------------------------------------- salary

_CUR_SYMBOLS = [("₹", "INR"), ("£", "GBP"), ("€", "EUR"), ("A$", "AUD"), ("C$", "CAD"), ("S$", "SGD"), ("$", "USD")]
_CUR_CODES = r"(INR|GBP|EUR|USD|AED|SAR|QAR|OMR|KWD|BHD|CAD|AUD|SGD|CHF|NZD|PLN)"


def parse_salary_text(text: str):
    """'£40,000 - £45,000 a year', 'AED 15k-20k per month', '$60K' -> (min, max, currency, period)."""
    if not text:
        return None
    t = text.replace(",", "")
    cur = None
    m = re.search(_CUR_CODES, t, re.I)
    if m:
        cur = m.group(1).upper()
    else:
        for sym, code in _CUR_SYMBOLS:
            if sym in t:
                cur = code
                break
    nums, mult = [], 1
    for n, k in re.findall(r"(\d+(?:\.\d+)?)\s*(lpa|lakhs?|lacs?|k|m|l)?\b", t, re.I):
        v = float(n)
        k = (k or "").lower()
        if k == "k":
            v *= 1_000
        elif k == "m":
            v *= 1_000_000
        elif k in ("lpa", "lakh", "lakhs", "lac", "lacs", "l"):
            mult = 100_000
            cur = cur or "INR"
        nums.append(v)
    if mult > 1:
        nums = [v * mult if v < 1000 else v for v in nums]
    nums = [v for v in nums if v >= 10]
    if not nums:
        return None
    tl = t.lower()
    period = "year"
    if re.search(r"per month|/month|a month|monthly|/mo\b|p\.m\.|pm\b", tl):
        period = "month"
    elif re.search(r"per hour|/hour|an hour|hourly|/hr\b|p\.h\.", tl):
        period = "hour"
    elif re.search(r"per day|/day|a day|daily", tl):
        period = "day"
    return min(nums[:2]), max(nums[:2]), cur, period


def annual(v, period):
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return {"month": v * 12, "hour": v * 2080, "day": v * 230, "week": v * 52}.get(period or "year", v)


def _active(thresholds, today):
    cur = None
    for t in sorted(thresholds or [], key=lambda x: x["effective_from"]):
        if t["effective_from"] <= today:
            cur = t
    return cur


def salary_check(country, rules, job, today):
    """Returns dict(status=meets|below|unknown, detail=str) for countries with a salary rule."""
    r = rules["countries"].get(country) or {}
    smax = job.get("salary_max_annual") or job.get("salary_min_annual")
    if not smax or job.get("currency") != r.get("currency"):
        return None
    th = _active(r.get("thresholds"), today)
    if country == "GB":
        mgr = job["seniority"] in ("Manager", "Director+")
        need, label = (th or {}).get("general_annual", 0), "general threshold"
        for hr in r.get("hr_rules", []):
            if (hr["applies_to"] == "manager") == mgr:
                if hr.get("valid_until") and today > hr["valid_until"]:
                    return {"status": "below", "detail": hr.get("after_expiry_note", "")}
                need = max(need, hr["min_annual"]) if mgr else hr["min_annual"]
                label = hr["label"]
        return {"status": "meets" if smax >= need else "below", "detail": f"£{need:,.0f} needed ({label})"}
    if country == "NL" and th:
        need = th["hsm_monthly_under_30"] * 12
        need30 = th["hsm_monthly_30_plus"] * 12
        if smax >= need30:
            return {"status": "meets", "detail": f"Meets HSM threshold for all ages (€{th['hsm_monthly_30_plus']:,}/month)"}
        if smax >= need:
            return {"status": "meets", "detail": f"Meets HSM under-30 threshold (€{th['hsm_monthly_under_30']:,}/month); 30+ needs €{th['hsm_monthly_30_plus']:,}"}
        return {"status": "below", "detail": f"Below HSM threshold (€{th['hsm_monthly_under_30']:,}/month under 30)"}
    if country == "DE" and th:
        need = th["blue_card_annual"]
        return {"status": "meets" if smax >= need else "below", "detail": f"EU Blue Card needs €{need:,.0f}/year"}
    return None


# ---------------------------------------------------------------- main decision

def evaluate(job: dict, raw: dict, rules: dict, registry, today: str | None = None) -> dict:
    today = today or date.today().isoformat()
    country = job["country"]
    clause = job["clause"]
    model_ = job["work_model"]
    agency = is_agency(job["company"])
    r = rules["countries"].get(country) or {**rules["default"], "name": country or "Unknown"}
    out = {"agency": agency, "sponsor_match": None, "salary_check": None, "visa_note": r.get("note", "")}

    # ---- India
    if country == "IN":
        out.update(bucket="india", sponsor_level=None)
        return out

    # ---- Remote
    if model_ == "remote":
        scope = job["remote_scope"]
        if scope == "india_ok":
            out.update(bucket="remote_india", sponsor_level=None,
                       visa_note="Remote role open to candidates in India - no work visa needed. Usually paid as a contractor or through an Employer of Record; check tax/GST (LUT) treatment.")
            return out
        if scope == "unknown" and clause["clause"] != "offered":
            # Remote, but nothing says people in India can apply. Most of these turn out to be
            # US-only, so they're left out of "Remote from India".
            out.update(bucket="hidden", sponsor_level="unverified", hidden_reason="remote_unclear")
            return out
        # remote but restricted to another country -> only useful if they sponsor relocation
        if clause["clause"] != "offered":
            out.update(bucket="hidden", sponsor_level="unverified", hidden_reason="remote_restricted")
            return out

    # ---- Abroad (on-site / hybrid, or restricted-remote with stated sponsorship)
    out["bucket"] = "abroad"
    if clause["clause"] == "excluded":
        out["sponsor_level"] = "excluded"
        return out

    levels = []
    if clause["clause"] == "offered" or raw.get("sponsor_flag"):
        levels.append("stated")
    model = r.get("model")
    if model == "employer_standard":
        levels.append("employer_standard")
    if model == "register":
        key = r.get("register")
        hit = registry.match(key, job["company"]) if registry else None
        if hit:
            out["sponsor_match"] = {"register": key, "name": hit}
            levels.append("h1b_history" if key == "us" else "licensed")
    sc = salary_check(country, rules, job, today)
    out["salary_check"] = sc
    if model == "any_employer" and sc and sc["status"] == "meets":
        levels.append("salary_eligible")
    if clause.get("relocation"):
        levels.append("relocation")
    levels.append("unverified")

    best = max(levels, key=lambda k: LEVELS[k][0])
    out["sponsor_level"] = best
    out["sponsor_signals"] = [k for k in levels if k != "unverified"]
    return out
