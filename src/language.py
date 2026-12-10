"""Posting language detection and English-workplace signals (no external libraries).

detect(text)            -> ISO-639-1 code ("en", "de", "nl", ... or "unknown")
language_signals(text)  -> {"lang", "english_workplace", "local_language_required": [...]}
"""
from __future__ import annotations

import re

LANG_NAMES = {
    "en": "English", "de": "German", "nl": "Dutch", "fr": "French", "es": "Spanish", "it": "Italian",
    "pt": "Portuguese", "pl": "Polish", "sv": "Swedish", "da": "Danish", "no": "Norwegian", "fi": "Finnish",
    "cs": "Czech", "ro": "Romanian", "hu": "Hungarian", "tr": "Turkish", "el": "Greek", "ar": "Arabic",
    "he": "Hebrew", "ru": "Russian", "ja": "Japanese", "zh": "Chinese", "ko": "Korean", "unknown": "Unknown",
}

# frequent function words; job ads are long enough for this to be reliable
_STOP = {
    "en": "the and of to in for with you we our are will your is on as be an this that from have who about at or by",
    "de": "und der die das mit für wir sie ihre ihr ist von zu den im eine ein auf bei des als oder werden unsere sowie",
    "nl": "de het een en van voor met wij je jouw ons onze is op te in bij als zijn of naar ben die heb",
    "fr": "et le la les des une un pour vous nous de du en avec est sur dans au votre vos notre nos qui que",
    "es": "y el la los las de del en para con una un por que es su tu nuestro nuestra se al como sus",
    "it": "e il la le di del della per con una un che è nel nella sono gli dei delle tuo nostro",
    "pt": "e o a os as de do da em para com uma um que é no na seu sua nosso nossa dos das",
    "pl": "i w z na do się jest oraz dla oraz od jak że to nie przez naszego twoje będziesz",
    "sv": "och att det som en på är för med av till vi du har vår din eller om kommer",
    "da": "og at det som en på er for med af til vi du har vores din eller om bliver",
    "no": "og at det som en på er for med av til vi du har vår din eller om blir",
    "fi": "ja on että se ovat olla kanssa sinä me meidän tai jotta myös kuin",
    "cs": "a v na se je s z do pro že jako které jsou nebo také",
    "ro": "și în de la pentru cu un o este că care sunt din pe",
    "hu": "és a az hogy egy van nem is meg ezt vagy mint",
    "tr": "ve bir bu için ile olan de da olarak en çok gibi",
}
_STOP = {k: set(v.split()) for k, v in _STOP.items()}
_TOKEN = re.compile(r"[a-zà-ÿąćęłńóśźżčďěňřšťůžőűğışçæøåäöüß]+", re.I)
_SCRIPTS = [("ar", re.compile(r"[؀-ۿ]")), ("he", re.compile(r"[֐-׿]")),
            ("ru", re.compile(r"[Ѐ-ӿ]")), ("el", re.compile(r"[Ͱ-Ͽ]")),
            ("ja", re.compile(r"[぀-ヿ]")), ("ko", re.compile(r"[가-힯]")),
            ("zh", re.compile(r"[一-鿿]"))]


def detect(text: str) -> str:
    if not text:
        return "unknown"
    sample = text[:4000]
    for code, rx in _SCRIPTS:
        if len(rx.findall(sample)) > 30:
            return code
    toks = [t.lower() for t in _TOKEN.findall(sample)]
    if len(toks) < 5:
        return "unknown"
    scores = {lang: sum(1 for t in toks if t in words) for lang, words in _STOP.items()}
    best = max(scores, key=scores.get)
    ranked = sorted(scores.values(), reverse=True)
    if ranked[0] < 3 or (len(toks) > 40 and ranked[0] < 0.08 * len(toks)):
        return "unknown"
    return best


# ---------------------------------------------------------------- English as working language

_LANGS = r"(german|dutch|french|spanish|italian|portuguese|polish|swedish|danish|norwegian|finnish|czech|romanian|hungarian|turkish|greek|arabic|hebrew|japanese|mandarin|chinese|korean|flemish)"
_CODE = {"german": "de", "dutch": "nl", "flemish": "nl", "french": "fr", "spanish": "es", "italian": "it", "portuguese": "pt",
         "polish": "pl", "swedish": "sv", "danish": "da", "norwegian": "no", "finnish": "fi", "czech": "cs", "romanian": "ro",
         "hungarian": "hu", "turkish": "tr", "greek": "el", "arabic": "ar", "hebrew": "he", "japanese": "ja",
         "mandarin": "zh", "chinese": "zh", "korean": "ko"}

_EN_WORK = re.compile(
    r"(working|company|business|official|corporate|office) language is english|english is (our|the) (working|company|business|official|corporate) language"
    r"|(we|our team) (speak|communicate in|work in) english|english[- ]speaking (team|company|environment|role|position)"
    r"|no " + _LANGS + r" (language )?(skills )?(is |are )?(required|needed|necessary)"
    r"|" + _LANGS + r" (language )?(skills )?(is|are|would be) (a )?(plus|bonus|nice[- ]to[- ]have|advantage|not (required|necessary|mandatory))"
    r"|(fluent|fluency|excellent|strong|native|business[- ]level|proficien\w*) (in |written and spoken |spoken and written )?english\b(?! and " + _LANGS + r")",
    re.I,
)

