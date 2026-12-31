"""The documented command line workflow, with the files in examples/."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from tests.unit.test_climate_files import epw
from wanger_greensite.interfaces.cli import main

EXAMPLES = Path(__file__).parents[2] / "examples"


class Cli:
    def __init__(self, folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
        self.database = folder / "greensite.db"
        self.capsys = capsys

    def __call__(self, *arguments: object, status: int = 0) -> str:
        """Run a command. Return its output, or its errors if it should fail."""
        code = main(["--database", str(self.database), *map(str, arguments)])
        captured = self.capsys.readouterr()
        assert code == status, captured.err
        return captured.err if status else captured.out

    def record(self, *arguments: object) -> dict[str, Any]:
        result: dict[str, Any] = json.loads(self(*arguments))
        return result


@pytest.fixture
def cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Cli:
    run = Cli(tmp_path, capsys)
    run("init")
    return run


def test_documented_workflow(cli: Cli, tmp_path: Path) -> None:
    project = cli.record("project", "create", "Synthetic example", "--country", "DE")["id"]
    source = ("--source", "Synthetic example", "--type", "dataset", "--synthetic")
    evidence = cli.record("evidence", project, *source)["id"]
    site = cli.record("site", "add", project, "Synthetic", "--time-zone", "Europe/Berlin")["id"]
    label = ("--classification", "estimated", "--evidence", evidence)
    boundary = EXAMPLES / "boundary.geojson"
    stored = cli.record(
        "boundary",
        "import",
        site,
        boundary,
        "--crs",
        "EPSG:4326",
        *label,
        "--position-uncertainty",
        "0.1",
    )
    assert stored["verification"]["status"] == "verified"
    scenarios = []
    for name, length in (("Short", "20m"), ("Long", "0.03km")):
        parameters = [f"building_length={length}", "building_width=1200 cm"]
        parameters += ["floor_count=3", "floor_to_floor_height=3m"]
        given = [part for p in parameters for part in ("--parameter", p)]
        created = cli.record("scenario", site, name, *given, "--reason", "Example", "--synthetic")
        scenarios.append(created["id"])
    text = cli("analyse", site, "--date", "2026-06-21", "--instant", "2026-06-21T12:00")
    assert "solar-day: succeeded" in text and "SYNTHETIC" in text
    for scenario in scenarios:
        cli("analyse", site, "--scenario", scenario)
    history = cli("history", site)
    assert "site-geometry  succeeded  current" in history
    run_id = history.split()[1]
    assert cli.record("run", run_id)["parameters"]["instant"].startswith("2026-06-21T12:00:00+02")
    comparison = cli.record("compare", site, *scenarios, "--criteria", EXAMPLES / "criteria.json")
    assert [s["total"] for s in comparison["scores"]] == [1.0, 0.0]

    report = tmp_path / "out" / "report.md"
    cli("report", site, "--output", report)
    text = report.read_text(encoding="utf-8")
    assert "SYNTHETIC DATA" in text
    assert "standard 0.1 m" in text
    assert re.search(r"site_area \| [\d,]+ m2 \| standard", text)
    assert "already exists" in cli("report", site, "--output", report, status=1)
    cli("report", site, "--output", report, "--format", "json", "--force")
    assert json.loads(report.read_text(encoding="utf-8"))["contains_synthetic_data"]
    cli("boundary", "export", site, "--output", tmp_path / "b.geojson")

    export = tmp_path / "project.json"
    cli("project", "export", project, "--output", export)
    assert "already exists" in cli("project", "import", export, status=1)
    cli("project", "delete", project, "--confirm-name", "Synthetic example")
    assert cli("project", "list").strip() == "[]"
    assert cli.record("project", "import", export)["id"] == project
    assert "Synthetic" in cli("site", "list", project)


def test_records_from_files(cli: Cli) -> None:
    project = cli.record("project", "create", "Synthetic")["id"]
    site = cli.record("site", "add", project, "Synthetic", "--location", 51, 9)["id"]
    evidence = cli.record("evidence", project, "--file", EXAMPLES / "evidence.json")["id"]
    climate = json.loads((EXAMPLES / "climate-series.json").read_text())
    path = cli.database.parent / "climate.json"
    path.write_text(json.dumps({**climate, "evidence_ids": [evidence]}))
    assert cli.record("add", "climate-series", site, path)["measurement_height"]["unit"] == "m"
    assert cli.record("add", "assumption", site, EXAMPLES / "assumption.json")["synthetic"]
    text = cli("analyse", site, "--method", "climate-summary", "--heating-base", "18")
    assert "climate-summary: partial" in text


def test_errors_are_clear(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = Cli(tmp_path, capsys)
    assert "greensite init" in missing("project", "list", status=1)
    assert not missing.database.exists()
    missing("init")
    assert "No Site has this identifier" in missing("history", "none", status=1)
    broken = tmp_path / "broken.json"
    broken.write_text("{")
    assert "valid JSON" in missing("project", "import", broken, status=1)
    broken.write_text("{}")
    assert "schema_version" in missing("project", "import", broken, status=1)
    project = missing.record("project", "create", "Synthetic")["id"]
    site = missing.record("site", "add", project, "Synthetic")["id"]
    bad = ("scenario", site, "x", "--reason", "x", "--parameter")
    assert "needs a unit" in missing(*bad, "building_length=20", status=1)
    assert "not a parameter" in missing(*bad, "long", status=1)
    assert "parameters.0.name" in missing(*bad, "tower=20m", status=1)
    folder = missing("boundary", "import", site, tmp_path, status=1)
    assert folder.startswith("Error:")


def test_climate_files(cli: Cli, tmp_path: Path) -> None:
    project = cli.record("project", "create", "Synthetic")["id"]
    source = ("--source", "Synthetic", "--type", "dataset", "--synthetic")
    evidence = cli.record("evidence", project, *source)["id"]
    site = cli.record("site", "add", project, "Synthetic")["id"]
    label = ("--classification", "estimated", "--evidence", evidence)
    weather, table = tmp_path / "weather.epw", tmp_path / "table.csv"
    # Older files name places in Latin-1.
    weather.write_bytes(epw().replace("Nowhere", "Nirgendwö").encode("latin-1"))
    stored = json.loads(
        cli("climate", "import-epw", site, weather, *label, "--variable", "air_temperature")
    )["series"]
    assert [s["name"] for s in stored] == [
        "Dry bulb temperature, Nirgendwö, XXX",
        "Daily mean temperature, Nirgendwö, XXX",
    ]
    table.write_text("time,T\n2026-01-01,1\n2026-01-02,2\n", encoding="utf-8")
    columns = ("--time-column", "time", "--value-column", "T", "--name", "Synthetic")
    kind = ("--variable", "air_temperature", "--statistic", "mean", "--unit", "degC")
    command = ("climate", "import-csv", site, table, *label, *columns, *kind)
    assert "no UTC offset" in cli(*command, "--measured-at", "Nowhere", status=1)
    stored = json.loads(cli(*command, "--measured-at", "Nowhere", "--utc-offset=+01:00"))["series"]
    assert stored[0]["start"] == "2026-01-01T00:00:00+01:00"
    again = cli(*command, "--measured-at", "Nowhere", "--utc-offset=+01:00", status=1)
    assert "already has these samples" in again
    first, _ = json.loads(cli("climate", "imports", site))
    assert (first["encoding"], first["file_name"]) == ("ISO 8859-1", "weather.epw")
    copy = tmp_path / "copy.epw"
    cli("climate", "export-file", first["id"], "--output", copy)
    assert copy.read_bytes() == weather.read_bytes()
