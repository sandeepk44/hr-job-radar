"""Rule-based classification: is it an HR job, which HR function, seniority,
location (country / Indian city), work model, employment type, and what the
posting itself says about visa sponsorship. Deterministic so results are
repeatable and need no LLM quota."""
from __future__ import annotations

import re

# --------------------------------------------------------------------------
# HR relevance (title based)
# --------------------------------------------------------------------------

_HR_INCLUDE = re.compile(
    r"""(
      \brecruit | \brecrut | \breclut | \bwerving\b | \btalent\b | \bsourc(er|ing\ (specialist|partner|lead|manager|engineer))
    | \bresourc(ing|er)\b | \bcandidate\ (experience|care)\b | \bworkforce\ analytics\b | \bhiring\ (coordinator|partner|specialist|lead)\b
    | \bpersonal(beschaffung|gewinnung)\b | \bselecci[oó]n\b
    | \bheadhunt | \bexecutive\ search\b | \bcampus\ (hiring|relations) | \bstaffing\ (specialist|coordinator|manager|consultant|partner)
    | \bhr\b | \bhrbp\b | \bhris\b | \bhrms\b | \bhrd\b | \bhuman\ resources?\b | \bhuman\ capital\b | \bpersonnel\b
    | \bpeople\ (partner|operations|ops|team|business|experience|analytics|programs?|lead|manager|director|generalist
                |coordinator|specialist|advisor|adviser|consultant|services|function|and\ culture|&\ culture|officer|systems)
    | \bhead\ of\ people\b | \bchief\ people\b | \b(vp|vice\ president)[ ,-]+(of\ )?people\b | \bpeople\ &\ culture\b | \bp&c\b
    | \btotal\ rewards?\b | \bcompensation\b | \bbenefits\ (manager|specialist|analyst|lead|coordinator|administrator|partner)
    | \bpayroll\b | \blearning\ (and|&)\ development\b | \bl&d\b | \blearning\ (partner|specialist|manager|lead)\b
    | \borgani[sz]ational\ (development|effectiveness)\b | \bemployee\ (relations|experience|engagement|onboarding|success|wellbeing)\b
    | \bemployer\ brand | \bworkforce\ (planning|management)\b | \bindustrial\ relations\b | \blabou?r\ relations\b
    | \b(diversity|inclusion|dei|dei&b)\b.*\b(manager|lead|partner|specialist|director|head)\b
    | \bpersonal(referent|sachbearbeiter|leiter|entwickl|berater|manager|wesen|abteilung|management|marketing)
    | \b(workday|successfactors|oracle)\s+(hcm|hr|recruiting|compensation|payroll|absence|benefits|talent)\b | \bhcm\b
    | \bentgeltabrechn | \blohnbuchhalt | \bpersoneels | \bp&o\b | \bressources\ humaines\b | \brecursos\ humanos\b
    )""",
    re.I | re.X,
)

_HR_EXCLUDE = re.compile(
    r"""(
      \b(patient|participant|clinical|study)\ recruit
    | \bworkers'?\ comp
    | \b(account\ executive|sales\ (manager|executive|representative|director)|business\ development)\b
    | \b(nurse|driver|warehouse|forklift|chef|cook|cleaner|electrician|plumber|welder|teacher|caregiver|care\ assistant)\b
    | \btalent\ (agent|booker|scout)\b(?!.*recruit)
    | \bcustomer\ onboarding\b
    )""",
    re.I | re.X,
)

_TECH_TITLE = re.compile(r"\b(engineer|developer|programmer|scientist|architect|devops|sre)\b", re.I)
_TECH_OK = re.compile(r"\b(hris|hrms|workday|successfactors|people\ analytics|recruit|talent|payroll|hr\ tech)\b", re.I | re.X)

# noise like "£15 per hr", "24hr", "/hr" must not count as "HR"
_HR_NOISE = re.compile(r"(\d+\s*hrs?\b|(per|/|an|a)\s*hr\b|\bhrs\b|\b24\s*hr)", re.I)


def is_hr_title(title: str) -> bool:
    if not title:
        return False
    t = _HR_NOISE.sub(" ", title)
    if not _HR_INCLUDE.search(t):
        return False
    if _HR_EXCLUDE.search(t):
        return False
    if _TECH_TITLE.search(t) and not _TECH_OK.search(t):
        return False
    return True


# --------------------------------------------------------------------------
# Talent Acquisition scope & function
# --------------------------------------------------------------------------
# Scope: recruiting / talent acquisition roles, recruiting-tech & talent/people analytics,
# and HR roles whose description shows recruitment responsibility.

_NOISE_PREFIX = re.compile(r"^\W*(now\s+|urgently\s+)?(recruiting|hiring|we('re| are)\s+(recruiting|hiring))(\s+now)?\s*[:!\-–|]+\s*", re.I)

