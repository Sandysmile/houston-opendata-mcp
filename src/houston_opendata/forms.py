"""Find a City form from a resident's goal, using reviewed files in data/.

Reads three files, all checked against the City's own pages:

- houston_forms_catalog.csv: Planning and Development and Office of Business
  Opportunity (OBO) forms, guides and applications, one row per catalog_id.
- form_intents.json: reviewed questions that keywords alone can't settle, such
  as "split my lot", each with one clarifying question.
- department_contacts.csv: each department's public contact for referrals.

Every result has one of three outcomes:

- "match": a likely catalog record with its official link.
- "clarify": one clarifying question, with the options it chooses between.
- "referral": the department's public contact, because no record fits.

No network calls: the files are read from the package.
"""

from __future__ import annotations

import csv
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from houston_opendata.portal import PortalError

DATA_DIR = Path(__file__).resolve().parent / "data"
CATALOG_FILE = DATA_DIR / "houston_forms_catalog.csv"
INTENTS_FILE = DATA_DIR / "form_intents.json"
CONTACTS_FILE = DATA_DIR / "department_contacts.csv"

SOURCES = [
    {
        "name": "Planning and Development forms",
        "url": "https://www.houstontx.gov/planning/forms",
    },
    {
        "name": "OBO Certification Applications and Forms",
        "url": "https://www.houstontx.gov/obo/certification-apps-and-forms",
    },
    {
        "name": "OBO Documents and Forms",
        "url": "https://houstontx.gov/obo/documents-and-forms",
    },
]

DEPARTMENTS = {
    "planning": "planning",
    "planning and development": "planning",
    "planning & development": "planning",
    "historic preservation": "planning",
    "obo": "obo",
    "office of business opportunity": "obo",
    "business opportunity": "obo",
}
_DEPARTMENT_HINT = "Use 'planning' (Planning and Development) or 'obo' (Office of "
_DEPARTMENT_HINT += "Business Opportunity), or leave department out."

_STOPWORDS = set(
    """a an and or the to of for in on my i me we our is are be it this that with
    which what how do does can should want need form forms get find use your from
    at by as about would like please there their help city houston""".split()
)

# Everyday words residents use, mapped to words in catalog titles. These expand
# the question; they never replace its words.
_SYNONYMS = {
    "demolish": ["demolition"],
    "tear": ["demolition", "demolish"],
    "move": ["relocation", "relocate"],
    "relocate": ["relocation"],
    "garage": ["accessory"],
    "shed": ["accessory"],
    "renovate": ["renovation", "restoration", "alteration"],
    "renovation": ["restoration", "alteration"],
    "remodel": ["alteration", "renovation"],
    "fewer": ["variance", "exception"],
    "exception": ["variance"],
    "waiver": ["variance"],
    "rename": ["name", "change"],
    "minority": ["mwsbe"],
    "woman": ["mwsbe"],
    "women": ["mwsbe"],
    "small": ["sbe"],
    "certified": ["apply"],
    "become": ["apply"],
}

_FORM_TYPES = {
    "Application or request",
    "Application packet",
    "Form",
    "Affidavit",
    "Checklist",
    "Template",
}
MIN_SCORE = 4.0  # Below this, nothing in the catalog is a credible match.
CLEAR_GAP = 0.25  # The top match must lead the runner-up by 25% of its score.


def _tokens(text: str) -> list[str]:
    out = []
    for word in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if word in _STOPWORDS or len(word) < 2:
            continue
        if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(word)
    return out


@lru_cache(maxsize=1)
def load_catalog() -> tuple[dict[str, str], ...]:
    with CATALOG_FILE.open(newline="", encoding="utf-8") as handle:
        return tuple(csv.DictReader(handle))


@lru_cache(maxsize=1)
def load_contacts() -> dict[str, dict[str, str]]:
    with CONTACTS_FILE.open(newline="", encoding="utf-8") as handle:
        return {row["contact_id"]: row for row in csv.DictReader(handle)}


@lru_cache(maxsize=1)
def load_intents() -> tuple[dict[str, Any], ...]:
    return tuple(json.loads(INTENTS_FILE.read_text(encoding="utf-8"))["intents"])


def _department(value: str | None) -> str | None:
    if not value or not value.strip():
        return None
    key = value.strip().lower()
    if key not in DEPARTMENTS:
        raise PortalError(f"Unknown department: {value}.", _DEPARTMENT_HINT)
    return DEPARTMENTS[key]


def _record(row: dict[str, str]) -> dict[str, Any]:
    return {
        "catalog_id": row["catalog_id"],
        "title": row["title"],
        "publisher": row["publisher"],
        "record_type": row["record_type"],
        "resident_goal": row["resident_goal"],
        "official_url": row["destination_url"] or None,
        "source_page": row["source_url"],
        "link_checked": row["link_checked"] or None,
        "version_date": row["version_date"] or None,
    }


def _contact(contact_id: str) -> dict[str, Any]:
    row = load_contacts()[contact_id]
    keys = ("department", "unit", "phone", "email", "address", "source_url")
    return {key: row[key] or None for key in keys}


