"""Summarize the City of Houston Open Data Portal for a one-slide brief.

Uses the same portal connection as the Ask Houston tools (fixed origin,
read-only). Run from the repository folder:

    uv run python scripts/portal_brief.py

Prints the numbers and saves them to eval/portal_brief.md: datasets, files and
their formats, how many datasets can be queried row by row, departments,
topics, licenses and how recently datasets were updated.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from houston_opendata import portal  # noqa: E402
from houston_opendata.config import settings  # noqa: E402

PAGE = 500
OUT = Path(__file__).resolve().parents[1] / "eval" / "portal_brief.md"


async def all_datasets() -> list[dict]:
    datasets: list[dict] = []
    while True:
        result = await portal._action(
            "package_search",
            {"rows": PAGE, "start": len(datasets), "include_private": "false"},
            "The portal may be busy; try again shortly.",
        )
        batch = result.get("results") or []
        datasets.extend(batch)
        if not batch or len(datasets) >= int(result.get("count") or 0):
            return datasets


def modified(dataset: dict) -> dt.datetime | None:
    value = dataset.get("metadata_modified") or ""
    try:
        return dt.datetime.fromisoformat(value[:19])
    except ValueError:
        return None


async def main() -> int:
    datasets = await all_datasets()
    resources = [r for d in datasets for r in d.get("resources") or []]
    formats = Counter(
        (r.get("format") or "").strip().upper() or "(not set)" for r in resources
    )
    queryable = sum(
        1
        for d in datasets
        if any(r.get("datastore_active") for r in d.get("resources") or [])
    )
    departments = Counter(
        (d.get("organization") or {}).get("title") or "(none)" for d in datasets
    )
    topics = Counter(g.get("title") for d in datasets for g in d.get("groups") or [])
    licenses = Counter(d.get("license_title") or "(not set)" for d in datasets)
    dates = [m for m in (modified(d) for d in datasets) if m]
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    within_year = sum(1 for m in dates if (now - m).days <= 365)
    total = len(datasets)
    publishing = len([k for k in departments if k != "(none)"])

    def top(counter: Counter, n: int) -> str:
        return "; ".join(f"{k} ({v})" for k, v in counter.most_common(n))

    lines = [
        "# City of Houston Open Data Portal: brief",
        "",
        f"Source: {settings.portal_url} (CKAN API), read {now:%Y-%m-%d %H:%M} UTC "
        "with scripts/portal_brief.py.",
        "",
        "| Measure | Value |",
        "|---|---|",
        f"| Datasets | {len(datasets)} |",
        f"| Files (resources) | {len(resources)} |",
        f"| File formats | {top(formats, 10)} |",
        f"| Datasets queryable row by row (DataStore) | {queryable} of {total} |",
        f"| Departments publishing | {publishing} |",
        f"| Top departments | {top(departments, 5)} |",
        f"| Topics | {len(topics)}; top: {top(topics, 5)} |",
        f"| Licenses | {top(licenses, 4)} |",
        f"| Updated in the last 12 months | {within_year} of {total} datasets |",
        f"| Most recent update | {max(dates):%Y-%m-%d} |"
        if dates
        else "| Most recent update | unknown |",
        "",
    ]
    text = "\n".join(lines)
    print(text)
    OUT.write_text(text, encoding="utf-8")
    print(f"Saved to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