TA_FUNCTIONS = [
    ("Talent / People Analytics & Recruiting Tech",
     r"\b(talent|recruit\w*|people|workforce|hr|hiring|ta)\s+(analytics|intelligence|insights|data|science|reporting)\b"
     r"|\b(talent|recruiting|recruitment|sourcing)\s+engineer|\b(recruiting|recruitment|talent|ta|hiring)\s+(systems?|technology|tech|tools|platforms?|automation)\b"
     r"|\bats\b|applicant tracking|\bpeople analyst|\bhr data analyst|\bworkday recruiting|\bgreenhouse (admin|administrator)"),
    ("Agency / RPO Recruitment",
     r"recruitment consultant|recruiting consultant|\brpo\b|\bresourcer\b|delivery consultant|recruitment (account|business) manager|360 recruit|\bpersonalberater"),
    ("Executive Search & Leadership Hiring",
     r"executive search|headhunt|leadership hiring|executive (recruit|talent)|search (consultant|associate|researcher)|\bresearch(er)? associate.*search"),
    ("Campus & Early Careers",
     r"\bcampus\b|university (recruit|relations|hiring)|early (careers?|talent)|graduate (recruit|hiring|talent)|emerging talent|intern(ship)? recruit"),
    ("Sourcing & Talent Research",
     r"\bsourc(er|ing)\b|talent (research|mapping|scout)|market mapping|resourcing specialist"),
    ("Recruiting Operations & Coordination",
     r"recruit\w* (coordinator|operations|ops|administrator|assistant|scheduler)|talent acquisition (coordinator|operations|ops|assistant|administrator)"
     r"|\bta (operations|ops|coordinator)\b|interview (coordinator|scheduler)|hiring coordinator|candidate (experience|care)"),
    ("Employer Brand & Talent Attraction",
     r"employer brand|talent attraction|recruitment marketing|talent marketing|recruiting marketing"),
    ("Recruiter / Talent Acquisition",
     r"\brecruit|\brecrut|\breclut|\bwerving|talent acquisition|talent advis|talent partner|\bresourcing\b|personalbeschaffung|personalgewinnung"
     r"|\btalent (lead|manager|specialist|consultant|director|head|business partner)\b|\bhead of talent\b|\bhiring (partner|specialist|lead)\b|\bselecci[oó]n\b"),
]
_TA_FUNCTIONS = [(n, re.compile(rx, re.I)) for n, rx in TA_FUNCTIONS]
_PRODUCT_ENG = re.compile(r"\b(software|backend|back[- ]end|front[- ]?end|full[- ]?stack|mobile|ios|android|site reliability|platform|qa|test)\s+(engineer|developer)", re.I)
_NOT_TA = re.compile(r"talent (management|development|review|programs?)\b(?!.*(acquisition|recruit))|\bpatient recruit|clinical trial", re.I)
_TA_DUTIES = re.compile(r"\brecruit\w*|talent acquisition|\bsourcing\b|\bhiring\b|\binterview(s|ing)?\b|headhunt|\bselection process|job (postings?|adverts?)|\bcandidates?\b", re.I)


# Titles kept out of the feed by request: US IT staffing / recruitment desks, HR business partners,
# payroll and compensation roles (even when they also mention recruiting).
_USER_EXCLUDE = re.compile(
    r"\bus\s*it\b.*\b(staffing|recruit\w*)|\b(staffing|recruit\w*)\b.*\bus\s*it\b|\bus\s+staffing\b|"
    r"\bhrbp\b|\b(hr|human\s+resources?|people)\s+business\s+partners?\b|"
    r"(?<!party )\bpayroll\b|\bcompensation\b|\bcomp\s*(&|and)\s*ben\w*|\bc\s*&\s*b\b", re.I)


def ta_function(title: str, description: str = "") -> str | None:
    """Return the TA sub-function, or None if the job is out of scope."""
    t = _NOISE_PREFIX.sub("", _HR_NOISE.sub(" ", title or "")).strip()
    if not t or _HR_EXCLUDE.search(t) or _USER_EXCLUDE.search(title or ""):
        return None
    if _PRODUCT_ENG.search(t) and not re.search(r"\b(talent|recruiting|recruitment|sourcing) engineer", t, re.I):
        return None  # e.g. "Software Engineer, Recruiting Platform" builds software; not a recruiting role
    if not _NOT_TA.search(t):
        for name, rx in _TA_FUNCTIONS:
            if rx.search(t):
                if name == "Talent / People Analytics & Recruiting Tech" or not (_TECH_TITLE.search(t) and not _TECH_OK.search(t)):
                    return name
    # HR roles with recruitment in scope (needs evidence in the description)
    if is_hr_title(t) and len(_TA_DUTIES.findall(description or "")) >= 3:
        return "HR with Recruitment Scope"
    return None


def hr_function(title: str, description: str = "") -> str:  # backwards compatible name
    return ta_function(title, description) or "Other HR"


