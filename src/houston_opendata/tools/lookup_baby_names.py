"""Tool: Texas baby-name trends from SSA (Ask Houston+ only)."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from houston_opendata import baby_names, portal
from houston_opendata.tool_docs import TOOL_DESCRIPTIONS

Year = Annotated[int, Field(ge=1880, le=2100)]


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="houston_lookup_baby_names",
        description=TOOL_DESCRIPTIONS["houston_lookup_baby_names"],
        annotations={
            "title": "Texas baby names over time",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def houston_lookup_baby_names(
        names: Annotated[
            list[Annotated[str, Field(min_length=2, max_length=15)]],
            Field(min_length=1, max_length=10, description="First names, 1 to 10."),
        ],
        start_year: Year | None = None,
        end_year: Year | None = None,
    ) -> dict[str, Any]:
        try:
            return baby_names.lookup(names, start_year, end_year)
        except portal.PortalError as exc:
            return exc.as_dict()
