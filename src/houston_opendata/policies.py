"""City of Houston Administrative Policies, read live from the City's own page.

The City's Administrative Policies page is the official list: each entry is
`NUMBER -- Title -- DATE`, grouped under `SECTION n - NAME` headings, with the
title linked to the policy (usually a PDF). This module reads that page, finds
the policy a question is about, and reads the policy PDF's numbered section
headings so an answer can point to the right section and page.

It never summarizes a policy: the wording stays in the City's document. Like
portal.py and gis.py, the origins are fixed here, so tools never accept a URL
from the caller. Links found on the City page are followed only when they stay
on houstontx.gov.
"""

from __future__ import annotations

import io
import re
import time
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from houston_opendata.portal import PortalError
from houston_opendata.utils import DEFAULT_TIMEOUT, MAX_RESPONSE_BYTES, USER_AGENT

INDEX_URL = "https://houstontx.gov/policies/administrative-policies"
ALLOWED_HOSTS = {"houstontx.gov", "www.houstontx.gov"}
MAX_REDIRECTS = 3
INDEX_TTL = 60 * 60  # The list changes rarely; re-read it hourly.
PDF_TTL = 24 * 60 * 60
MAX_MATCHES = 3
MAX_HEADINGS = 30

SOURCE = {"name": "City of Houston Administrative Policies", "url": INDEX_URL}
_HINT = "The City website may be busy. Try again shortly."
_QUERY_HINT = "Give a policy number, such as 8-7, or words such as 'open data'."

_NUMBER = re.compile(r"\b(\d{1,2}-\d{1,3})\b")
_ENTRY = re.compile(r"^\s*(\d{1,2}-\d{1,3})\s*-{1,2}\s*(.+?)\s*(?:-{2}\s*(.*))?$")
_SECTION = re.compile(r"\bSECTION\s+(\d{1,2})\s*[-–]\s*([A-Z][A-Z &,/'-]+)")
_HEADING = re.compile(r"^\s*(\d{1,2})\.\s+([A-Z][A-Z0-9 ,&/()'-]{2,80}?)\s*$")
_APPENDIX = re.compile(
    r"^\s*(?:\d{1,2}\.\s+)?(APPENDIX|ATTACHMENT|EXHIBIT)\b[^.]{0,60}$", re.IGNORECASE
)
_STOPWORDS = set(
    """a an and or the to of for in on my i me we our is are be it this that with
    where can read find what does how city houston houston's policy policies
    administrative procedure procedures please about see show""".split()
)

_cache: dict[str, tuple[float, Any]] = {}


def _remembered(key: str) -> Any:
    hit = _cache.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    return None


def _remember(key: str, value: Any, ttl: float) -> Any:
    _cache[key] = (time.monotonic() + ttl, value)
    return value