_SEN = [
    ("Intern", r"\bintern(ship)?\b|\btrainee\b|\bapprentice|werkstudent|praktik|\bstagiaire\b"),
    ("Director+", r"\bchief\b|\bchro\b|\bvp\b|vice president|\bhead of\b|\bdirector\b|\bsvp\b|\bevp\b|\bleiter|\bgm\b"),
    ("Manager", r"\bmanager\b|\blead\b|\bprincipal\b|\bmgr\b|\bteam ?lead"),
    ("Senior", r"\bsenior\b|\bsr\.?\b|\bstaff\b|\biii\b|\bii\b"),
    ("Entry", r"\bassociate\b|\bjunior\b|\bjr\.?\b|\bassistant\b|\bcoordinator\b|\bgraduate\b|\bentry\b|\bfresher\b|\btrainee\b"),
]
_SEN = [(n, re.compile(rx, re.I)) for n, rx in _SEN]


def seniority(title: str, years_min: int | None = None) -> str:
    """Level from the title; when the title says nothing, use the experience the posting asks for."""
    for name, rx in _SEN:
        if rx.search(title):
            return name
    if years_min is not None:
        if years_min <= 1:
            return "Entry"
        if years_min >= 6:
            return "Senior"
    return "Mid"


# --------------------------------------------------------------------------
# Experience asked for, and whether the role manages people
# --------------------------------------------------------------------------

_NUMWORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split())}
_NUM = r"(\d{1,2}(?:\.\d)?|" + "|".join(_NUMWORDS) + r")"
_YRS = r"\s*(?:\+|plus)?\s*(?:\(\s*\d+\s*\)\s*)?(?:years?|yrs?)\b"
_EXP_RANGE = re.compile(_NUM + r"\s*(?:\+\s*)?(?:-|–|—|to)\s*" + _NUM + _YRS, re.I)
_EXP_SINGLE = re.compile(r"(?:(minimum|min\.?|at\s+least|over|more\s+than|upwards\s+of)\s+(?:of\s+)?)?" + _NUM + r"(\s*\+|\s*plus)?" + _YRS, re.I)
_EXP_CONTEXT = re.compile(r"experience|exp\b|expérience|erfahrung|ervaring|experiencia|esperienza|background|track record|in (a |an )?(recruit|talent|hr|similar|related)|of (recruit|talent|sourcing|full[- ]cycle|hr|progressive|relevant|professional|people)", re.I)
_EXP_NOISE = re.compile(r"years? (old|of age|ago|in business)|founded|established|since|over the (past|last|next)|anniversary|warranty|history|we have been|serving|in operation", re.I)


def _sentence(text: str, a: int, b: int) -> str:
    st = max(text.rfind(". ", 0, a), text.rfind("\n", 0, a)) + 1
    en_candidates = [i for i in (text.find(". ", b), text.find("\n", b)) if i != -1]
    return text[st: min(en_candidates) if en_candidates else len(text)]


def _num(x: str) -> float:
    x = x.lower()
    return float(_NUMWORDS[x]) if x in _NUMWORDS else float(x)


def experience_range(text: str) -> tuple[int | None, int | None]:
    """Years of experience the posting asks for, as (min, max). max is None for 'X+ years'."""
    if not text:
        return None, None
    found = []
    for m in _EXP_RANGE.finditer(text):
        a, b = _num(m.group(1)), _num(m.group(2))
        sent = _sentence(text, m.start(), m.end())
        if _EXP_NOISE.search(sent) or not _EXP_CONTEXT.search(sent + text[m.end(): m.end() + 60]) or not (0 <= a < b <= 30):
            continue
        found.append((m.start(), int(a), int(round(b))))
    for m in _EXP_SINGLE.finditer(text):
        if any(st <= m.start() <= st + 25 for st, _, _ in found):
            continue
        a = _num(m.group(2))
        sent = _sentence(text, m.start(), m.end())
        if _EXP_NOISE.search(sent) or not _EXP_CONTEXT.search(sent + text[m.end(): m.end() + 60]) or not (0 <= a <= 25):
            continue
        found.append((m.start(), int(a), None))
    if not found:
        return None, None
    # The main requirement is normally the first one stated; later ones are usually
    # narrower asides ("2+ years managing a team").
    found.sort()
    return found[0][1], found[0][2]


