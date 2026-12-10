"""houston_lookup_baby_names and the SSA extractor, with a SYNTHETIC TX.TXT.

The names Testa and Testb are made up; these tests check the extractor and the
tool's logic, not real SSA counts.
"""

from __future__ import annotations

import importlib.util
import json
import zipfile
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP

from houston_opendata import agent, baby_names, portal
from houston_opendata.tools import lookup_baby_names

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_TX = (
    "TX,F,2020,Testa,12\nTX,F,2021,Testa,15\nTX,F,2023,Testa,9\n"  # 2022 missing
    "TX,M,2021,Testa,6\n"
    "TX,F,2020,Testb,30\nTX,F,2021,Testb,28\nTX,F,2022,Testb,31\nTX,F,2023,Testb,27\n"
)


def load_extractor():
    spec = importlib.util.spec_from_file_location(
        "extract_ssa_texas", ROOT / "scripts" / "extract_ssa_texas.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def texas(tmp_path, monkeypatch):
    archive = tmp_path / "namesbystate.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("TX.TXT", SYNTHETIC_TX)
        z.writestr("CA.TXT", "CA,F,2020,Other,5\n")
    out = tmp_path / "data"
    extractor = load_extractor()
    assert (
        extractor.main([str(archive), "--release", "TEST", "--out-dir", str(out)]) == 0
    )
    monkeypatch.setattr(baby_names, "DATA_FILE", out / "ssa_texas_baby_names.csv.gz")
    monkeypatch.setattr(baby_names, "META_FILE", out / "ssa_texas_baby_names.meta.json")
    baby_names.load.cache_clear()
    yield out
    baby_names.load.cache_clear()


async def call(args: dict) -> dict:
    server = FastMCP("test")
    lookup_baby_names.register(server)
    async with Client(server) as client:
        result = await client.call_tool("houston_lookup_baby_names", args)
    return json.loads(result.content[0].text)


def test_extractor_keeps_only_texas_and_records_coverage(texas):
    meta = json.loads((texas / "ssa_texas_baby_names.meta.json").read_text())
    assert meta["rows"] == 8
    assert meta["coverage"] == {
        "geography": "Texas",
        "first_year": 2020,
        "last_year": 2023,
    }
    assert meta["release"] == "TEST"


def test_extractor_rejects_malformed_lines(tmp_path):
    bad = tmp_path / "TX.TXT"
    bad.write_text("TX,F,2020,Testa\n")
    with pytest.raises(SystemExit):
        load_extractor().main([str(bad), "--release", "x", "--out-dir", str(tmp_path)])


async def test_q13_trend_is_labelled_texas_with_unavailable_years(texas):
    result = await call({"names": ["testa", "Testb"], "start_year": 2020})
    assert result["chart_label"] == "Texas"
    testa_f = next(
        s for s in result["series"] if (s["name"], s["sex"]) == ("Testa", "F")
    )
    assert {"year": 2022, "count": None, "status": "unavailable"} in testa_f["points"]
    assert testa_f["peak"] == {"year": 2021, "count": 15}
    pairs = {(s["name"], s["sex"]) for s in result["series"]}
    assert pairs == {("Testa", "F"), ("Testa", "M"), ("Testb", "F")}
    assert result["source"]["url"].startswith("https://www.ssa.gov/")


async def test_years_outside_the_data_are_trimmed(texas):
    result = await call({"names": ["Testb"], "start_year": 1990, "end_year": 2030})
    assert (result["start_year"], result["end_year"]) == (2020, 2023)
    assert result["notes"]


async def test_unknown_name_has_no_series(texas):
    result = await call({"names": ["Nobody"]})
    assert result["series"] == []
    assert "Nobody" in result["notes"][0]


@pytest.mark.parametrize("bad", [["Sofia1"], ["O'Brien"], [f"N{i}x" for i in range(3)]])
def test_names_must_be_letters_only(bad):
    with pytest.raises(portal.PortalError):
        baby_names.clean_names(bad)


def test_missing_data_file_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(baby_names, "DATA_FILE", tmp_path / "none.csv.gz")
    monkeypatch.setattr(baby_names, "META_FILE", tmp_path / "none.json")
    baby_names.load.cache_clear()
    result = baby_names.lookup(["Sofia", "Sophia"])
    baby_names.load.cache_clear()
    assert "hasn't been loaded" in result["error"]


def test_agent_runs_the_names_tool_only_in_ask_houston_plus(texas):
    args = {"names": ["Testb"]}
    plus = json.loads(agent.run_tool("houston_lookup_baby_names", args, True))
    assert plus["series"][0]["years_published"] == 4
    base = json.loads(agent.run_tool("houston_lookup_baby_names", args, False))
    assert base["error"].startswith("Unknown tool")