_LOCAL_REQ = [
    re.compile(r"(fluent|fluency in|native|business[- ]fluent|business[- ]level|excellent|proficient|proficiency in|strong|very good|full professional)\s+(command of\s+|knowledge of\s+)?(written and spoken\s+|spoken and written\s+)?(english and\s+)?" + _LANGS + r"(?!\s+(is|would be)\s+(a\s+)?(plus|bonus|advantage|nice))", re.I),
    re.compile(_LANGS + r"\s+(language\s+)?(skills\s+)?(is|are)\s+(a\s+)?(must|required|mandatory|essential)", re.I),
    re.compile(r"(english and|both english and)\s+" + _LANGS + r"\s+(is|are)?\s*(required|essential|mandatory|a must)", re.I),
    re.compile(_LANGS + r"[- ]speaking (candidates?|applicants?|professional|recruiter)", re.I),
    re.compile(r"(arabic|french|german|dutch|spanish|italian) speakers? (only|preferred|required)", re.I),
]
_NOT_REQ = re.compile(
    r"(no|not|without)\s+(prior\s+)?" + _LANGS + r"|" + _LANGS + r"\s+(language\s+)?(skills\s+)?(is|are|would be)\s+(a\s+)?(plus|bonus|nice[- ]to[- ]have|advantage|not\s+(required|necessary|mandatory|needed))"
    r"|" + _LANGS + r"\s+(is|are)\s+not\s+(required|necessary|mandatory|needed)",
    re.I,
)

_NATIVE = [  # requirements written in the local language itself
    ("de", re.compile(r"(sehr gute|fließende|verhandlungssichere|gute)\s+deutsch(kenntnisse)?|deutschkenntnisse|deutsch\s+(fließend|verhandlungssicher)", re.I)),
    ("nl", re.compile(r"(uitstekende|goede)\s+beheersing\s+van\s+de\s+nederlandse|nederlands(e taal)?\s+(vloeiend|is een must|vereist)|vloeiend nederlands", re.I)),
    ("fr", re.compile(r"(maîtrise|maitrise) (du|de la langue) français|français (courant|exigé|obligatoire)", re.I)),
    ("es", re.compile(r"(español|castellano) (nativo|fluido|imprescindible)", re.I)),
]


def language_signals(text: str) -> dict:
    lang = detect(text)
    t = text or ""
    req = set()
    for rx in _LOCAL_REQ:
        for m in rx.finditer(t):
            word = next((w for w in m.groups() if w and w.lower() in _CODE), None)
            if word:
                req.add(_CODE[word.lower()])
    for code, rx in _NATIVE:
        if rx.search(t):
            req.add(code)
    for m in _NOT_REQ.finditer(t):
        for w in m.groups():
            if w and w.lower() in _CODE:
                req.discard(_CODE[w.lower()])
    en_work = bool(_EN_WORK.search(t))
    return {"lang": lang, "english_workplace": en_work, "local_language_required": sorted(req)}


# EMEA countries where English is not the first/official majority language
EMEA_NON_ENGLISH = {
    "DE", "NL", "FR", "ES", "IT", "PT", "PL", "SE", "DK", "NO", "FI", "BE", "CH", "AT", "CZ", "SK", "HU", "RO", "BG",
    "GR", "HR", "SI", "EE", "LV", "LT", "LU", "IS", "TR", "IL", "AE", "SA", "QA", "OM", "KW", "BH", "EG", "MA", "TN", "JO", "LB",
}

REGIONS = {
    "UK & Ireland": {"GB", "IE"},
    "Europe (non-English-speaking)": {"DE", "NL", "FR", "ES", "IT", "PT", "PL", "SE", "DK", "NO", "FI", "BE", "CH", "AT", "CZ", "SK",
                                      "HU", "RO", "BG", "GR", "HR", "SI", "EE", "LV", "LT", "LU", "IS", "TR"},
    "Gulf & Middle East": {"AE", "SA", "QA", "OM", "KW", "BH", "JO", "LB", "IL"},
    "Africa": {"ZA", "KE", "NG", "EG", "MA", "TN", "GH", "RW", "UG", "TZ", "ET", "MU"},
    "Asia-Pacific": {"SG", "MY", "HK", "JP", "PH", "ID", "TH", "VN", "KR", "CN", "TW", "LK", "BD"},
    "Australia & NZ": {"AU", "NZ"},
    "North America": {"US", "CA", "MX"},
    "Latin America": {"BR", "AR", "CL", "CO", "PE", "UY", "CR"},
}


def region_of(country: str | None) -> str | None:
    if not country:
        return None
    for name, codes in REGIONS.items():
        if country in codes:
            return name
    return "Other"