_LEADER_TITLE = re.compile(r"\b(head\s+of|director|vice\s+president|\bvp\b|\bsvp\b|\bevp\b|chief|\bchro\b|\bcpo\b|global\s+lead(er)?\b|leiter|directeur|directora?)\b", re.I)
_LEAD_TITLE = re.compile(r"\b(team\s*lead(er)?|lead\b|supervisor|coordinator\s+lead|squad\s+lead|teamleiter)", re.I)
_MGR_TITLE = re.compile(r"\b(manager|mgr|management)\b", re.I)
_TEAM_SIZE = re.compile(r"\b(?:manag|lead|leading|supervis|build|grow|scal|coach|develop|oversee|overseeing|run|running)\w*\s+(?:and\s+\w+\s+)?(?:a|the|our|your)?\s*(?:\w+\s+){0,2}team\s+of\s+(?:\d+\s*(?:-|to)\s*)?(\d{1,3})\b|\b(\d{1,3})\s*(?:\+\s*)?direct\s+reports", re.I)
_PEOPLE_MGMT = re.compile(r"""(
   \b(\d+|with|have|has|manage|managing|lead|leading|oversee|overseeing|supervise|supervising)\s+(\w+\s+){0,2}direct\s+reports? |
   \bpeople\s+manag\w*\s+(experience|responsibilit\w*|skills|role|duties|of\b) | \b(experience\s+in|responsible\s+for|including)\s+people\s+manag |
   \bline[- ]manag(e|es|ing)\s+(a|the|\d) | \bline\s+management\s+(of|responsibilit\w*|experience) | \bteam\s+management\s+(experience|responsibilit\w*|of) |
   \b(manag|lead|supervis|coach)\w*\s+(and\s+\w+\s+)?(a|the|our|your|an?\s+\w+)?\s*(high[- ]performing\s+|small\s+|global\s+|regional\s+)?(team|group)\s+of\b |
   \bbuild\w*\s+(and\s+(lead|manag)\w*\s+)?(a|the|your|our)\s+(\w+\s+){0,2}team\s+(from\s+scratch|of\b) |
   (manag|lead|supervis)\w*\s+(a|the|our)\s+(\w+\s+){0,3}(recruit\w*|talent\s+acquisition|ta|sourcing|recruitment|hr|people)\s+team |
   (hire|hiring)\s*,?\s*(train|develop|coach)\w*\s*(,|and)\s*(retain|manag|lead|develop|coach)\w* |
   performance\s+(reviews|management)\s+(of|for)\s+(the\s+|your\s+)?team | managing\s+recruiters | manage\s+recruiters | lead\s+recruiters |
   \b(lead|leads|leading|manag(e|es|ing)|run|runs|running|coach\w*)\s+(the|a|your|our|my)\s+
      (?!hiring\b|interview\w*|business|leadership|client|engineering|product|sales|project|executive|senior|wider|broader|extended|global\s+hiring)(\w+\s+){0,2}team\b(?!\s+(on|with|through|in\s+(hiring|recruit)))
)""", re.I | re.X)
_LEADS_LEADERS = re.compile(r"(manag|lead)\w*\s+(a\s+team\s+of\s+)?(managers|leaders|team\s+leads)|leadership\s+team|head\s+of\s+the\s+function|function\s+head|own\w*\s+the\s+(global|regional|india|apac|emea)?\s*(talent|recruiting|ta|people)\s+(strategy|function)", re.I)
_LEAD_DUTIES = re.compile(r"mentor\w*\s+(junior|other|new|a\s+(small\s+)?team)|guide\s+(a\s+)?(small\s+)?team|supervis\w+|team\s+lead|lead\s+a\s+small\s+team|act\s+as\s+(a\s+)?(team\s+)?lead|day[- ]to[- ]day\s+(guidance|leadership)|oversee\s+(the\s+)?(work|delivery)\s+of", re.I)
_IC_STATED = re.compile(r"individual\s+contributor|\bIC\s+role|no\s+direct\s+reports|without\s+direct\s+reports|hands[- ]on\s+(recruit|individual)", re.I)

ROLE_TYPES = ("ic", "lead", "manager", "leader")


def role_type(title: str, description: str) -> tuple[str, str, int | None]:
    """(type, basis, team_size). type: ic | lead | manager | leader.
    basis says what it rests on: 'title', 'description' or 'title+description'."""
    t, d = title or "", description or ""
    m = _TEAM_SIZE.search(d)
    size = int(next(g for g in m.groups() if g)) if m else None
    if size is not None and not (1 < size <= 500):
        size = None
    people = bool(_PEOPLE_MGMT.search(d)) or size is not None
    stated_ic = bool(_IC_STATED.search(d))
    if _LEADER_TITLE.search(t):
        return "leader", "title", size
    if _LEADS_LEADERS.search(d) and (people or _MGR_TITLE.search(t)):
        return "leader", "description", size
    if stated_ic:
        return "ic", "description", None
    if _MGR_TITLE.search(t):
        if people:
            return "manager", "title+description", size
        # A "Talent Acquisition Manager" with no team in the posting is usually a senior recruiter.
        if len(d) >= 500:
            return "ic", "description", None
        return "manager", "title", size
    if _LEAD_TITLE.search(t):
        return "lead", "title", size
    if people:
        return "manager", "description", size
    if _LEAD_DUTIES.search(d):
        return "lead", "description", size
    return "ic", "title", None


# --------------------------------------------------------------------------
# Location
# --------------------------------------------------------------------------

