"""Texas baby names over time, from the Social Security Administration (SSA).

Used only by Ask Houston+ (USE_ARCGIS=true). Reads data/ssa_texas_baby_names.csv.gz,
built from TX.TXT in SSA's state-specific download by
scripts/extract_ssa_texas.py, and its .meta.json (release, years covered).

SSA publishes names by state, not by city, so every answer is for Texas. A
name, year and sex that SSA didn't publish is "unavailable", never zero.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from houston_opendata.portal import PortalError

DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_FILE = DATA_DIR / "ssa_texas_baby_names.csv.gz"
META_FILE = DATA_DIR / "ssa_texas_baby_names.meta.json"
SOURCE = {
    "name": "Social Security Administration, Baby Names from Social Security "
    "Card Applications: State-specific data (Texas)",
    "url": "https://www.ssa.gov/OACT/babynames/limits.html",
}
MAX_NAMES = 10
_NAME = re.compile(r"^[A-Za-z]{2,15}$")
_NAME_HINT = "Give one to ten first names, letters only, such as Sofia, Sophia."


@lru_cache(maxsize=1)
def load() -> tuple[dict[str, Any] | None, dict[tuple[str, int, str], int]]:
    """(metadata, counts by (lowercase name, year, sex)), or (None, {})."""
    if not DATA_FILE.exists() or not META_FILE.exists():
        return None, {}
    meta = json.loads(META_FILE.read_text(encoding="utf-8"))
    counts: dict[tuple[str, int, str], int] = {}
    with gzip.open(DATA_FILE, "rb") as raw:
        for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8")):
            key = (row["name"].lower(), int(row["birth_year"]), row["sex"])
            counts[key] = int(row["count"])
    return (meta, counts) if counts else (None, {})


def clean_names(names: list[str] | str) -> list[str]:
    if isinstance(names, str):
        names = [n for n in re.split(r"[,\s]+", names) if n]
    cleaned: list[str] = []
    for name in names:
        name = str(name).strip()
        if not _NAME.match(name):
            raise PortalError(f"{name!r} isn't a name SSA publishes.", _NAME_HINT)
        if name.capitalize() not in cleaned:
            cleaned.append(name.capitalize())
    if not 1 <= len(cleaned) <= MAX_NAMES:
        raise PortalError("Give one to ten names.", _NAME_HINT)
    return cleaned


def lookup(
    names: list[str] | str, start_year: int | None = None, end_year: int | None = None
) -> dict[str, Any]:
    """Annual Texas counts for each name and SSA sex category."""
    wanted = clean_names(names)
    meta, counts = load()
    base = {"geography": "Texas", "chart_label": "Texas", "names": wanted}
    if meta is None:
        return {
            **base,
            "error": "The Texas baby-name file hasn't been loaded yet.",
            "hint": "Run scripts/extract_ssa_texas.py on SSA's namesbystate.zip, "
            "then commit data/ssa_texas_baby_names.csv.gz.",
            "source": SOURCE,
        }

    first = meta["coverage"]["first_year"]
    last = meta["coverage"]["last_year"]
    start = first if start_year is None else int(start_year)
    end = last if end_year is None else int(end_year)
    if start > end:
        raise PortalError(
            "start_year is after end_year.", "Swap the years, such as 1990-2024."
        )
    notes = []
    if start < first or end > last:
        notes.append(
            f"The data covers {first}-{last}, so the years were trimmed to "
            f"{max(start, first)}-{min(end, last)}."
        )
    start, end = max(start, first), min(end, last)
    if start > end:
        raise PortalError(f"The data covers {first}-{last}.", "Pick years in range.")

    series = []
    for name in wanted:
        for sex in ("F", "M"):
            points = []
            for year in range(start, end + 1):
                count = counts.get((name.lower(), year, sex))
                points.append(
                    {
                        "year": year,
                        "count": count,
                        "status": "published" if count is not None else "unavailable",
                    }
                )
            published = [p for p in points if p["count"] is not None]
            if not published:
                continue
            peak = max(published, key=lambda p: p["count"])
            series.append(
                {
                    "name": name,
                    "sex": sex,
                    "points": points,
                    "years_published": len(published),
                    "total_published": sum(p["count"] for p in published),
                    "peak": {"year": peak["year"], "count": peak["count"]},
                }
            )
        if not any(s["name"] == name for s in series):
            notes.append(f"{name}: no published Texas count in {start}-{end}.")

    return {
        **base,
        "start_year": start,
        "end_year": end,
        "series": series,
        "notes": notes,
        "unavailable_means": meta["unpublished_counts"],
        "release": meta["release"],
        "coverage": meta["coverage"],
        "source": SOURCE,
    }
