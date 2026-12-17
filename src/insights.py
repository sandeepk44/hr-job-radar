"""Tags each posting with what it asks for (skills, tools, AI, qualifications, certifications,
notable requirements, industry) and with the channels we found it through. The Insights page
counts these tags; the jobs page filters on channels.

Tags are read from the title plus the full description the source gave us. Many job boards
only pass a 200-400 character snippet, so the feed also records whether the text was a full
posting ("full_text") and the Insights page reports that coverage alongside every number."""
from __future__ import annotations

import re
from urllib.parse import urlparse

# --------------------------------------------------------------------------
# What postings ask for. (label, regex). Labels are what the page shows.
# --------------------------------------------------------------------------
_T = {
    "skill": [
        ("Full-cycle recruiting", r"full[- ]?(cycle|life[- ]?cycle)|end[- ]to[- ]end (recruit|hiring|talent)"),
        ("Sourcing", r"\bsourc(e|ing)\b(?! (code|data|system))|passive candidates|headhunt"),
        ("Boolean / X-ray search", r"\bboolean\b|x-?ray search"),
        ("Stakeholder management", r"stakeholder (management|engagement|relationship)|manag\w+ stakeholders|stakeholders? at all levels"),
        ("Hiring manager partnership", r"(partner|work|collaborat)\w* (closely )?with hiring managers|hiring manager (partnership|relationships?|intake)|intake (meeting|session|call)s?"),
        ("Interviewing & assessment", r"\binterview(ing)? (skills|techniques|process|candidates)|competency[- ]based interview|structured interview|assessment cent(er|re)s?|screen(ing)? (and|&) (assess|interview)"),
        ("Offer negotiation & closing", r"offer (negotiation|management|closing)|negotiat\w+ (offers?|salar|compensation)|clos(e|ing) (candidates|offers)"),
        ("Candidate experience", r"candidate experience"),
        ("Employer branding", r"employer brand"),
        ("Recruitment marketing", r"recruitment marketing|talent attraction|social (media )?recruit|job advert|campaigns? to attract"),
        ("Workforce planning", r"workforce planning|headcount planning|hiring plan|capacity planning|demand planning"),
        ("Pipeline / talent pool building", r"talent pools?|talent pipelines?|pipeline (building|management|of candidates)|build(ing)? (a )?(strong |robust |healthy )?pipelines?"),
        ("Talent / market mapping", r"market (mapping|intelligence|insights)|talent mapping|competitor mapping"),
        ("Data & metrics", r"recruit\w* (metrics|data|analytics|kpis?)|\bkpis?\b|data[- ]driven|time[- ]to[- ](hire|fill)|funnel metrics|(recruitment|recruiting|hiring|ta) reporting|reporting (and|&) analytics|reports? on (hiring|recruit\w*)"),
        ("Diversity hiring (DEI)", r"diversity hiring|diverse (talent|slates?|candidates|pipelines?)|inclusive hiring|\bdei\b|\bdeib?\b|equal opportunit\w+ (hiring|recruit)"),
        ("High-volume hiring", r"high[- ]volume|volume hiring|bulk hiring|mass hiring|hiring at scale|walk[- ]?in drives?"),
        ("Technical recruiting", r"technical recruit|tech recruit|it recruit|engineering (hiring|recruit)|recruit\w* (software )?engineers"),
        ("Executive / leadership hiring", r"executive (search|hiring|recruit)|leadership hiring|c-suite|senior leadership (hiring|roles)"),
        ("Campus / early careers", r"campus (hiring|recruit)|early careers|graduate (programme|program|recruit)|university (relations|recruit)|internship program"),
        ("Agency & vendor management", r"agency (management|partners|relationships)|vendor management|manag\w+ (recruitment )?agencies|\brpo\b|msp"),
        ("Onboarding", r"\bonboarding\b|pre[- ]?boarding"),
        ("Compliance & right to work", r"right[- ]to[- ]work|background (check|verification)s?|immigration|work permits?|compliance (with|checks)|gdpr|eeo(c)? compliance|ofccp"),
        ("Compensation knowledge", r"compensation (benchmark|structure|knowledge)|salary benchmark|total rewards"),
        ("Project / programme management", r"project management|program(me)? management|manage multiple (projects|priorities)"),
        ("Coaching & training hiring managers", r"(train|coach)\w* hiring managers|interviewer training|hiring manager training"),
        ("Business development / sales (agency)", r"business development|\bbd\b|win new clients|client acquisition|billings?\b|\bkpis? and targets|cold call"),
    ],
    "tool": [
        ("Workday", r"\bworkday\b"), ("SAP SuccessFactors", r"successfactors"), ("Oracle (Taleo / HCM)", r"\btaleo\b|oracle (hcm|recruiting|cloud)"),
        ("Greenhouse", r"\bgreenhouse\b"), ("Lever", r"\blever\b(?! of)"), ("iCIMS", r"\bicims\b"), ("SmartRecruiters", r"smartrecruiters"),
        ("Ashby", r"\bashby\b"), ("Bullhorn", r"\bbullhorn\b"), ("Jobvite", r"\bjobvite\b"), ("Avature", r"\bavature\b"), ("Teamtailor", r"teamtailor"),
        ("Darwinbox", r"darwinbox"), ("Zoho Recruit", r"zoho recruit"), ("BambooHR", r"bamboohr"), ("Personio", r"\bpersonio\b"),
        ("LinkedIn Recruiter", r"linkedin recruiter|linkedin talent (solutions|insights)|linkedin sales navigator"),
        ("Job portals (Naukri, Indeed, etc.)", r"\bnaukri\b|\bindeed\b|\bmonster\b|\bfoundit\b|\bseek\b|\bstepstone\b|job portals?|job boards?"),
        ("Sourcing tools (SeekOut, hireEZ, Gem)", r"seekout|hireez|hiretual|\bgem\b|\bfetcher\b|amazing hiring|contactout|lusha|apollo\.io"),
        ("Assessment & interview tools", r"hackerrank|codility|hirevue|testgorilla|mettl|hackerearth|codesignal|karat|shl\b"),
        ("CRM / recruitment marketing (Beamery, Phenom)", r"beamery|phenom|\bcrm\b|eightfold|smashfly|radancy"),
        ("ATS (any)", r"\bats\b|applicant tracking"),
        ("HRIS / HCM", r"\bhris\b|\bhcm\b|human capital management system"),
        ("Excel / Google Sheets", r"\bexcel\b|google sheets|spreadsheets?"),
        ("Power BI / Tableau / Looker", r"power ?bi|tableau|looker|data studio|qlik"),
        ("SQL", r"\bsql\b"), ("Python / R", r"\bpython\b|\br programming|\bin r\b"),
        ("MS Office / Google Workspace", r"ms office|microsoft office|office 365|microsoft 365|google workspace|g suite"),
        ("Salesforce", r"salesforce"),
    ],
    "ai": [
        ("Mentions AI at all", r"\bai\b|artificial intelligence|machine learning|\bllms?\b|generative|gen ?ai|chatgpt|copilot|gemini|claude"),
        ("Using AI tools in recruiting", r"ai[- ](powered|driven|enabled|assisted|based) (sourcing|recruit|tools|screening|hiring)|ai (tools|sourcing|in (recruit|hiring|talent))|leverag\w+ ai|use of ai|using ai"),
        ("Generative AI / ChatGPT / Copilot", r"generative ai|gen ?ai|chatgpt|copilot|gemini|claude|\bllms?\b|large language model"),
        ("Prompt writing", r"prompt(s| engineering| writing| design)"),
        ("Automation & workflow tools", r"automat(e|ion|ing) (workflows?|processes|tasks|outreach|scheduling)|workflow automation|zapier|power automate|\brpa\b|apps script"),
        ("Hiring for AI / ML talent", r"(hire|hiring|recruit\w*) (top |world[- ]class )?(ai|ml|machine learning|research) (talent|engineers|researchers|scientists)|ai/ml (hiring|talent|roles)"),
        ("Responsible / ethical AI in hiring", r"(responsible|ethical|fair) (use of )?ai|ai (ethics|bias|governance|regulation)|eu ai act|bias in (ai|algorithms)"),
        ("Data / analytics skills", r"data analy|analytics|dashboards?|insights from data|data[- ]driven|data literacy"),
    ],
    "qual": [
        ("Bachelor's degree", r"bachelor|\bb\.(a|com|sc|tech|e)\b|\b(bcom|btech|bba|bsc)\b|undergraduate degree|graduate degree|university degree|college degree|\bdegree\b(?! of)"),
        ("Master's degree", r"master'?s (degree|in)|\bm\.(a|sc|com)\b|\b(msc|mcom)\b|post[- ]?graduate|\bpg\b(?! &)"),
        ("MBA / PGDM", r"\bmba\b|\bpgdm\b|pgdbm"),
        ("HR / people degree", r"(degree|bachelor\w*|master\w*|mba|pgdm|specialization|specialisation) in (human resources?|hr\b|hrm|personnel|people management)|\bmba[- ](hr|human)|hr specialization"),
        ("Psychology / business degree", r"(degree|bachelor\w*|master\w*) in (\w+ )?(psychology|business|organi[sz]ational)"),
        ("Degree or equivalent experience", r"or equivalent (practical |work |professional )?experience|or equivalent combination|degree (is )?(preferred|a plus|desirable|not required)|no degree"),
    ],
    "cert": [
        ("CIPD", r"\bcipd\b"), ("SHRM-CP / SHRM-SCP", r"\bshrm\b"), ("PHR / SPHR / aPHR (HRCI)", r"\b(a?phr|sphr|gphr|hrci)\b"),
        ("AIRS (CIR, CDR)", r"\bairs\b|certified internet recruiter|certified diversity recruiter|\bcir\b|\bcdr\b"),
        ("LinkedIn Certified Professional Recruiter", r"linkedin certified|certified professional[- ]recruiter"),
        ("REC / recruitment industry body", r"\brec\b (qualification|certificate|member)|recruitment and employment confederation|\bnapc\b|\bcpc\b certif"),
        ("PMP / Six Sigma / Lean", r"\bpmp\b|six sigma|\blean\b certif|prince2"),
        ("People analytics certificate", r"people analytics certif|aihr|\bcphra\b"),
        ("Any HR certification mentioned", r"\bcipd\b|\bshrm\b|\b(a?phr|sphr|gphr)\b|hr certification|certified (hr|human resources)"),
    ],
    "req": [
        ("Driving licence", r"driv(ing|er'?s) licen[cs]e|valid licen[cs]e|own (car|vehicle|transport)|two[- ]wheeler"),
        ("Travel required", r"travel (required|up to|\d+%|domestically|internationally|regularly|frequently|to (client|site|our))|willing(ness)? to travel|\d+\s?% travel"),
        ("Shift / night or US hours", r"night shift|us shift|uk shift|rotational shift|us (time ?zone|hours|business hours)|est hours|pst hours|overlap with (us|est|pst|uk)|evening shift"),
        ("Immediate joiners / short notice", r"immediate(ly)? (joiner|start|availability|joining)|join (immediately|within \d+ (days|weeks))|notice period|serving notice|start asap"),
        ("Security clearance / vetting", r"security clearance|\bsc\b clearance|\bdv\b clearance|baseline (personnel )?security|bpss|vetting|secret clearance|ts/sci"),
        ("Background / reference checks", r"background (check|verification|screening)|reference checks?|criminal record|dbs check|drug (test|screen)"),
        ("Agency (staffing) experience", r"agency (experience|background|recruit)|recruitment agency|staffing (agency|firm|industry)|(360|three sixty)[- ]degree recruit|\brpo\b experience"),
        ("In-house (corporate) experience", r"in[- ]house (recruit|talent|experience|ta\b)|corporate recruit|internal recruit"),
        ("Industry experience required", r"experience (in|within) (the )?(healthcare|financial services|fintech|banking|bfsi|it services|saas|tech(nology)?|manufacturing|retail|pharma|life sciences|construction|engineering|automotive|consulting|semiconductor|gaming|hospitality|aviation|education|public sector|energy|oil and gas)"),
        ("Contract or fixed-term", r"fixed[- ]term|\bftc\b|contract (role|position|of \d+)|\d+[- ]month contract|maternity cover|temporary role"),
        ("Bilingual / extra language", r"bilingual|fluen(t|cy) in (\w+ )?(and|&) |second language|multilingual"),
        ("Own laptop / home office", r"own (laptop|computer|equipment)|stable internet|home office setup|quiet workspace"),
        ("Weekend or on-call work", r"weekends?\b(?! off)|on[- ]call|saturday"),
        ("Gender-specific posting", r"female candidates|women candidates|male candidates|\(male\)|\(female\)|women only|only (female|women|male)"),
        ("Equal opportunity statement", r"equal opportunit|eeo\b|we (do not|don'?t) discriminate|regardless of (race|gender|age)"),
        ("Salary disclosed in text", r"(₹|\$|£|€|aed|sar|inr|lpa|ctc)\s?\d|salary range|pay range|compensation range"),
    ],
    "ind": [
        ("Technology / SaaS", r"\bsaas\b|software (company|products?|engineering)|tech(nology)? (company|firm|startup)|cloud (company|platform|services)|platform company|startup|scale[- ]?up|product company|it services"),
        ("Financial services / fintech", r"financial services|fintech|\bbank(ing)?\b|investment (bank|management|firm|fund)|insurance (company|industry|sector|broker|provider)|asset management|hedge fund|payments (company|platform)"),
        ("Healthcare / life sciences", r"healthcare (company|provider|organi[sz]ation|sector|industry)|hospitals?\b|clinical|pharma|life sciences|medical (device|technology|centre|center)|medtech|biotech|\bnhs\b|nursing"),
        ("Manufacturing / industrial", r"manufactur|industrial(?! relations)|automotive|engineering (company|firm)|factory|semiconductor|aerospace|defen[cs]e (industry|sector|company|contractor)"),
        ("Retail / consumer / hospitality", r"\bretail|consumer goods|fmcg|cpg|e-?commerce|hospitality|restaurants?|hotels?"),
        ("Consulting / professional services", r"consulting|consultancy|professional services|advisory|big four|accounting firm|law firm"),
        ("Staffing / RPO", r"staffing|recruitment agency|\brpo\b|executive search firm|talent solutions"),
        ("Public sector / education / non-profit", r"public sector|government|\bcouncil\b|higher education|education (sector|institution|provider)|school district|academy trust|non[- ]?profit|charity|\bngo\b"),
        ("Energy / construction / logistics", r"energy (company|sector|industry|transition)|oil (and|&) gas|renewable|construction (company|industry|sector|projects?)|infrastructure (projects?|sector)|logistics (company|provider|sector)|utilities|\bmining\b"),
        ("Gaming / media / entertainment", r"gaming|game studio|media (company|group|and entertainment)|entertainment|streaming (service|platform)|publishing"),
    ],
}
TAGS = {cat: [(label, re.compile(rx, re.I)) for label, rx in items] for cat, items in _T.items()}
KEYS = {"skill": "sk", "tool": "tl", "ai": "ai", "qual": "ql", "cert": "ct", "req": "rq", "ind": "in"}