INDIA_CITIES = {
    "Bengaluru": ["bengaluru", "bangalore", "blr"],
    "Mumbai": ["mumbai", "bombay", "navi mumbai", "thane", "powai", "andheri"],
    "Delhi": ["new delhi", "delhi", "ncr", "delhi ncr"],
    "Gurugram": ["gurugram", "gurgaon"],
    "Noida": ["noida", "greater noida"],
    "Hyderabad": ["hyderabad", "secunderabad", "hitec city", "gachibowli"],
    "Chennai": ["chennai", "madras"],
    "Pune": ["pune", "hinjewadi", "pimpri"],
    "Kolkata": ["kolkata", "calcutta"],
    "Ahmedabad": ["ahmedabad", "gandhinagar", "gift city"],
    "Jaipur": ["jaipur"],
    "Kochi": ["kochi", "cochin", "ernakulam"],
    "Chandigarh": ["chandigarh", "mohali", "panchkula"],
    "Indore": ["indore"],
    "Coimbatore": ["coimbatore"],
    "Thiruvananthapuram": ["thiruvananthapuram", "trivandrum", "technopark"],
    "Lucknow": ["lucknow"],
    "Bhubaneswar": ["bhubaneswar"],
    "Nagpur": ["nagpur"],
    "Vadodara": ["vadodara", "baroda"],
    "Visakhapatnam": ["visakhapatnam", "vizag"],
    "Mysuru": ["mysuru", "mysore"],
    "Mangaluru": ["mangaluru", "mangalore"],
    "Surat": ["surat"],
    "Bhopal": ["bhopal"],
    "Goa": ["goa", "panaji"],
}
_INDIA_CITY_RX = [
    (city, re.compile(r"\b(" + "|".join(re.escape(a) for a in aliases) + r")\b", re.I))
    for city, aliases in INDIA_CITIES.items()
]

COUNTRY_ALIASES = {
    "IN": ["india", "bharat"],
    "GB": ["united kingdom", "uk", "u.k.", "england", "great britain", "scotland", "wales", "northern ireland", "great britain", "london",
           "manchester", "birmingham", "edinburgh", "glasgow", "leeds", "bristol", "cambridge", "oxford", "reading"],
    "IE": ["ireland", "dublin", "cork", "galway", "limerick"],
    "NL": ["netherlands", "the netherlands", "nederland", "holland", "amsterdam", "rotterdam", "utrecht", "eindhoven", "the hague", "den haag"],
    "DE": ["germany", "deutschland", "berlin", "munich", "münchen", "hamburg", "frankfurt", "cologne", "köln", "stuttgart", "düsseldorf", "dusseldorf"],
    "US": ["united states", "usa", "u.s.", "us", "new york", "san francisco", "seattle", "austin", "boston", "chicago",
           "los angeles", "denver", "atlanta", "miami", "dallas", "washington, dc", "bay area"],
    "CA": ["canada", "toronto", "vancouver", "montreal", "montréal", "ottawa", "calgary"],
    "AU": ["australia", "sydney", "melbourne", "brisbane", "perth"],
    "SG": ["singapore"],
    "AE": ["united arab emirates", "uae", "u.a.e", "dubai", "abu dhabi", "sharjah", "ajman", "ras al khaimah", "fujairah", "difc", "jebel ali"],
    "SA": ["saudi arabia", "ksa", "riyadh", "jeddah", "dammam", "khobar"],
    "QA": ["qatar", "doha"],
    "OM": ["oman", "muscat"],
    "KW": ["kuwait"],
    "BH": ["bahrain", "manama"],
    "FR": ["france", "paris"],
    "ES": ["spain", "madrid", "barcelona"],
    "PL": ["poland", "warsaw", "krakow", "kraków"],
    "PT": ["portugal", "lisbon"],
    "CH": ["switzerland", "zurich", "zürich", "geneva"],
    "SE": ["sweden", "stockholm"],
    "JP": ["japan", "tokyo"],
    "PH": ["philippines", "manila"],
    "MY": ["malaysia", "kuala lumpur"],
    "NZ": ["new zealand", "auckland", "wellington", "christchurch"],
    "HK": ["hong kong", "kowloon"],
    "ZA": ["south africa", "johannesburg", "cape town", "durban", "pretoria", "sandton"],
    "KE": ["kenya", "nairobi"],
    "NG": ["nigeria", "lagos", "abuja"],
    "EG": ["egypt", "cairo"],
    "MA": ["morocco", "casablanca"],
    "TR": ["turkey", "türkiye", "istanbul"],
    "AT": ["austria", "vienna", "wien"],
    "BE": ["belgium", "brussels", "antwerp"],
}
_COUNTRY_RX = [
    (code, re.compile(r"(?<![\w.])(" + "|".join(re.escape(a) for a in aliases) + r")(?![\w])", re.I))
    for code, aliases in COUNTRY_ALIASES.items()
]
_US_STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())
_CA_PROVINCES = {"ON", "BC", "QC", "AB", "MB", "NS", "NB", "SK", "NL", "PE"}
_STATE_RX = re.compile(r",\s*([A-Z]{2})\b")


def india_city(text: str) -> str | None:
    for city, rx in _INDIA_CITY_RX:
        if rx.search(text or ""):
            return city
    return None


def detect_country(location: str, hint: str | None = None) -> str | None:
    loc = location or ""
    if india_city(loc):
        return "IN"
    found = []
    for code, rx in _COUNTRY_RX:
        m = rx.search(loc)
        if m:
            found.append((m.start(), code))
    if found:
        found.sort()
        return found[0][1]
    m = _STATE_RX.search(loc)
    if m:
        st = m.group(1)
        if st in _CA_PROVINCES and st not in ("CA",) and st not in _US_STATES:
            return "CA"
        if st in _US_STATES:
            return "US"
    return hint


