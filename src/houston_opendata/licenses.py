"""Texas Department of Licensing and Regulation (TDLR) licenses by Houston ZIP code.

Used only by Ask Houston+ (USE_ARCGIS=true). Reads TDLR's "All Licenses" dataset
on the Texas Open Data Portal (data.texas.gov) through its read-only SODA API.
The origin and dataset are fixed here, so tools never accept a URL from the
caller. ZIP codes are checked against the City's own list of 118 ZIP codes.

Privacy: most TDLR licenses belong to individual people. Business license types
(contractors, establishments, companies and the like) are listed by business
name; every other type is only counted. Personal-name columns are never
requested from the portal.

The ZIP code is the license holder's business address on file with TDLR, not
where the work is done.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

import httpx

from houston_opendata.conditions import ZIP_SOURCE, zip_points
from houston_opendata.config import settings
from houston_opendata.portal import PortalError
from houston_opendata.utils import DEFAULT_TIMEOUT, MAX_RESPONSE_BYTES, USER_AGENT

SODA_ORIGIN = "https://data.texas.gov"
DATASET_PATH = "/resource/7358-krk7.json"
# The portal's data dictionary for the dataset: column names and types.
DICTIONARY_PATH = "/api/views/7358-krk7.json"
SOURCE = {
    "name": "TDLR - All Licenses (Texas Open Data Portal)",
    "url": "https://data.texas.gov/Business/TDLR-All-Licenses/7358-krk7",
}
VERIFY = {
    "name": "TDLR License Data Search (to confirm one license)",
    "url": "https://www.tdlr.texas.gov/LicenseSearch/",
}
NOTE = (
    "ZIP codes are the license holder's registered business address on file with "
    "TDLR, not where the work is done. A business in another ZIP code may serve "
    "this area. Confirm a license with TDLR's License Data Search before hiring."
)

# Column API names in the Texas Open Data Portal's TDLR All Licenses dataset
# (7358-krk7). find_licenses checks them against the portal's data dictionary
# before its first query, so a renamed column fails with a clear message.
ZIP_FIELD = "business_city_state_zip"
BUSINESS_COLUMNS = [
    "license_type",
    "license_number",
    "business_name",
    ZIP_FIELD,
    "license_expiration_date_mmddccyy",
]
# License types held by businesses rather than individual people.
BUSINESS_WORDS = [
    "CONTRACTOR",
    "ESTABLISHMENT",
    "COMPANY",
    "COMPANIES",
    "FACILITY",
    "FACILITIES",
    "PROVIDER",
    "SCHOOL",
    "SHOP",
    "WHOLESALER",
    "ORGANIZATION",
    "RECYCLER",
]
MAX_BUSINESSES = 25
MAX_TYPES = 50
CACHE_TTL = 60 * 60

_TYPE_HINT = (
    "Give part of a license type in plain words, such as 'electric', 'A/C' or 'barber'."
)
_ZIP_HINT = "Give one of the City's 5-digit ZIP codes, such as 77029."
_SODA_HINT = "The Texas Open Data Portal may be busy. Try again shortly."
_TYPE_TEXT = re.compile(r"^[A-Za-z0-9 /&-]{2,60}$")
_ZIP_AT_END = re.compile(r"\b(\d{5})(?:-\d{4})?\s*$")

_cache: dict[str, tuple[float, Any]] = {}


def _remembered(key: str) -> Any:
    hit = _cache.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    return None


def _remember(key: str, value: Any) -> Any:
    _cache[key] = (time.monotonic() + CACHE_TTL, value)
    return value


def city_zip(zip_code: str | None) -> str:
    """Return a City of Houston ZIP code, or raise PortalError with a hint."""
    value = str(zip_code or "").strip()[:5]
    if not (len(value) == 5 and value.isdigit()):
        raise PortalError("A ZIP code is needed.", _ZIP_HINT)
    if value not in zip_points():
        raise PortalError(
            f"{value} isn't one of the ZIP codes fully or partially within the "
            "City of Houston.",
            _ZIP_HINT,
        )
    return value


def type_filter(license_type: str | None) -> str | None:
    """A safe SoQL condition for a license type, or None for every type.

    Only letters, digits, spaces and `/ & -` are allowed, so the value can't
    leave its quoted string.
    """
    if not license_type or not license_type.strip():
        return None
    text = " ".join(license_type.split())
    if not _TYPE_TEXT.match(text):
        raise PortalError(
            "That license type has characters that aren't allowed.", _TYPE_HINT
        )
    return f"upper(license_type) like '%{text.upper()}%'"


def _zip_condition(zip_code: str) -> str:
    # The ZIP sits at the end of a combined "CITY ST ZIP" field.
    return f"({ZIP_FIELD} like '%{zip_code}' OR {ZIP_FIELD} like '%{zip_code}-%')"


def _business_condition() -> str:
    words = " OR ".join(f"upper(license_type) like '%{w}%'" for w in BUSINESS_WORDS)
    return f"({words}) AND business_name IS NOT NULL"


def _is_business_type(license_type: str) -> bool:
    upper = (license_type or "").upper()
    return any(word in upper for word in BUSINESS_WORDS)


def _zip_of(value: Any) -> str | None:
    match = _ZIP_AT_END.search(str(value or ""))
    return match.group(1) if match else None


async def _get(params: dict[str, Any], path: str = DATASET_PATH) -> Any:
    """GET a fixed TDLR dataset path on the portal and return parsed JSON."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if settings.socrata_app_token:
        headers["X-App-Token"] = settings.socrata_app_token
    try:
        async with httpx.AsyncClient(
            base_url=SODA_ORIGIN,
            follow_redirects=False,
            timeout=DEFAULT_TIMEOUT,
            trust_env=False,
            headers=headers,
        ) as client:
            async with client.stream("GET", path, params=params) as response:
                response.raise_for_status()
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > MAX_RESPONSE_BYTES:
                        raise PortalError(
                            "The portal response was too large.", _SODA_HINT
                        )
                payload = json.loads(content)
    except PortalError:
        raise
    except httpx.HTTPStatusError as exc:
        raise PortalError(
            f"The Texas Open Data Portal returned status {exc.response.status_code}.",
            _SODA_HINT,
        ) from None
    except (httpx.RequestError, json.JSONDecodeError, UnicodeDecodeError):
        raise PortalError(
            "The Texas Open Data Portal request failed.", _SODA_HINT
        ) from None
    expected = dict if path == DICTIONARY_PATH else list
    if not isinstance(payload, expected):
        raise PortalError("The Texas Open Data Portal reported an error.", _SODA_HINT)
    return payload