def tag_posting(title: str, description: str, company: str = "") -> dict:
    text = f"{title or ''}\n{description or ''}"
    if company and len(company) >= 3:   # "Weekday AI" or "Acme Software" shouldn't count as asking for AI or software
        text = re.sub(re.escape(company), " ", text, flags=re.I)
    out = {}
    for cat, items in TAGS.items():
        hits = [label for label, rx in items if rx.search(text)]
        if hits:
            out[KEYS[cat]] = hits
    return out


# --------------------------------------------------------------------------
# Channels: where we found the posting
# --------------------------------------------------------------------------
CAREERS_SOURCES = {"greenhouse", "lever", "ashby", "smartrecruiters", "workable", "recruitee", "personio", "workday",
                   "breezy", "oracle", "successfactors", "icims", "teamtailor", "jobvite", "discovery", "careers"}
BOARD_SOURCES = {"reed", "arbeitnow", "himalayas", "remotive", "jobicy", "remoteok"}
AGGREGATOR_SOURCES = {"adzuna", "jooble"}

_ATS_DOMAINS = ("greenhouse.io", "lever.co", "ashbyhq.com", "smartrecruiters.com", "workable.com", "recruitee.com", "personio.",
                "myworkdayjobs.com", "workday.com", "oraclecloud.com", "teamtailor.com", "jobvite.com", "icims.com", "applytojob.com",
                "eightfold.ai", "successfactors", "taleo.net", "bamboohr.com", "breezy.hr", "jazzhr.com", "recruiterbox.com",
                "zohorecruit", "freshteam.com", "keka.com", "darwinbox", "rippling.com", "dover.com", "pinpointhq.com",
                "careers-page.com", "hire.trakstar.com", "paylocity.com", "ultipro.com", "adp.com", "dayforcehcm.com")