COUNTRY_WORDS = {
    "india", "bharat", "united kingdom", "uk", "u.k.", "england", "scotland", "wales", "northern ireland", "great britain", "ireland",
    "netherlands", "the netherlands", "nederland", "holland", "germany", "deutschland", "united states", "united states of america",
    "usa", "u.s.", "us", "canada", "australia", "united arab emirates", "uae", "u.a.e", "saudi arabia", "ksa", "kingdom of saudi arabia",
    "qatar", "oman", "bahrain", "france", "spain", "poland", "portugal", "switzerland", "sweden", "japan", "philippines", "malaysia",
    "new zealand", "south africa", "kenya", "nigeria", "egypt", "morocco", "turkey", "türkiye", "austria", "belgium", "italy",
    "denmark", "norway", "finland", "czech republic", "czechia", "romania", "hungary", "greece", "israel", "europe", "emea", "apac",
}


def city_from_location(location: str, country: str | None, city_hint: str | None = None) -> str | None:
    if country == "IN":
        return india_city(location) or india_city(city_hint or "")
    if city_hint:
        return city_hint.strip().title()
    for part in re.split(r"[,;/|(]| - ", location or ""):
        c = part.strip()
        if not c or re.search(r"remote|anywhere|worldwide|hybrid|multiple|\d", c, re.I) or len(c) < 3:
            continue  # skip postcodes, "Remote", empty parts
        if re.fullmatch(r"[A-Z]{2,3}", c) or c.lower() in COUNTRY_WORDS:
            continue  # a country name or code, not a city
        return c[:40]
    return None


# --------------------------------------------------------------------------
# Work model & employment type
# --------------------------------------------------------------------------

_INDIA_REMOTE_OK = re.compile(
    r"\b(worldwide|anywhere|global(ly)?|international|india|apac|apj|asia|asia[- ]pacific|south asia|all countries|any (country|location)|work from anywhere|\bIST\b)\b",
    re.I,
)

# Places that make a remote role country- or region-bound when India isn't also named.
_OTHER_PLACES = re.compile(r"""\b(
  united\ states|america|americas|north\ america|latin\ america|latam|south\ america|central\ america|
  canada|mexico|brazil|argentina|colombia|chile|peru|costa\ rica|
  uk|u\.k\.|united\ kingdom|england|scotland|ireland|europe|european\ union|eu|eea|emea|cet|dach|nordics?|benelux|
  germany|france|spain|portugal|italy|netherlands|belgium|switzerland|austria|poland|romania|bulgaria|greece|sweden|norway|denmark|finland|
  czechia|czech\ republic|hungary|croatia|serbia|ukraine|estonia|latvia|lithuania|turkey|t[uü]rkiye|israel|
  south\ africa|nigeria|kenya|egypt|morocco|ghana|africa|middle\ east|mena|gcc|uae|dubai|saudi\ arabia|qatar|
  pakistan|bangladesh|sri\ lanka|nepal|philippines|vietnam|indonesia|malaysia|thailand|singapore|japan|korea|china|taiwan|hong\ kong|
  australia|new\ zealand|anz|azerbaijan|georgia|armenia|kazakhstan|uzbekistan|kyrgyzstan|mongolia|cambodia|myanmar|
  uruguay|paraguay|bolivia|ecuador|venezuela|guatemala|panama|honduras|el\ salvador|nicaragua|dominican\ republic|jamaica|puerto\ rico|cuba|
  ethiopia|tanzania|uganda|rwanda|tunisia|algeria|jordan|lebanon|kuwait|bahrain|oman|iceland|luxembourg|malta|cyprus|slovakia|slovenia|
  bosnia|albania|north\ macedonia|moldova|belarus|russia|
  new\ york|san\ francisco|bay\ area|los\ angeles|seattle|austin|houston|dallas|chicago|boston|denver|atlanta|miami|toronto|vancouver|london
)\b""", re.I | re.X)

_US_ABBR = re.compile(r"(?<![A-Za-z])(US|USA|U\.S\.A?\.?)(?![A-Za-z])")


def _other_place(text: str) -> bool:
    return bool(_OTHER_PLACES.search(text) or _US_ABBR.search(text))


