"""Tools submodule — one tool per file.

Each tool module exposes a `register(mcp)` function. To add a tool, create
`tools/<your_tool>.py`, import it below, and call its `register` function.
"""

from __future__ import annotations

from houston_opendata.config import settings
from houston_opendata.tools import (
    air_quality,
    browse_catalog,
    describe_table,
    find_form,
    find_policy,
    find_state_licenses,
    get_dataset,
    lookup_address,
    lookup_baby_names,
    query_records,
    search_datasets,
    weather_forecast,
)


def register_tools(mcp) -> None:
    """Register all tools with the MCP server."""
    search_datasets.register(mcp)
    get_dataset.register(mcp)
    describe_table.register(mcp)
    query_records.register(mcp)
    browse_catalog.register(mcp)
    find_form.register(mcp)
    find_policy.register(mcp)
    if settings.use_arcgis:  # Ask Houston+ only
        lookup_address.register(mcp)
        weather_forecast.register(mcp)
        air_quality.register(mcp)
        find_state_licenses.register(mcp)
        lookup_baby_names.register(mcp)


__all__ = ["register_tools"]
