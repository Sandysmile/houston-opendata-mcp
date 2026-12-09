"""houston_find_form: City forms from the reviewed catalog (no network)."""

from __future__ import annotations

import csv
import json

import pytest
from fastmcp import Client

from houston_opendata import agent, forms, portal
from houston_opendata.app import mcp

SPLIT_LOT = "I want to split my lot. Which form should I use?"
SMALL_BUSINESS = "How do I get certified as a small business with the City?"


async def call(args: dict) -> dict:
    async with Client(mcp) as client:
        result = await client.call_tool("houston_find_form", args)
    return json.loads(result.content[0].text)


def test_catalog_has_unique_ids_and_known_contacts():
    rows = forms.load_catalog()
    ids = [r["catalog_id"] for r in rows]
    assert "index" not in rows[0]
    assert len(ids) == len(set(ids)) == 70
    contacts = forms.load_contacts()
    assert all(r["referral_contact_id"] in contacts for r in rows)


def test_every_link_is_https_or_marked_missing():
    for row in forms.load_catalog():
        url = row["destination_url"]
        assert url.startswith("https://") or (
            not url and row["link_status"] == "no_link_on_source"
        )


async def test_q9_split_lot_asks_one_question_first():
    result = await call({"goal": SPLIT_LOT})
    assert result["outcome"] == "clarify"
    assert result["question"].count("?") == 1
    assert result["options"] == ["new_lots", "amend_existing"]


async def test_q9_new_lots_go_to_development_services_not_a_form():
    result = await call({"goal": SPLIT_LOT, "details": "create two new lots"})
    assert result["outcome"] == "referral"
    assert result["contact"]["phone"] == "832.393.6624"
    assert "match" not in result


async def test_q9_fixing_a_recorded_plat_matches_the_amending_guide():
    result = await call({"goal": SPLIT_LOT, "details": "fix an error on my plat"})
    assert result["outcome"] == "match"
    assert result["match"]["catalog_id"] == "planning-54"


async def test_q10_small_business_certification_matches_the_sbe_application():
    result = await call({"goal": SMALL_BUSINESS})
    assert result["outcome"] == "match"
    assert result["match"]["catalog_id"] == "obo-sbe-apply"
    assert result["match"]["official_url"].startswith("https://")
    assert result["contact"]["email"] == "obocertification@houstontx.gov"


@pytest.mark.parametrize(
    ("department", "goal", "expected"),
    [
        ("obo", "update my SBE certification", "obo-sbe-update"),
        ("obo", "appeal a Hire Houston First decision", "obo-hhf-appeal"),
        ("obo", "apply for Hire Houston First", "obo-hhf-apply"),
        ("planning", "order a plaque for my landmark", "planning-92"),
        ("planning", "tower permit", "planning-63"),
    ],
)
async def test_clear_requests_match_one_record(department, goal, expected):
    result = await call({"goal": goal, "department": department})
    assert result["outcome"] == "match"
    assert result["match"]["catalog_id"] == expected


async def test_listed_record_without_a_link_becomes_a_referral():
    result = await call({"goal": "demolish a historic building"})
    assert result["outcome"] == "referral"
    assert result["listed_record"]["official_url"] is None


async def test_unrelated_request_asks_which_department():
    result = await call({"goal": "get a pet license"})
    assert result["outcome"] == "clarify"
    assert result["options"] == ["planning", "obo"]


async def test_unknown_department_returns_a_fix_it_hint():
    result = await call({"goal": "picnic permit", "department": "parks"})
    assert "error" in result and "planning" in result["hint"]


def test_hire_houston_first_uses_its_own_contact():
    with forms.CONTACTS_FILE.open(newline="", encoding="utf-8") as handle:
        contacts = {r["contact_id"]: r for r in csv.DictReader(handle)}
    assert contacts["obo-hhf"]["email"] == "HireHoustonFirst@houstontx.gov"


def test_agent_runs_the_form_finder():
    text = agent.run_tool("houston_find_form", {"goal": SMALL_BUSINESS})
    assert json.loads(text)["match"]["catalog_id"] == "obo-sbe-apply"


def test_agent_reports_bad_department_as_an_error():
    text = agent.run_tool("houston_find_form", {"goal": "x y z", "department": "?"})
    assert json.loads(text)["error"].startswith("Unknown department")


def test_portal_error_shape_is_shared():
    with pytest.raises(portal.PortalError):
        forms.find_form("", None)