_BOARD_DOMAINS = ("linkedin.com", "indeed.", "naukri.com", "glassdoor.", "monster.", "foundit.", "stepstone.", "welcometothejungle.com",
                  "jobs.lu", "totaljobs.com", "cv-library.co.uk", "seek.com", "jobstreet.", "bayt.com", "gulftalent.com", "naukrigulf.com",
                  "instahyre.com", "iimjobs.com", "hirist.", "xing.com", "jobsdb.com", "efinancialcareers.", "wellfound.com",
                  "builtin.com", "dice.com", "ziprecruiter.com", "reed.co.uk", "arbeitnow.com", "himalayas.app", "remotive.com",
                  "jobicy.com", "remoteok.com", "weworkremotely.com", "workingnomads.com", "otta.com", "welcometothejungle.co",
                  "jobs.ch", "karriere.at", "nationale-vacaturebank.nl", "werk.nl", "indeed.nl", "infojobs.", "pracuj.pl",
                  "dubizzle.com", "gumtree.", "careers24.com", "pnet.co.za", "jobberman.com", "brightermonday.")
_AGG_DOMAINS = ("google.com", "jooble.org", "adzuna.", "jobleads.com", "jobgether.com", "zerotaxjobs.com", "careerjet.", "talent.com",
                "jobrapido.", "simplyhired.", "whatjobs.", "jaabz.com", "huntukvisasponsors.com", "migratemate.co", "getsettly.com",
                "qarera.com", "jobilize.com", "learn4good.com", "jobtome.", "neuvoo.", "trovit.", "recruit.net", "jora.com",
                "glassdoor.co", "bebee.com", "teal", "tealhq.com", "lensa.com", "jobright.ai", "builtinjobs")

