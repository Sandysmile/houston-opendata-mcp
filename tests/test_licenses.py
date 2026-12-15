"""houston_find_state_licenses: TDLR licenses by Houston ZIP code, against canned
Texas Open Data Portal responses."""

from __future__ import annotations

import json

import pytest
from fastmcp import Client, FastMCP

from houston_opendata import agent, licenses, portal
from houston_opendata.tools import find_state_licenses

COUNTS = [
    {"license_type": "Apprentice Electrician", "licenses": "41"},
    {"license_type": "Journeyman Electrician", "licenses": "17"},
    {"license_type": "Electrical Contractor", "licenses": "3"},
]
BUSINESS_ROWS = [
    {
        "license_type": "Electrical Contractor",
        "license_number": "12345",
        "business_name": "EXAMPLE ELECTRIC LLC",
        "business_city_state_zip": "HOUSTON TX 77029",
        "license_expiration_date_mmddccyy": "05/31/2027",
    },
    {
        "license_type": "Electrical Contractor",
        "license_number": "23456",
        "business_name": "SAMPLE POWER INC",
        "business_city_state_zip": "HOUSTON TX 77029-1234",
        "license_expiration_date_mmddccyy": "01/15/2027",
    },
    {  # A text match on another ZIP that ends the same way must be dropped.
        "license_type": "Electrical Contractor",
        "license_number": "34567",
        "business_name": "ELSEWHERE ELECTRIC",
        "business_city_state_zip": "SOMEWHERE TX 177029",
        "license_expiration_date_mmddccyy": "01/15/2027",
    },
]


DICTIONARY = {
    "columns": [
        {"fieldName": name}
        for name in licenses.BUSINESS_COLUMNS + ["business_county", "owner_name"]
    ]
}


@pytest.fixture
def soda(monkeypatch):
    calls: list[dict] = []

    async def fake_get(params, path=licenses.DATASET_PATH):
        if path == licenses.DICTIONARY_PATH:
            return DICTIONARY
        calls.append(params)
        return COUNTS if "$group" in params else BUSINESS_ROWS

    monkeypatch.setattr(licenses, "_get", fake_get)
    monkeypatch.setattr(licenses, "_cache", {})
    return calls


async def call(args: dict) -> dict:
    server = FastMCP("test")
    find_state_licenses.register(server)
    async with Client(server) as client:
        result = await client.call_tool("houston_find_state_licenses", args)
    return json.loads(result.content[0].text)


async def test_q12_electricians_in_77029(soda):
    result = await call({"zip_code": "77029", "license_type": "electric"})

    assert result["zip"] == "77029"
    assert result["total_licenses"] == 61
    names = [b["business_name"] for b in result["businesses"]]
    assert names == ["EXAMPLE ELECTRIC LLC", "SAMPLE POWER INC"]
    held = {t["license_type"]: t["held_by"] for t in result["licenses_by_type"]}
    assert held["Electrical Contractor"] == "businesses"
    assert held["Journeyman Electrician"].startswith("individuals")
    assert "registered business address" in result["note"]
    assert result["sources"][0]["url"].startswith("https://data.texas.gov/")


async def test_queries_never_ask_for_personal_columns(soda):
    await licenses.find_licenses("77029", "electric")
    selects = " ".join(c["$select"] for c in soda).lower()
    assert "owner" not in selects and "phone" not in selects
    assert "mailing" not in selects
    business_query = next(c for c in soda if "$group" not in c)
    assert "business_name IS NOT NULL" in business_query["$where"]
    assert "CONTRACTOR" in business_query["$where"]


async def test_zip_and_type_are_in_the_filter(soda):
    await licenses.find_licenses("77029", "a/c")
    where = soda[0]["$where"]
    assert "business_city_state_zip like '%77029'" in where
    assert "upper(license_type) like '%A/C%'" in where


async def test_no_license_type_counts_every_type(soda):
    await licenses.find_licenses("77029")
    assert "license_type" not in soda[0]["$where"]


@pytest.mark.parametrize("bad", ["", "7702", "abcde"])
async def test_missing_or_malformed_zip_is_rejected_before_any_request(soda, bad):
    with pytest.raises(portal.PortalError):
        await licenses.find_licenses(bad, "electric")
    assert soda == []


async def test_zip_outside_the_city_is_rejected(soda):
    with pytest.raises(portal.PortalError) as exc:
        await licenses.find_licenses("78701", "electric")
    assert "City of Houston" in exc.value.error
    assert soda == []


@pytest.mark.parametrize("bad", ["electric' OR 1=1--", "x;drop", "a" * 61])
async def test_license_type_cannot_break_out_of_the_query(soda, bad):
    with pytest.raises(portal.PortalError):
        await licenses.find_licenses("77029", bad)
    assert soda == []


async def test_tool_returns_a_fix_it_hint(soda):
    result = await call({"zip_code": "78701"})
    assert "error" in result and "77029" in result["hint"]


def test_agent_runs_the_license_tool_only_in_ask_houston_plus(soda):
    args = {"zip_code": "77029", "license_type": "electric"}
    plus = json.loads(agent.run_tool("houston_find_state_licenses", args, True))
    assert plus["businesses_shown"] == 2
    base = json.loads(agent.run_tool("houston_find_state_licenses", args, False))
    assert base["error"].startswith("Unknown tool")


async def test_columns_are_checked_against_the_portal_dictionary(monkeypatch):
    async def renamed(params, path=licenses.DATASET_PATH):
        if path == licenses.DICTIONARY_PATH:
            return {"columns": [{"fieldName": "license_type"}]}
        raise AssertionError("no data query when columns are missing")

    monkeypatch.setattr(licenses, "_get", renamed)
    monkeypatch.setattr(licenses, "_cache", {})
    with pytest.raises(portal.PortalError) as exc:
        await licenses.find_licenses("77029", "electric")
    assert "business_city_state_zip" in exc.value.error
    assert "data.texas.gov/api/views/7358-krk7.json" in exc.value.hint


async def test_count_and_business_queries_both_run(soda):
    await licenses.find_licenses("77029", "electric")
    assert sum("$group" in c for c in soda) == 1
    assert sum("$group" not in c for c in soda) == 1
