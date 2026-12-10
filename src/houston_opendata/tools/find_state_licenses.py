"""Tool: TDLR state licenses in a Houston ZIP code (Ask Houston+ only)."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from houston_opendata import licenses, portal
from houston_opendata.models import CityZip, LicenseType
from houston_opendata.tool_docs import TOOL_DESCRIPTIONS


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="houston_find_state_licenses",
        description=TOOL_DESCRIPTIONS["houston_find_state_licenses"],
        annotations={
            "title": "State licenses in a Houston ZIP code",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def houston_find_state_licenses(
        zip_code: CityZip,
        license_type: LicenseType | None = None,
        limit: Annotated[
            int, Field(ge=1, le=25, description="Businesses to list, 1 to 25.")
        ] = 10,
    ) -> dict[str, Any]:
        try:
            return await licenses.find_licenses(zip_code, license_type, limit)
        except portal.PortalError as exc:
            return exc.as_dict()
