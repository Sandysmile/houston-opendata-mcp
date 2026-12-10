"""Tool: find the City form for what a resident wants to do."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from houston_opendata import forms, portal
from houston_opendata.models import Department, FormDetails, FormGoal
from houston_opendata.tool_docs import TOOL_DESCRIPTIONS


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="houston_find_form",
        description=TOOL_DESCRIPTIONS["houston_find_form"],
        annotations={
            "title": "Find a City form",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def houston_find_form(
        goal: FormGoal,
        department: Department | None = None,
        details: FormDetails | None = None,
    ) -> dict[str, Any]:
        try:
            return forms.find_form(goal, department, details)
        except portal.PortalError as exc:
            return exc.as_dict()