# Phrases in a description that tie the role to a place. Group 'place' is checked for India.
_RESTRICT_PHRASES = [
    re.compile(r"\bremote\s*[\(\[,:|\-–—]\s*(?P<place>[A-Za-z .]{2,30})", re.I),
    re.compile(r"\b(?P<place>[A-Za-z.]{2,15})[- ]based\s+(candidates|applicants|role|position|remote|only|employees|team members)", re.I),
    re.compile(r"\bremote\s*\(?\s*(?P<place>u\.s\.|us|uk|eu)[- ]based", re.I),
    re.compile(r"\b(must|should|need\ to|needs\ to|required\ to|have\ to)\s+(be\s+)?(currently\s+|permanently\s+)?(based|located|resid\w*|liv\w*)\s+(in|within|on)\s+(?P<place>[^.;\n]{2,80})", re.I),
    re.compile(r"\b(open|available)\s+(only\s+)?to\s+(candidates|applicants|people|those)\s+(who\s+are\s+)?(based|located|resid\w*|living)\s+in\s+(?P<place>[^.;\n]{2,80})", re.I),
    re.compile(r"\b(this|the)\s+(position|role|job)\s+(will\s+be|is)\s+(fully\s+|100%\s+)?remote\s+(in|within|from)\s+(?P<place>[^.;\n]{2,60})", re.I),
    re.compile(r"\bremote\s+(within|across|in)\s+(the\s+)?(?P<place>[A-Za-z .]{2,40})", re.I),
    re.compile(r"\b(looking\s+for|seeking|hiring)\s+(a|an)\s+[^.;\n]{2,60}?\s+based\s+in\s+(the\s+)?(?P<place>[^.;\n]{2,40})", re.I),
    re.compile(r"\b(legally\s+)?(authori[sz]ed|eligible)\s+to\s+work\s+in\s+(?P<place>[^.;\n]{2,50})", re.I),
    re.compile(r"\btime\s?zones?\s+(within|between|of)\s+(?P<place>[^.;\n]{2,40})", re.I),
]
# Signs of a US payroll job (not possible from India).
_US_PAYROLL = re.compile(r"\bw-?2\b|\b401\s?\(?k\)?|\bmedical,\s*dental(,| and)\s*vision\b", re.I)
_INDIA_SPECIFIC = re.compile(r"\b(india|indian|apac|apj|asia|asia[- ]pacific|south asia|\bIST\b|utc\s*\+\s*5)", re.I)
_INDIA_NAMED = re.compile(r"\b(india|indian|apac|apj|asia|asia[- ]pacific|south asia|anywhere|worldwide|any country|globally|\bIST\b|utc\s*\+\s*5)", re.I)


def work_model(raw: dict) -> tuple[str, bool]:
    """Returns (model, inferred). model in onsite | hybrid | remote."""
    blob = " ".join([raw.get("workplace_raw") or "", raw.get("location") or "", raw.get("title") or ""]).lower()
    if "hybrid" in blob:
        return "hybrid", False
    if raw.get("remote") is True or re.search(r"\bremote\b|work from home|\bwfh\b", blob):
        return "remote", False
    if raw.get("remote") is False or re.search(r"on[- ]?site|in[- ]office", blob):
        return "onsite", False
    desc = (raw.get("description") or "")[:3000].lower()
    if re.search(r"\bhybrid\b", desc):
        return "hybrid", True
    if re.search(r"fully remote|100% remote|remote[- ]first", desc):
        return "remote", True
    return "onsite", True


def remote_scope(raw: dict) -> str:
    """For remote jobs: 'india_ok' if someone in India can do it, 'restricted' if tied to another
    country or region, else 'unknown'. Reads location, title and the full description."""
    loc = raw.get("location") or ""
    title = raw.get("title") or ""
    desc = raw.get("description") or ""
    scope = raw.get("remote_scope")
    structured_ok = False
    if scope is not None and isinstance(scope, list):
        if any(_INDIA_REMOTE_OK.search(s or "") for s in scope):
            structured_ok = True
        elif scope:
            return "restricted"
        elif raw.get("source") == "himalayas":
            structured_ok = True  # Himalayas: empty restriction list = worldwide

    # 1. Phrases that tie the role to a place ("Remote (US)", "must be based in Europe").
    text = f"{title}\n{loc}\n{desc}"
    india_named = generic_ok = False
    for rx in _RESTRICT_PHRASES:
        for m in rx.finditer(text):
            place = m.group("place")
            if _INDIA_SPECIFIC.search(place):
                india_named = True
                continue
            if _INDIA_NAMED.search(place):
                generic_ok = True
                continue
            if _other_place(place):
                return "restricted"
    if india_named or re.search(r"\b(open\s+to|for|hiring)\s+(candidates|applicants|talent)\s+(based\s+|located\s+)?(in|from)\s+india\b", desc, re.I):
        return "india_ok"
    # 2. US payroll terms (W-2, 401(k)) mean US employment.
    if _US_PAYROLL.search(text) and not re.search(r"\bindia\b", text, re.I):
        return "restricted"
    # 3. A non-India place in the title ("Recruiter (Remote) - Islamabad, Pakistan").
    tparts = re.split(r"\s[-–—|]\s|\(|\)", title)[1:]
    if any(_other_place(p) and not _INDIA_NAMED.search(p) for p in tparts):
        return "restricted"
    # 4. Location field. A named country outranks generic "worldwide" wording in the text.
    if structured_ok or _INDIA_REMOTE_OK.search(loc) or india_city(loc):
        return "india_ok"
    if detect_country(loc) or _other_place(loc):
        return "restricted"
    # 5. The text says worldwide / anywhere.
    if generic_ok or re.search(r"work from anywhere|from anywhere in the world|\bworldwide\b|any country|fully distributed|globally distributed|remote[- ]first,? (global|worldwide)", desc, re.I):
        return "india_ok"
    return "unknown"


