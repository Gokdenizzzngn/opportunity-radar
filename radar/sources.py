"""Job sources. Each fetcher returns a list of normalized Job objects."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import requests

USER_AGENT = "opportunity-radar/0.1 (+https://github.com)"
TIMEOUT = 20


@dataclass
class Job:
    source: str
    id: str
    title: str
    company: str
    url: str
    description: str
    tags: list[str] = field(default_factory=list)
    location: str = ""
    salary: str = ""
    posted: str = ""

    @property
    def key(self) -> str:
        return f"{self.source}:{self.id}"


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def clean_html(text: str, limit: int = 4000) -> str:
    """Strip tags/entities and collapse whitespace; cap length for the LLM."""
    text = html.unescape(_TAG_RE.sub(" ", html.unescape(text or "")))
    return _WS_RE.sub(" ", text).strip()[:limit]


def _get(url: str) -> requests.Response:
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    r.raise_for_status()
    return r


def parse_remoteok(data: list[dict]) -> list[Job]:
    jobs = []
    for item in data:
        if "id" not in item or "position" not in item:  # first element is a legal notice
            continue
        salary = ""
        if item.get("salary_min"):
            salary = f"${item['salary_min']:,}-{item.get('salary_max') or '?'}"
        jobs.append(Job(
            source="remoteok",
            id=str(item["id"]),
            title=item.get("position", ""),
            company=item.get("company", ""),
            url=item.get("url", ""),
            description=clean_html(item.get("description", "")),
            tags=[t.lower() for t in item.get("tags", [])],
            location=item.get("location", ""),
            salary=salary,
            posted=item.get("date", ""),
        ))
    return jobs


def parse_remotive(data: dict) -> list[Job]:
    return [
        Job(
            source="remotive",
            id=str(item["id"]),
            title=item.get("title", ""),
            company=item.get("company_name", ""),
            url=item.get("url", ""),
            description=clean_html(item.get("description", "")),
            tags=[t.lower() for t in item.get("tags", [])],
            location=item.get("candidate_required_location", ""),
            salary=item.get("salary", ""),
            posted=item.get("publication_date", ""),
        )
        for item in data.get("jobs", [])
    ]


def parse_wwr_rss(xml_text: str) -> list[Job]:
    root = ET.fromstring(xml_text)
    jobs = []
    for item in root.iter("item"):
        raw_title = item.findtext("title", "")
        company, _, title = raw_title.partition(": ")
        link = item.findtext("link", "") or item.findtext("guid", "")
        jobs.append(Job(
            source="weworkremotely",
            id=link.rstrip("/").rsplit("/", 1)[-1],
            title=title or raw_title,
            company=company if title else "",
            url=link,
            description=clean_html(item.findtext("description", "")),
            tags=[item.findtext("category", "").lower()],
            location=item.findtext("region", ""),
            posted=item.findtext("pubDate", ""),
        ))
    return jobs


def fetch_remoteok() -> list[Job]:
    return parse_remoteok(_get("https://remoteok.com/api").json())


def fetch_remotive() -> list[Job]:
    # Remotive asks clients to call at most a few times per day.
    return parse_remotive(_get("https://remotive.com/api/remote-jobs?category=software-dev").json())


def fetch_wwr() -> list[Job]:
    jobs = []
    for cat in ("remote-back-end-programming-jobs", "remote-full-stack-programming-jobs"):
        jobs += parse_wwr_rss(_get(f"https://weworkremotely.com/categories/{cat}.rss").text)
    return jobs


FETCHERS = {"remoteok": fetch_remoteok, "remotive": fetch_remotive, "weworkremotely": fetch_wwr}


def fetch_all(enabled: list[str]) -> tuple[list[Job], dict[str, str]]:
    """Fetch every enabled source; one failing source never stops the others."""
    jobs, errors = [], {}
    for name in enabled:
        try:
            jobs += FETCHERS[name]()
        except Exception as exc:  # network/format problems are reported, not fatal
            errors[name] = f"{type(exc).__name__}: {exc}"
    return jobs, errors
