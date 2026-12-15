"""Build the Texas baby-name file from SSA's state-specific download.

Download namesbystate.zip from https://www.ssa.gov/OACT/babynames/limits.html
("State-specific data"), then run from the repository folder:

    uv run python scripts/extract_ssa_texas.py namesbystate.zip \
        --release "2025 data, published May 2026"

It reads only TX.TXT, where each line is `state,sex,year,name,count`, and writes:

    src/houston_opendata/data/ssa_texas_baby_names.csv.gz   name,birth_year,sex,count
    src/houston_opendata/data/ssa_texas_baby_names.meta.json release, years, checksum

It stops on any line that doesn't fit, so a format change is caught at refresh.
Refresh once a year, after SSA's annual release.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[1] / "src" / "houston_opendata" / "data"
NAME = re.compile(r"^[A-Za-z]+$")


def read_tx(path: Path) -> tuple[str, str]:
    """Return (TX.TXT text, SHA-256 of the input file)."""
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            members = [
                m for m in archive.namelist() if Path(m).name.upper() == "TX.TXT"
            ]
            if len(members) != 1:
                raise SystemExit(f"Expected one TX.TXT in {path.name}, found {members}")
            return archive.read(members[0]).decode("utf-8"), digest
    return raw.decode("utf-8"), digest


def parse(text: str) -> list[dict[str, object]]:
    rows, seen = [], set()
    for number, line in enumerate(io.StringIO(text), 1):
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 5:
            raise SystemExit(f"Line {number}: expected 5 fields: {line!r}")
        state, sex, year, name, count = parts
        if state != "TX" or sex not in ("F", "M"):
            raise SystemExit(f"Line {number}: unexpected state or sex: {line!r}")
        if not (year.isdigit() and len(year) == 4 and count.isdigit()):
            raise SystemExit(f"Line {number}: malformed year or count: {line!r}")
        if not NAME.match(name):
            raise SystemExit(f"Line {number}: malformed name: {line!r}")
        key = (name, year, sex)
        if key in seen:
            raise SystemExit(f"Line {number}: duplicate {key}")
        seen.add(key)
        rows.append(
            {"name": name, "birth_year": int(year), "sex": sex, "count": int(count)}
        )
    if not rows:
        raise SystemExit("No rows in TX.TXT")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="namesbystate.zip or TX.TXT")
    parser.add_argument(
        "--release", required=True, help="SSA release label, from the SSA page"
    )
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)

    text, digest = read_tx(args.input)
    rows = sorted(parse(text), key=lambda r: (r["name"], r["birth_year"], r["sex"]))
    years = [int(r["birth_year"]) for r in rows]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    data_file = args.out_dir / "ssa_texas_baby_names.csv.gz"
    # mtime=0 keeps the file identical when the data hasn't changed.
    with gzip.GzipFile(data_file, "wb", mtime=0) as raw:
        with io.TextIOWrapper(raw, encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle, fieldnames=["name", "birth_year", "sex", "count"]
            )
            writer.writeheader()
            writer.writerows(rows)

    meta = {
        "dataset": data_file.name,
        "publisher": "U.S. Social Security Administration",
        "source_page": "https://www.ssa.gov/OACT/babynames/limits.html",
        "input_file": args.input.name,
        "input_sha256": digest,
        "release": args.release,
        "coverage": {
            "geography": "Texas",
            "first_year": min(years),
            "last_year": max(years),
        },
        "rows": len(rows),
        "unpublished_counts": "SSA does not publish a state count when a name is "
        "below its privacy threshold. A missing name, year and sex is shown as "
        "unavailable, never as zero.",
        "extracted_on": dt.date.today().isoformat(),
    }
    meta_file = args.out_dir / "ssa_texas_baby_names.meta.json"
    meta_file.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(rows):,} rows ({min(years)}-{max(years)}) to {data_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