CHANNELS = ("careers", "board", "aggregator", "linkedin")


def _domain(url: str) -> str:
    try:
        return urlparse(url or "").netloc.lower().removeprefix("www.")
    except ValueError:
        return ""


def channel_of_url(url: str) -> str:
    d = _domain(url)
    if not d:
        return "aggregator"
    if "linkedin.com" in d:
        return "linkedin"
    if any(x in d for x in _AGG_DOMAINS):
        return "aggregator"
    if any(x in d for x in _BOARD_DOMAINS):
        return "board"
    return "careers"   # an ATS or the company's own site


def channels(sources: list, url: str, urls: list | None = None) -> list:
    out = set()
    for s in sources or []:
        if s in CAREERS_SOURCES:
            out.add("careers")
        elif s in BOARD_SOURCES:
            out.add("board")
        elif s in AGGREGATOR_SOURCES:
            out.add("aggregator")
        elif s == "web":
            out.add(channel_of_url(url))
    for u in urls or []:
        out.add(channel_of_url(u))
    if not out:
        out.add(channel_of_url(url))
    return sorted(out)


_GENERIC_CO = {"the", "group", "global", "international", "india", "private", "limited", "pvt", "ltd", "inc", "llc", "gmbh", "plc", "co", "company"}
_TITLE_NOISE = re.compile(r"\((m|f|w|d|x|h)(/(m|f|w|d|x|h|div))+\)|\bm/f/d\b|\bf/m/x\b|\(remote\)|\bremote\b|\bhybrid\b|\s[-–|].*$", re.I)


def loose_key(job: dict) -> str:
    title = _TITLE_NOISE.sub("", (job.get("title") or "").lower())
    title = re.sub(r"[^a-z0-9]+", " ", title).strip()
    words = [w for w in re.sub(r"[^a-z0-9]+", " ", (job.get("company") or "").lower()).split() if w not in _GENERIC_CO]
    return f"{title}|{words[0] if words else ''}|{job.get('country') or ''}"
