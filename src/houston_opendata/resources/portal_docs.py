"""Reference notes the model can read without a tool call."""

from __future__ import annotations

from fastmcp import FastMCP

SOURCES_TEXT = """\
Data sources behind each tool. Every source is public, and every address is
fixed in the server's code.

Ask Houston (City of Houston sources)
- City of Houston Open Data Portal, https://data.houstontx.gov (CKAN, read live):
  houston_search_datasets, houston_browse_catalog, houston_get_dataset,
  houston_describe_table, houston_query_records.
- Planning and Development forms, https://www.houstontx.gov/planning/forms, and
  Office of Business Opportunity forms,
  https://www.houstontx.gov/obo/certification-apps-and-forms and
  https://houstontx.gov/obo/documents-and-forms: houston_find_form. Read from a
  reviewed catalog in the package (data/houston_forms_catalog.csv, 70 records,
  links checked 2026-12-09), with department contacts and reviewed clarifying
  questions.
- City of Houston Administrative Policies,
  https://houstontx.gov/policies/administrative-policies (read live, the
  official list), plus each policy's PDF for section headings:
  houston_find_policy.

Ask Houston+ (adds state, federal and City GIS sources)
- City GIS layers on ArcGIS Online (site addresses, city limits, council
  districts, super neighborhoods): houston_lookup_address.
- National Weather Service, https://api.weather.gov: houston_weather_forecast.
- EPA AirNow, https://www.airnowapi.org: houston_air_quality.
- City ZIP code list (118 ZIP codes, from the City portal; centers from the
  Census Bureau): used by the weather, air quality and license tools.
- TDLR All Licenses on the Texas Open Data Portal,
  https://data.texas.gov/Business/TDLR-All-Licenses/7358-krk7 (read live):
  houston_find_state_licenses. Column names are checked against the portal's
  data dictionary, https://data.texas.gov/api/views/7358-krk7.json. ZIP codes
  are registered business addresses, not job locations.
- Social Security Administration state baby names (Texas),
  https://www.ssa.gov/OACT/babynames/limits.html, stored in the package
  (data/ssa_texas_baby_names.csv.gz): houston_lookup_baby_names. Texas only.

This is a hackathon prototype, not an official City of Houston service."""


def register(mcp: FastMCP) -> None:
    """Register the portal reference resources with the MCP server."""

    @mcp.resource("houston://info/server")
    def server_info() -> str:
        """What this server is and how its tools fit together."""
        return (
            "Read-only access to public data on the City of Houston Open Data "
            "portal (data.houstontx.gov), which runs on CKAN.\n\n"
            "Typical flow: houston_search_datasets -> houston_get_dataset (which "
            "already lists each table's columns) -> houston_query_records. Use "
            "houston_browse_catalog to see what the portal covers, and "
            "houston_describe_table to check how values are written before "
            "filtering.\n\n"
            "For counts, totals or averages, pass `summary` to "
            "houston_query_records; the server does the arithmetic.\n\n"
            "Resources with queryable=false, such as ArcGIS services and PDFs, "
            "cannot be read row by row; use their download_url.\n\n"
            "For City forms, use houston_find_form; for City administrative "
            "policies, houston_find_policy. In Ask Houston+, "
            "houston_find_state_licenses covers TDLR licenses by ZIP code and "
            "houston_lookup_baby_names covers Texas baby names. "
            "houston://docs/sources lists every source.\n\n"
            "This is a hackathon prototype, not an official City of Houston service."
        )

    @mcp.resource("houston://docs/sources")
    def sources() -> str:
        """Every data source behind the tools, who publishes it, and how it's read."""
        return SOURCES_TEXT

    @mcp.resource("houston://docs/join-keys")
    def join_keys() -> str:
        """Geographic keys used to connect Houston datasets."""
        return (
            "Standard join keys for connecting Houston datasets:\n"
            "- block group\n- census tract\n- zip code\n- street address\n"
            "- council district\n- super neighborhood\n\n"
            "Not every dataset carries every key. Column names vary, so confirm "
            "them with houston_get_dataset or houston_describe_table before joining."
        )