def _score(row: dict[str, str], words: list[str]) -> float:
    weights = (
        ("title", 3.0),
        ("search_terms", 3.0),
        ("resident_goal", 2.0),
        ("description", 1.0),
        ("program", 1.0),
        ("scope", 0.5),
    )
    unique = set(words)
    score = 0.0
    for field, weight in weights:
        field_words = set(_tokens(row[field]))
        score += weight * sum(1 for w in unique if w in field_words)
    # Whole search phrases typed by the resident count extra.
    joined = " ".join(words)
    for phrase in row["search_terms"].split(";"):
        phrase_words = " ".join(_tokens(phrase))
        if len(phrase_words) > 3 and phrase_words in joined:
            score += 4.0
    if row["action"] and row["action"] in unique:
        score += 4.0
    if row["record_type"] in _FORM_TYPES:
        score *= 1.15
    if row["record_type"] == "Historical schedule" and not re.search(
        r"\b(19|20)\d\d\b", joined
    ):
        score *= 0.3  # Archived schedules only when a year is asked for.
    return score


def _intent_for(text: str, department: str | None) -> dict[str, Any] | None:
    for intent in load_intents():
        if department and intent["department"] != department:
            continue
        if any(term in text for term in intent["trigger_terms"]):
            return intent
    return None


def _answer_for(intent: dict[str, Any], details: str) -> dict[str, Any] | None:
    if not details:
        return None
    hits = [
        a for a in intent["answers"] if any(t in details for t in a["answer_terms"])
    ]
    return hits[0] if len(hits) == 1 else None


def find_form(
    goal: str, department: str | None = None, details: str | None = None
) -> dict[str, Any]:
    """Find the form for what a resident wants to do."""
    dept = _department(department)
    goal_text = (goal or "").strip().lower()
    details_text = (details or "").strip().lower()
    if not goal_text:
        raise PortalError(
            "Describe what the resident wants to do.",
            "Pass `goal` in the resident's words, such as 'I want to split my lot'.",
        )
    text = f"{goal_text} {details_text}".strip()
    catalog = load_catalog()
    base: dict[str, Any] = {
        "goal": goal,
        "department": dept,
        "details": details or None,
        "dataset": "houston_forms_catalog.csv",
        "sources": SOURCES,
    }

    # 1. Reviewed intents: questions keyword matching can't settle on its own.
    intent = _intent_for(text, dept)
    if intent:
        answer = _answer_for(intent, details_text)
        if answer is None:
            return {
                **base,
                "outcome": "clarify",
                "question": intent["clarifying_question"],
                "options": [a["answer_id"] for a in intent["answers"]],
                "hint": "Ask the resident this one question, then call again "
                "with their answer in `details`.",
            }
        related = [
            _record(r)
            for r in catalog
            if r["catalog_id"] in answer.get("related_catalog_ids", [])
        ]
        if answer["result"] == "referral":
            return {
                **base,
                "outcome": "referral",
                "reason": answer["referral_reason"],
                "contact": _contact(answer["referral_contact_id"]),
                "related_resources": related,
            }
        row = next(r for r in catalog if r["catalog_id"] == answer["catalog_id"])
        return {
            **base,
            "outcome": "match",
            "match": _record(row),
            "contact": _contact(row["referral_contact_id"]),
            "related_resources": related,
        }

    # 2. Keyword scoring over the catalog.
    words = _tokens(text)
    words += [s for w in list(words) for s in _SYNONYMS.get(w, []) if s not in words]
    pool = [r for r in catalog if dept is None or r["department"] == dept]
    scored = sorted(((_score(r, words), r) for r in pool), key=lambda x: -x[0])
    top_score, top = scored[0] if scored else (0.0, None)

    if top is None or top_score < MIN_SCORE:
        if dept is None:
            return {
                **base,
                "outcome": "clarify",
                "question": "Is this about land development or historic "
                "preservation (Planning and Development), or business "
                "certification and Hire Houston First (Office of Business "
                "Opportunity)?",
                "options": ["planning", "obo"],
                "hint": "Call again with `department` set.",
            }
        return {
            **base,
            "outcome": "referral",
            "reason": "No form in the catalog matches this request.",
            "contact": _contact("planning-main" if dept == "planning" else "obo-main"),
            "related_resources": [],
        }

    runner_score, runner = scored[1] if len(scored) > 1 else (0.0, None)
    if runner is not None and (top_score - runner_score) < CLEAR_GAP * top_score:
        return {
            **base,
            "outcome": "clarify",
            "question": f'Which fits better: "{top["resident_goal"]}" or '
            f'"{runner["resident_goal"]}"?',
            "options": [top["catalog_id"], runner["catalog_id"]],
            "candidates": [_record(top), _record(runner)],
            "hint": "Ask the resident, then call again with their choice in `details`.",
        }

    if not top["destination_url"]:
        return {
            **base,
            "outcome": "referral",
            "reason": f'"{top["title"]}" is listed on the source page but has no '
            "published link.",
            "listed_record": _record(top),
            "contact": _contact(top["referral_contact_id"]),
            "related_resources": [],
        }

    return {
        **base,
        "outcome": "match",
        "match": _record(top),
        "contact": _contact(top["referral_contact_id"]),
        "related_resources": [],
    }
