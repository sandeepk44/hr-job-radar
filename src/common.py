"""Shared helpers: HTTP session, text cleaning, date parsing, the raw job shape."""
from __future__ import annotations

import html
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "data"
DOCS_DATA = ROOT / "docs" / "data"

log = logging.getLogger("radar")

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 hr-job-radar/1.1"
)


def load_json(path: Path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, obj, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if compact:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, f, ensure_ascii=False, indent=2)


def make_session() -> requests.Session:
    s = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET", "POST"]),
        respect_retry_after_header=True,
    )
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    s.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    return s


class Http:
    """Thin wrapper that counts calls and remembers failures for the health report."""

    def __init__(self):
        self.s = make_session()
        self.calls = 0

    def get_json(self, url, params=None, auth=None, timeout=30, headers=None):
        self.calls += 1
        r = self.s.get(url, params=params, auth=auth, timeout=timeout, headers=headers)
        r.raise_for_status()
        return r.json()

    def post_json(self, url, payload, timeout=30):
        self.calls += 1
        r = self.s.post(url, json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()

    def get_text(self, url, timeout=60):
        self.calls += 1
        r = self.s.get(url, timeout=timeout, headers={"Accept": "*/*"})
        r.raise_for_status()
        return r.text

    def get_bytes(self, url, timeout=120):
        self.calls += 1
        r = self.s.get(url, timeout=timeout, headers={"Accept": "*/*"})
        r.raise_for_status()
        return r.content


_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_RE = re.compile(r"</?(p|div|br|li|ul|ol|h[1-6]|tr)[^>]*>", re.I)
_WS_RE = re.compile(r"[ \t\r\f\v]+")


def html_to_text(s: str | None) -> str:
    if not s:
        return ""
    s = html.unescape(s)  # Greenhouse double-escapes its HTML
    s = _BLOCK_RE.sub("\n", s)
    s = _TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = _WS_RE.sub(" ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def to_iso_date(value) -> str | None:
    """Accepts epoch seconds/ms, ISO strings, dd/mm/yyyy. Returns YYYY-MM-DD (UTC) or None."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            v = float(value)
            if v > 1e12:
                v /= 1000.0
            return datetime.fromtimestamp(v, tz=timezone.utc).strftime("%Y-%m-%d")
        s = str(value).strip()
        if s.isdigit():
            return to_iso_date(int(s))
        m = re.match(r"^(\d{2})/(\d{2})/(\d{4})", s)
        if m:
            return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%d")
    except (ValueError, OverflowError, OSError):
        m = re.search(r"(\d{4}-\d{2}-\d{2})", str(value))
        return m.group(1) if m else None


def today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def raw_job(**kw) -> dict:
    """The common shape every source returns before classification."""
    base = {
        "source": "",
        "source_id": "",
        "title": "",
        "company": "",
        "location": "",
        "country_hint": None,     # ISO-2 if the source tells us
        "city_hint": None,
        "url": "",
        "description": "",
        "posted": None,           # YYYY-MM-DD
        "employment_type_raw": "",
        "remote": None,           # True / False / None (unknown)
        "workplace_raw": "",      # e.g. "hybrid", "onsite"
        "remote_scope": [],       # list of allowed countries/regions for remote jobs
        "salary_min": None,
        "salary_max": None,
        "currency": None,
        "salary_period": None,    # "year" | "month" | "hour" | None
        "sponsor_flag": None,     # True if the source itself marks visa sponsorship
    }
    base.update(kw)
    for k in ("title", "company", "location"):
        base[k] = (base[k] or "").strip()
    return base


def polite_sleep(sec: float) -> None:
    if sec > 0:
        time.sleep(sec)
