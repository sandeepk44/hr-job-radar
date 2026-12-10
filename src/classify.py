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
      \brecruit | \brecrut | \breclut | \bwerving\b | \btalent\b | \bsourc(er|ing\ (specialist|partner|lead|manager))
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
# HR function & seniority
# --------------------------------------------------------------------------

FUNCTIONS = [
    ("Talent Acquisition & Recruiting",
     r"\brecruit|\brecrut|\breclut|\bwerving|talent acquisition|talent partner|\bsourc(er|ing)\b|headhunt|executive search|\bcampus\b|\bstaffing\b|\bhiring\b|talent scout"),
    ("HR Tech & People Analytics",
     r"hris|hrms|people analytics|hr analytics|workday|successfactors|hr system|hr technology|hr tech|hr data|people systems"),
    ("Compensation, Benefits & Payroll",
     r"compensation|benefit|total reward|payroll|entgelt|lohn|reward"),
    ("Learning & Org Development",
     r"learning|l&d|training|organi[sz]ational (development|effectiveness)|talent management|leadership development|personalentwicklung|capability|\bod\b"),
    ("Employee Relations, Engagement & DEI",
     r"employee relations|engagement|employee experience|culture|diversity|inclusion|\bdei\b|wellbeing|employer brand|industrial relations|labou?r relations"),
    ("HR Business Partner / Generalist",
     r"hrbp|business partner|generalist|people partner|personalreferent|hr[- ]adviseur|hr advis|hr manager|people manager|head of (hr|people)|chief people|chro|director.*(hr|human|people)"),
    ("People / HR Operations",
     r"operations|\bops\b|coordinator|administrator|assistant|executive|onboarding|shared services|personnel|personalsachbearbeiter|hr services|hr specialist|hr officer"),
]
_FUNCTIONS = [(name, re.compile(rx, re.I)) for name, rx in FUNCTIONS]


def hr_function(title: str) -> str:
    for name, rx in _FUNCTIONS:
        if rx.search(title):
            return name
    return "HR General"


_SEN = [
    ("Intern", r"\bintern(ship)?\b|\btrainee\b|\bapprentice|werkstudent|praktik|\bstagiaire\b"),
    ("Director+", r"\bchief\b|\bchro\b|\bvp\b|vice president|\bhead of\b|\bdirector\b|\bsvp\b|\bevp\b|\bleiter|\bgm\b"),
    ("Manager", r"\bmanager\b|\blead\b|\bprincipal\b|\bmgr\b|\bteam ?lead"),
    ("Senior", r"\bsenior\b|\bsr\.?\b|\bstaff\b|\biii\b|\bii\b"),
    ("Entry", r"\bassociate\b|\bjunior\b|\bjr\.?\b|\bassistant\b|\bcoordinator\b|\bgraduate\b|\bentry\b|\bfresher\b|\btrainee\b"),
]
_SEN = [(n, re.compile(rx, re.I)) for n, rx in _SEN]


def seniority(title: str) -> str:
    for name, rx in _SEN:
        if rx.search(title):
            return name
    return "Mid"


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
    "GB": ["united kingdom", "uk", "u.k.", "england", "scotland", "wales", "northern ireland", "great britain", "london",
           "manchester", "birmingham", "edinburgh", "glasgow", "leeds", "bristol", "cambridge", "oxford", "reading"],
    "IE": ["ireland", "dublin", "cork", "galway", "limerick"],
    "NL": ["netherlands", "the netherlands", "holland", "amsterdam", "rotterdam", "utrecht", "eindhoven", "the hague", "den haag"],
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


def city_from_location(location: str, country: str | None, city_hint: str | None = None) -> str | None:
    if country == "IN":
        return india_city(location) or india_city(city_hint or "")
    if city_hint:
        return city_hint.strip().title()
    first = re.split(r"[,;/|(]| - ", location or "")[0].strip()
    if not first or re.search(r"remote|anywhere|worldwide|hybrid|multiple", first, re.I):
        return None
    return first[:40]


# --------------------------------------------------------------------------
# Work model & employment type
# --------------------------------------------------------------------------

_INDIA_REMOTE_OK = re.compile(
    r"\b(worldwide|anywhere|global(ly)?|international|india|apac|asia|asia[- ]pacific|south asia|all countries|any location|work from anywhere)\b",
    re.I,
)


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
    """For remote jobs: 'india_ok' if someone in India can do it, else 'restricted'."""
    scope = raw.get("remote_scope")
    if scope is not None and isinstance(scope, list):
        if len(scope) == 0 and raw.get("source") == "himalayas":
            return "india_ok"  # Himalayas: empty restriction list = worldwide
        if any(_INDIA_REMOTE_OK.search(s or "") for s in scope):
            return "india_ok"
        if scope:
            return "restricted"
    loc = raw.get("location") or ""
    if _INDIA_REMOTE_OK.search(loc) or india_city(loc):
        return "india_ok"
    if detect_country(loc):
        return "restricted"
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
