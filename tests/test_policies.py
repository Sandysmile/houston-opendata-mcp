"""houston_find_policy: the City's Administrative Policies page, read live.

The page and PDF are canned here, so the tests run without network access.
"""

from __future__ import annotations

import json

import pytest
from fastmcp import Client

from houston_opendata import agent, policies, portal
from houston_opendata.app import mcp

PDF_87 = (
    "https://www.houstontx.gov/sites/default/files/migrated/policies/"
    "adminpolicies/8-7.pdf"
)

# Shaped like the City page: plain-text section headings, one list item per
# policy with only the title linked, attachments as nested items.
INDEX_HTML = f"""
<html><body>
<h2>Employee Policies and Procedures</h2><h3>Administrative Policies</h3>
<p><strong>SECTION 2 - GENERAL GOVERNMENT</strong></p>
<ul>
  <li>2-1 -- <a href="/sites/default/files/migrated/policies/adminpolicies/2-1.pdf">
      Placing Items on the City Council Agenda</a> -- 12.04.2012</li>
  <li>2-2 -- <a href="https://www.houstontx.gov/sites/default/files/migrated/policies/adminpolicies/2-2.pdf">Motor Vehicle Use</a>
      -- (updated 01.19.2021, <em>attachments below are fillable .pdf's</em>)
    <ul><li><a href="/a.pdf">Attachment 1 - Form 1 Request</a></li></ul>
  </li>
</ul>
<p>SECTION 8 - COMPUTERS</p>
<ul>
  <li>8-1 -- <a href="https://www.houstontx.gov/sites/default/files/migrated/policies/adminpolicies/8-1.pdf">Acceptable Use of City Data, Information Systems</a> -- 11.30.2023</li>
  <li>8-2 -- <a href="https://houstontx.gov/policies/adminpolicies/8-2.html">Cybersecurity Program</a> -- 10.17.2014</li>
  <li>8-7 -- <a href="{PDF_87}">Open Data</a> -- 09.18.2014</li>
</ul>
</body></html>
"""  # noqa: E501

PDF_PAGES = [
    "CITY OF HOUSTON\nAdministrative Procedure\nSubject: Open Data\nA.P. No. 8-7\n"
    "1. AUTHORITY\n1.1 Article VI, Section 7a\n2. PURPOSE\n3. RATIONALE\n"
    "4. OBJECTIVES\n4.1 Provide a procedure",
    "5. SCOPE\n6. DEFINITIONS",
    "7. RESPONSIBILITIES\n7.1 The EDO\n8. PROCEDURE",
    "APPENDIX\nSample contract language",
]


@pytest.fixture
def city(monkeypatch):
    fetched: list[str] = []

    async def fake_get(url):
        fetched.append(url)
        if url == policies.INDEX_URL:
            return INDEX_HTML.encode()
        if url.endswith(".pdf"):
            return b"%PDF canned"
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(policies, "_get", fake_get)
    monkeypatch.setattr(policies, "_pdf_pages", lambda content: PDF_PAGES)
    monkeypatch.setattr(policies, "_cache", {})
    return fetched


async def call(args: dict) -> dict:
    async with Client(mcp) as client:
        result = await client.call_tool("houston_find_policy", args)
    return json.loads(result.content[0].text)


def test_page_is_parsed_into_policies_with_sections():
    found = {p["number"]: p for p in policies.parse_policy_list(INDEX_HTML)}
    assert set(found) == {"2-1", "2-2", "8-1", "8-2", "8-7"}  # no attachments
    assert found["8-7"] == {
        "number": "8-7",
        "title": "Open Data",
        "date_or_status": "09.18.2014",
        "section": "Section 8 - Computers",
        "url": PDF_87,
        "document_type": "pdf",
    }
    assert found["2-1"]["url"].startswith("https://houstontx.gov/sites/")
    assert found["8-2"]["document_type"] == "web page"
    assert found["2-2"]["date_or_status"].startswith("(updated 01.19.2021")


@pytest.mark.parametrize(
    ("query", "first"),
    [
        ("Where can I read the City's open data policy?", "8-7"),
        ("AP 8-7", "8-7"),
        ("cybersecurity", "8-2"),
        ("motor vehicle use", "2-2"),
    ],
)
def test_policies_are_matched_by_number_or_title(query, first):
    listed = policies.parse_policy_list(INDEX_HTML)
    assert policies.match_policies(query, listed)[0]["number"] == first


def test_pdf_headings_come_with_page_numbers():
    headings = policies.headings_from_pages(PDF_PAGES)
    assert headings[0] == {"heading": "1. AUTHORITY", "page": 1}
    assert {"heading": "7. RESPONSIBILITIES", "page": 3} in headings
    assert headings[-1] == {"heading": "APPENDIX", "page": 4}
    assert all("1.1" not in h["heading"] for h in headings)


async def test_q11_open_data_policy_from_the_city_page(city):
    result = await call({"query": "Where can I read the City's open data policy?"})
    best = result["best_match"]
    assert result["found"] is True
    assert result["source"]["url"] == policies.INDEX_URL
    assert (best["number"], best["title"], best["url"]) == ("8-7", "Open Data", PDF_87)
    assert best["date_or_status"] == "09.18.2014"
    assert best["page_count"] == 4
    assert {"heading": "7. RESPONSIBILITIES", "page": 3} in best["sections"]
    assert city == [policies.INDEX_URL, PDF_87]


async def test_web_page_policies_skip_the_pdf_step(city):
    result = await call({"query": "8-2"})
    assert result["best_match"]["document_type"] == "web page"
    assert "sections" not in result["best_match"]
    assert city == [policies.INDEX_URL]


async def test_unmatched_query_points_back_to_the_city_page(city):
    result = await call({"query": "parking for employees"})
    assert result["found"] is False
    assert result["source"]["url"] == policies.INDEX_URL


async def test_unreadable_pdf_still_returns_the_policy(city, monkeypatch):
    def broken(content):
        raise ValueError("bad pdf")

    monkeypatch.setattr(policies, "_pdf_pages", broken)
    result = await call({"query": "open data"})
    assert result["best_match"]["number"] == "8-7"
    assert "error" in result["best_match"]["sections_error"]


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        (PDF_87, True),
        ("https://houstontx.gov/policies/administrative-policies", True),
        ("http://www.houstontx.gov/x.pdf", False),
        ("https://example.com/8-7.pdf", False),
        ("https://houstontx.gov.example.com/8-7.pdf", False),
    ],
)
def test_only_houstontx_gov_links_are_followed(url, allowed):
    assert policies._allowed(url) is allowed


async def test_off_site_link_is_refused_before_any_request(monkeypatch):
    class NoClient:
        def __init__(self, *args, **kwargs):
            raise AssertionError("no request should be made")

    monkeypatch.setattr(policies.httpx, "AsyncClient", NoClient)
    with pytest.raises(portal.PortalError):
        await policies._get("https://example.com/8-7.pdf")


def test_agent_runs_the_policy_tool(city):
    text = agent.run_tool("houston_find_policy", {"query": "open data"})
    assert json.loads(text)["best_match"]["number"] == "8-7"


def test_appendix_headings_in_any_case_but_not_sentences():
    pages = [
        "1. AUTHORITY",
        "Appendix\nAppendix A shows the sample language.",
        "9. Appendix",
    ]
    headings = [h["heading"] for h in policies.headings_from_pages(pages)]
    assert headings == ["1. AUTHORITY", "Appendix", "9. Appendix"]
