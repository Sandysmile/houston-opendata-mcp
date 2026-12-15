"""Tool: find a City administrative policy on the City's own policy page."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from houston_opendata import policies, portal
from houston_opendata.models import PolicyQuery
from houston_opendata.tool_docs import TOOL_DESCRIPTIONS


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="houston_find_policy",
        description=TOOL_DESCRIPTIONS["houston_find_policy"],
        annotations={
            "title": "Find a City administrative policy",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def houston_find_policy(
        query: PolicyQuery,
        include_sections: bool = True,
    ) -> dict[str, Any]:
        try:
            return await policies.find_policy(query, include_sections)
        except portal.PortalError as exc:
            return exc.as_dict()