async def check_columns() -> None:
    """Confirm the columns this module uses exist in the portal's data dictionary."""
    if _remembered("columns") is not None:
        return
    dictionary = await _get({}, DICTIONARY_PATH)
    available = {c.get("fieldName") for c in dictionary.get("columns") or []}
    missing = sorted(set(BUSINESS_COLUMNS) - available)
    if missing:
        raise PortalError(
            "The TDLR dataset on the Texas Open Data Portal no longer has these "
            f"columns: {', '.join(missing)}.",
            "Update the column names in licenses.py from the portal's data "
            f"dictionary: {SODA_ORIGIN}{DICTIONARY_PATH}",
        )
    _remember("columns", True)


async def find_licenses(
    zip_code: str, license_type: str | None = None, limit: int = 10
) -> dict[str, Any]:
    """Licensed businesses, and counts of every license type, in a City ZIP code."""
    zip_value = city_zip(zip_code)
    kind = type_filter(license_type)
    limit = max(1, min(int(limit or 10), MAX_BUSINESSES))
    key = f"{zip_value}|{kind}|{limit}"
    cached = _remembered(key)
    if cached is not None:
        return cached

    await check_columns()
    where = _zip_condition(zip_value) + (f" AND {kind}" if kind else "")
    # The portal scans the whole dataset for a ZIP match, so run both queries
    # at once rather than one after the other.
    counts, rows = await asyncio.gather(
        _get(
            {
                "$select": "license_type, count(*) AS licenses",
                "$where": where,
                "$group": "license_type",
                "$order": "licenses DESC",
                "$limit": MAX_TYPES,
            }
        ),
        _get(
            {
                "$select": ", ".join(BUSINESS_COLUMNS),
                "$where": f"{where} AND {_business_condition()}",
                "$order": "business_name",
                "$limit": limit,
            }
        ),
    )

    by_type = [
        {
            "license_type": c.get("license_type"),
            "licenses": int(c.get("licenses") or 0),
            "held_by": "businesses"
            if _is_business_type(c.get("license_type"))
            else "individuals (count only)",
        }
        for c in counts
        if c.get("license_type")
    ]
    businesses = [
        {
            "business_name": r.get("business_name"),
            "license_type": r.get("license_type"),
            "license_number": r.get("license_number"),
            "business_city_state_zip": r.get(ZIP_FIELD),
            "license_expires": r.get("license_expiration_date_mmddccyy"),
        }
        for r in rows
        # The portal filter is a text match; keep only exact ZIP matches.
        if _zip_of(r.get(ZIP_FIELD)) == zip_value
    ]
    business_total = sum(t["licenses"] for t in by_type if t["held_by"] == "businesses")
    result = {
        "zip": zip_value,
        "license_type_searched": license_type or None,
        "total_licenses": sum(t["licenses"] for t in by_type),
        "licenses_by_type": by_type,
        "businesses": businesses,
        "businesses_shown": len(businesses),
        "business_licenses_in_zip": business_total,
        "individuals": "Licenses held by individual people are counted in "
        "licenses_by_type, never named. Many individual licenses (such as "
        "journeyman electricians) have no business address on file, so a ZIP "
        "search finds mostly businesses.",
        "note": NOTE,
        "sources": [SOURCE, VERIFY],
        "zip_source": ZIP_SOURCE,
    }
    if not by_type:
        result["hint"] = (
            "No TDLR licenses list this ZIP code as their business address. Try "
            "a broader license type, or a nearby ZIP code."
        )
    return _remember(key, result)
