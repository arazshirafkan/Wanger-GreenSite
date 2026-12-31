"""The synthetic label must survive every transformation."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from tests.conftest import UTM32, rectangle
from wanger_greensite.bootstrap import Services
from wanger_greensite.domain.analysis import AnalysisParameters
from wanger_greensite.domain.entities import (
    Evidence,
    ObservedProperty,
    ScenarioParameter,
    ScenarioParameterName,
    Site,
)
from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import Quantity, Unit
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app
from wanger_greensite.interfaces.demo import create_demo
from wanger_greensite.reporting.markdown import render_markdown

SYNTHETIC = Classification.SYNTHETIC


def test_every_output_of_the_demo_is_labelled(services: Services) -> None:
    site = services.sites.get(create_demo(services))
    scenarios = services.sites.list_scenarios(site.id, limit=10, offset=0).items
    runs = services.analysis.list_runs(site.id, limit=10, offset=0).items
    assert all(run.contains_synthetic_data for run in runs)
    assert {r.classification for run in runs for r in run.results} == {SYNTHETIC}
    comparison = services.comparison.compare(site.id, [s.id for s in scenarios])
    assert comparison.contains_synthetic_data
    cells = [c for row in comparison.rows for c in row.cells if c.result_id]
    assert cells and {c.classification for c in cells} == {SYNTHETIC}
    support = services.decisions.advise(site.id)
    assert support.contains_synthetic_data
    from_results = [f for f in support.findings if f.result_ids]
    assert from_results and all(f.depends_on_synthetic_data for f in from_results)
    report = services.reports.site_report(site.id)
    assert report.contains_synthetic_data and "SYNTHETIC DATA" in render_markdown(report)
    assert services.transfer.export_project(site.project_id).contains_synthetic_data


def test_api_responses_keep_the_label(services: Services) -> None:
    site = services.sites.get(create_demo(services))
    app = create_app(Settings(database_url="sqlite://"), services)
    with TestClient(app, base_url="http://localhost") as client:

        def get(path: str) -> Any:
            return client.get(f"/api/v1{path}").json()

        root = f"/sites/{site.id}"
        for name in ("boundaries", "observations", "climate-series"):
            items = get(f"{root}/{name}")["items"]
            assert items and {i["classification"] for i in items} == {"synthetic"}
        for name in ("assumptions", "scenarios"):
            assert all(i["synthetic"] for i in get(f"{root}/{name}")["items"])
        assert get(f"/projects/{site.project_id}/evidence")["items"][0]["synthetic"]
        assert get(f"{root}/boundary.geojson")["properties"]["synthetic"] is True
        assert all(r["contains_synthetic_data"] for r in get(f"{root}/analyses")["items"])
        for path in (f"{root}/report", f"{root}/decision-support"):
            assert get(path)["contains_synthetic_data"] is True
        assert get(f"/projects/{site.project_id}/export")["contains_synthetic_data"] is True


@pytest.mark.parametrize("subject", ["boundary", "observation", "assumption", "location"])
def test_synthetic_evidence_needs_a_synthetic_record(
    services: Services, site: Site, evidence: Evidence, subject: str
) -> None:
    ids = (evidence.id,)
    estimated = Classification.ESTIMATED
    with pytest.raises(InvalidValueError, match="synthetic"):
        if subject == "boundary":
            shape = rectangle(500_000, 5_600_000, 80, 50)
            services.sites.set_boundary(site.id, shape, UTM32, estimated, ids)
        elif subject == "observation":
            value = Quantity(1, Unit.METRE)
            fields = {
                "observed_property": ObservedProperty.ELEVATION,
                "value": value,
                "evidence_ids": ids,
            }
            services.sites.register_observation(site.id, {**fields, "classification": estimated})
        elif subject == "assumption":
            fields = {"description": "x", "reason": "x", "origin": "x", "evidence_ids": ids}
            services.sites.register_assumption(site.id, fields)
        else:
            changes = {
                "location": GeographicPoint(51, 9),
                "location_classification": estimated,
                "location_evidence_ids": ids,
            }
            services.sites.update(site.id, changes, 1)


@pytest.mark.parametrize("subject", ["assumption", "scenario", "location"])
def test_one_synthetic_record_is_enough_for_the_banner(
    services: Services, site: Site, subject: str
) -> None:
    assert not services.reports.site_report(site.id).contains_synthetic_data
    if subject == "assumption":
        fields: dict[str, Any] = {"description": "x", "reason": "x", "origin": "x"}
        services.sites.register_assumption(site.id, {**fields, "synthetic": True})
    elif subject == "scenario":
        height = ScenarioParameter(
            ScenarioParameterName.WINDOW_HEIGHT, Quantity(1, Unit.METRE), "Synthetic"
        )
        services.sites.create_scenario(
            site.id, {"name": "x", "parameters": (height,), "synthetic": True}
        )
    else:
        place = {"location": GeographicPoint(51, 9), "location_classification": SYNTHETIC}
        services.sites.update(site.id, place, 1)
    assert services.reports.site_report(site.id).contains_synthetic_data


def test_synthetic_location_labels_its_results(services: Services, site: Site) -> None:
    place = {"location": GeographicPoint(51, 9), "location_classification": SYNTHETIC}
    services.sites.update(site.id, place, 1)
    noon = AnalysisParameters(instant=datetime(2026, 6, 21, 12, tzinfo=UTC))
    run = services.analysis.run(site.id, method_ids=["solar-position"], parameters=noon)
    assert {r.classification for r in run.results} == {SYNTHETIC}


def test_repository_fixtures_are_labelled() -> None:
    data = Path(__file__).parents[1] / "data"
    for path in data.iterdir():
        assert "SYNTHETIC" in path.read_text(encoding="utf-8")[:200], path.name
    examples = Path(__file__).parents[2] / "examples"
    for path in examples.glob("*.json"):
        assert "ynthetic" in json.dumps(json.loads(path.read_text(encoding="utf-8"))), path.name