def employment_type(raw: dict) -> str:
    blob = " ".join([raw.get("employment_type_raw") or "", raw.get("title") or ""]).lower()
    if re.search(r"intern|werkstudent|praktik|trainee|apprentice", blob):
        return "internship"
    if re.search(r"freelanc|self[- ]employed|independent contractor", blob):
        return "freelance"
    if re.search(r"contract|contractor|fixed[-_ ]term|temporary|\btemp\b|befristet|interim|locum", blob):
        return "contract"
    if re.search(r"part[-_ ]?time|teilzeit|deeltijd", blob):
        return "part_time"
    return "full_time"


# --------------------------------------------------------------------------
# What the posting says about sponsorship
# --------------------------------------------------------------------------

_NEG = re.compile(
    r"""(
      \b(no|not|unable\ to|cannot|can't|can\ not|do\ not|don't|does\ not|doesn't|will\ not|won't|are\ not\ able\ to|is\ not\ able\ to)\s+
         (be\ able\ to\ )?(offer|provide|support|sponsor|consider)\w*\s*(any\s+)?(visa|work\ permit|immigration|sponsorship|candidates\ requiring)
    | \b(visa\ |work\ permit\ )?sponsorship\s+(is\s+|will\s+)?not\s+(be\s+)?(available|offered|provided|possible|supported)
    | \bno\ (visa\ )?sponsorship\b
    | \bwithout\ (the\ need\ for\ |requiring\ |needing\ )?(current\ or\ future\ )?(visa\ )?sponsorship
    | \bmust\ (already\ )?(have|hold|possess|be\ eligible\ for)\ (the\ |a\ |full\ |valid\ |existing\ |current\ |unrestricted\ )*
         (right|authori[sz]ation|eligibility|permission|work\ permit|visa)\ to\ (work|live)
    | \bmust\ be\ (legally\ )?(authori[sz]ed|eligible|entitled)\ to\ work\ in
    | \b(us|u\.s\.|uk|eu|canadian|australian|singapore)\ citizens?\ (only|or\ permanent)
    | \bcitizens?\ only\b | \bmust\ be\ a\ (citizen|national|permanent\ resident)
    | \bsecurity\ clearance\b
    | \bonly\ (consider\ )?(applicants|candidates)\ (with|who\ (have|hold)|already)\ .{0,40}(right\ to\ work|work\ (authori[sz]ation|permit))
    | \b(saudi|omani|emirati|qatari|kuwaiti|bahraini)\ nationals?\ only
    | \b(locals?|residents?)\ only\b
    )""",
    re.I | re.X,
)

_POS = re.compile(
    r"""(
      \bvisa\ sponsorship\s+(is\s+)?(available|provided|offered|possible|supported|can\ be\ provided)
    | \b(we|company|employer)\s+(can|will|are\ able\ to|is\ able\ to|offer\ to)\s+sponsor
    | \bsponsorship\s+(is\s+)?(available|offered|provided)\b
    | \b(offer|offers|offering|provide|provides|providing)\s+(full\s+|complete\s+)?(visa|work\ permit|immigration)\s+(sponsorship|support|assistance)
    | \bwilling\ to\ sponsor\b | \bopen\ to\ sponsor | \bsponsor(ship)?\ (of\ )?(a\ |your\ )?(work\ )?visa\b
    | \bvisa\ (support|assistance|provided|will\ be\ provided|sponsored|processing\ (support|provided))
    | \bwork\ (permit|visa)\ (support|sponsorship|assistance|provided|will\ be\ provided|sponsored)
    | \bemployment\ visa\ (provided|will\ be\ provided|sponsored)
    | \bcertificate\ of\ sponsorship\b | \bskilled\ worker\ (visa\ )?sponsorship\b
    | \b(eu\ )?blue\ card\ (support|sponsorship|eligible|possible)
    | \bhighly\ skilled\ migrant\b | \bkennismigrant\b
    | \blmia\ (support|provided|approved|available)\b
    | \bopen\ to\ (international|overseas|foreign|global)\ (candidates|applicants|talent)
    | \b(international|overseas)\ (candidates|applicants)\ (are\ )?welcome
    | \bvisa\s*(\+|and|&)\s*(flight|ticket|accommodation)
    )""",
    re.I | re.X,
)

_RELOC = re.compile(
    r"\brelocation\s+(support|assistance|package|allowance|bonus|is\s+(available|provided|offered))\b|\b(we\s+)?(will\s+)?(help|support)\s+(you\s+)?(with\s+)?relocat",
    re.I,
)


def sponsorship_clause(text: str) -> dict:
    t = text or ""
    neg = _NEG.search(t)
    pos = _POS.search(t)
    reloc = _RELOC.search(t)

    def snippet(m):
        if not m:
            return None
        a, b = max(0, m.start() - 60), min(len(t), m.end() + 60)
        return re.sub(r"\s+", " ", t[a:b]).strip()

    if neg:
        return {"clause": "excluded", "evidence": snippet(neg), "relocation": bool(reloc)}
    if pos:
        return {"clause": "offered", "evidence": snippet(pos), "relocation": bool(reloc)}
    return {"clause": "not_mentioned", "evidence": snippet(reloc), "relocation": bool(reloc)}