def _allowed(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname in ALLOWED_HOSTS


async def _get(url: str) -> bytes:
    """GET a houstontx.gov URL, following redirects only within houstontx.gov."""
    if not _allowed(url):
        raise PortalError("That link isn't on houstontx.gov.", _HINT)
    try:
        async with httpx.AsyncClient(
            follow_redirects=False,
            timeout=DEFAULT_TIMEOUT,
            trust_env=False,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            for _ in range(MAX_REDIRECTS + 1):
                async with client.stream("GET", url) as response:
                    if response.is_redirect:
                        target = urljoin(url, response.headers.get("location", ""))
                        if not _allowed(target):
                            raise PortalError(
                                "The City page redirected off houstontx.gov.", _HINT
                            )
                        url = target
                        continue
                    response.raise_for_status()
                    content = bytearray()
                    async for chunk in response.aiter_bytes():
                        content.extend(chunk)
                        if len(content) > MAX_RESPONSE_BYTES:
                            raise PortalError("The City page was too large.", _HINT)
                    return bytes(content)
    except PortalError:
        raise
    except httpx.HTTPStatusError as exc:
        raise PortalError(
            f"The City website returned status {exc.response.status_code}.", _HINT
        ) from None
    except httpx.RequestError:
        raise PortalError("The City website request failed.", _HINT) from None
    raise PortalError("The City page redirected too many times.", _HINT)


class _PolicyListParser(HTMLParser):
    """Collect top-level list items (text and first link) and section headings."""

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.items: list[dict[str, Any]] = []
        self.section: str | None = None
        self._stack: list[dict[str, Any]] = []
        self._outside: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "li":
            self._flush_outside()
            self._stack.append(
                {"text": [], "href": None, "section": self.section, "depth": 0}
            )
        elif tag == "a" and self._stack:
            item = self._stack[-1]
            href = dict(attrs).get("href")
            if href and item["href"] is None:
                item["href"] = urljoin(self.base_url, href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "li" and self._stack:
            item = self._stack.pop()
            if not self._stack:  # Nested items are attachments, not policies.
                self.items.append(item)

    def handle_data(self, data: str) -> None:
        if self._stack:
            if len(self._stack) == 1:
                self._stack[-1]["text"].append(data)
        else:
            self._outside.append(data)
            self._flush_outside(partial=True)

    def _flush_outside(self, partial: bool = False) -> None:
        text = " ".join(" ".join(self._outside).split())
        match = _SECTION.search(text.upper())
        if match:
            name = match.group(2).strip().title()
            self.section = f"Section {match.group(1)} - {name}"
            self._outside = []
        elif not partial:
            self._outside = []


def parse_policy_list(html: str, base_url: str = INDEX_URL) -> list[dict[str, Any]]:
    """Turn the City page into policy entries: number, title, date, section, link."""
    parser = _PolicyListParser(base_url)
    parser.feed(html)
    parser.close()
    policies = []
    for item in parser.items:
        text = " ".join("".join(item["text"]).split())
        match = _ENTRY.match(text)
        if not match:
            continue
        number, title, status = match.groups()
        url = item["href"]
        policies.append(
            {
                "number": number,
                "title": title.strip(" -"),
                "date_or_status": (status or "").strip() or None,
                "section": item["section"],
                "url": url,
                "document_type": "pdf"
                if url and urlsplit(url).path.lower().endswith(".pdf")
                else "web page",
            }
        )
    return policies


def _words(text: str) -> set[str]:
    return {
        w
        for w in re.findall(r"[a-z0-9]+", text.lower())
        if w not in _STOPWORDS and len(w) > 1
    }


def match_policies(query: str, policies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Exact policy numbers first, then title words."""
    numbers = _NUMBER.findall(query)
    if numbers:
        return [p for p in policies if p["number"] in numbers]
    asked = _words(query)
    scored = []
    for policy in policies:
        title = _words(policy["title"])
        score = len(asked & title)
        if score:
            # Prefer titles the question covers fully ("open data" -> Open Data).
            scored.append((score + score / max(len(title), 1), policy))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:MAX_MATCHES]]


def headings_from_pages(pages: list[str]) -> list[dict[str, Any]]:
    """Numbered section headings ("1. AUTHORITY") and appendices, with pages."""
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    for page_number, text in enumerate(pages, start=1):
        for line in text.splitlines():
            line = " ".join(line.split())
            match = _HEADING.match(line)
            if match:
                heading = f"{match.group(1)}. {match.group(2).strip()}"
            elif _APPENDIX.match(line):
                heading = line
            else:
                continue
            if heading in seen:
                continue
            seen.add(heading)
            found.append({"heading": heading, "page": page_number})
            if len(found) >= MAX_HEADINGS:
                return found
    return found


def _pdf_pages(content: bytes) -> list[str]:
    from pypdf import PdfReader  # Imported here: only this step needs it.

    reader = PdfReader(io.BytesIO(content))
    return [page.extract_text() or "" for page in reader.pages]


async def pdf_outline(url: str) -> dict[str, Any]:
    """Page count and section headings of one policy PDF."""
    cached = _remembered(f"pdf:{url}")
    if cached is not None:
        return cached
    content = await _get(url)
    try:
        pages = _pdf_pages(content)
    except Exception:  # noqa: BLE001 - any unreadable PDF gets the same answer
        raise PortalError(
            "The policy PDF couldn't be read.", "Open the PDF link directly."
        ) from None
    outline = {"page_count": len(pages), "sections": headings_from_pages(pages)}
    return _remember(f"pdf:{url}", outline, PDF_TTL)


async def policy_list() -> list[dict[str, Any]]:
    cached = _remembered("index")
    if cached is not None:
        return cached
    html = (await _get(INDEX_URL)).decode("utf-8", errors="replace")
    policies = parse_policy_list(html)
    if not policies:
        raise PortalError("No policies were found on the City page.", _HINT)
    return _remember("index", policies, INDEX_TTL)


async def find_policy(query: str, include_sections: bool = True) -> dict[str, Any]:
    """Find a City administrative policy by number or topic."""
    if not query or not query.strip():
        raise PortalError("Say which policy you're looking for.", _QUERY_HINT)
    policies = await policy_list()
    matches = match_policies(query, policies)
    base = {"query": query, "source": SOURCE, "policies_listed": len(policies)}
    if not matches:
        return {
            **base,
            "found": False,
            "hint": "No policy title matches. Try other words or a policy number, "
            "or browse the City page.",
        }

    best = dict(matches[0])
    note = (
        "The City's Administrative Policies page is the official list; check it "
        "for the current version. Quote or paraphrase the policy only from its "
        "own document."
    )
    if include_sections and best["document_type"] == "pdf" and best["url"]:
        try:
            outline = await pdf_outline(best["url"])
            best.update(outline)
            note += " Section headings and pages come from the policy PDF."
        except PortalError as exc:
            best["sections_error"] = exc.as_dict()
    return {
        **base,
        "found": True,
        "best_match": best,
        "other_matches": matches[1:],
        "note": note,
    }
