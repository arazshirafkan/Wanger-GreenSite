"""Regression tests for defects confirmed in the finalization audit. All data is SYNTHETIC.

The numbers are the finding identifiers of docs/audits/REPOSITORY_AUDIT.md.
"""

import copy
import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from tests.conftest import UTM32, rectangle
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.analysis import Currency
from wanger_greensite.domain.entities import (
    Evidence,
    EvidenceType,
    Observation,
    ObservedProperty,
    Site,
)
from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.geometry import SoftwareVersion
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import Quantity, Unit
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app
from wanger_greensite.interfaces.demo import create_demo

API = "/api/v1"


@pytest.fixture
def client(services: Services) -> Iterator[TestClient]:
    app = create_app(Settings(database_url="sqlite://"), services)
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as c:
        yield c


@pytest.mark.parametrize(
    "body",
    [
        {"instant": "0001-01-01T00:00:00+14:00"},
        {"instant": "9999-12-31T23:59:59-14:00"},
        {"local_instant": "0001-01-01T00:00:00"},
        {"local_instant": "9999-12-31T23:59:59"},
    ],
)
def test_ra01_times_at_the_end_of_the_calendar_are_refused(
    client: TestClient, services: Services, site: Site, body: dict[str, str]
) -> None:
    services.sites.update(site.id, {"time_zone": "Asia/Tehran"}, 1)
    if body.get("local_instant", "").startswith("9999"):
        services.sites.update(site.id, {"time_zone": "America/New_York"}, 2)
    response = client.post(f"{API}/sites/{site.id}/analyses", json=body)
    assert response.status_code == 422, response.text


def epw(temperature: str) -> str:
    head = ["LOCATION,Synthetic,,ZZZ,none,0,50.0,8.0,1.0,100.0"]
    head += ["X"] * 6 + ["DATA PERIODS,1,1,Data,Sunday,1/1,1/1"]
    row = "2025,1,1,{0},60,?,{1},1,50" + ",0" * 12 + ",3" + ",0" * 5
    return "\n".join([*head, *(row.format(h, temperature) for h in range(1, 25))])


def test_ra02_an_absurd_sample_is_refused(
    client: TestClient, site: Site, evidence: Evidence
) -> None:
    body = {"content": epw("-1e308"), "classification": "unknown", "evidence_ids": [evidence.id]}
    response = client.post(f"{API}/sites/{site.id}/climate-files/epw", json=body)
    assert response.status_code == 422, response.text


@pytest.fixture
def document(services: Services) -> dict[str, Any]:
    site = services.sites.get(create_demo(services))
    boundary = services.sites.list_boundaries(site.id, limit=1, offset=0).items[0]
    services.sites.set_boundary(
        site.id, boundary.geometry, boundary.crs, boundary.classification, boundary.evidence_ids
    )
    services.sites.update(site.id, {"location_description": "Synthetic"}, 1)
    from wanger_greensite.shared.serialization import to_jsonable

    export = to_jsonable(services.transfer.export_project(site.project_id))
    services.projects.delete(site.project_id, "Synthetic demo project")
    result: dict[str, Any] = json.loads(json.dumps(export))
    return result


def rename(name: str) -> Callable[[Any], None]:
    return lambda d: d["project"].update(name=name)


def reverse_boundaries(d: Any) -> None:
    d["sites"][0]["boundaries"].reverse()


def skip_a_revision(d: Any) -> None:
    d["sites"][0]["boundaries"][1]["revision"] = 7


def invent_a_source(d: Any) -> None:
    run = d["sites"][0]["analysis_runs"][0]
    run["executions"][0]["results"][0]["inputs"][0]["evidence_ids"] = ["missing"]


def invent_an_input(d: Any) -> None:
    run = d["sites"][0]["analysis_runs"][0]
    run["executions"][0]["inputs"][0]["reference"] = "missing"


def zero_version(d: Any) -> None:
    d["project"]["version"] = 0


def future_change(d: Any) -> None:
    d["changes"][0]["version"] = 99


@pytest.mark.parametrize(
    "change",
    [
        rename("a\0b"),
        rename("a\ud800b"),
        reverse_boundaries,
        skip_a_revision,
        invent_a_source,
        invent_an_input,
        zero_version,
        future_change,
    ],
)
def test_ra03_a_damaged_export_is_refused(
    client: TestClient, document: dict[str, Any], change: Callable[[Any], None]
) -> None:
    headers = {"content-type": "application/json"}
    damaged = copy.deepcopy(document)
    change(damaged)
    response = client.post(f"{API}/projects/import", content=json.dumps(damaged), headers=headers)
    assert response.status_code == 422, response.text
    assert client.get(f"{API}/projects").json()["total"] == 0
    intact = client.post(f"{API}/projects/import", content=json.dumps(document), headers=headers)
    assert intact.status_code == 201, intact.text


@pytest.mark.parametrize(
    ("observed", "value"),
    [
        (ObservedProperty.WIND_DIRECTION, 900),
        (ObservedProperty.WIND_DIRECTION, -1),
        (ObservedProperty.GROUND_SLOPE, 120),
        (ObservedProperty.EXISTING_BUILDING_HEIGHT, -3),
    ],
)
def test_ra04_impossible_observations_are_refused(observed: ObservedProperty, value: float) -> None:
    height = observed is ObservedProperty.EXISTING_BUILDING_HEIGHT
    with pytest.raises(InvalidValueError):
        Observation(
            "id-1",
            "id-2",
            observed,
            Quantity(value, Unit.METRE if height else Unit.DEGREE),
            Classification.UNKNOWN,
            (),
            datetime(2026, 1, 1, tzinfo=UTC),
        )


@pytest.mark.parametrize(("second", "conflict"), [(1.0, False), (20.0, True)])
def test_ra05_wind_directions_are_compared_on_the_circle(
    services: Services, site: Site, second: float, conflict: bool
) -> None:
    source = {"source_name": "Station", "evidence_type": EvidenceType.OTHER, "synthetic": False}
    ids = (services.projects.register_evidence(site.project_id, source).id,)
    from wanger_greensite.domain.quantities import ExpandedUncertainty

    for value in (359.0, second):
        fields = {
            "observed_property": ObservedProperty.WIND_DIRECTION,
            "value": Quantity(value, Unit.DEGREE),
            "classification": Classification.MEASURED,
            "evidence_ids": ids,
            "method": "vane",
            "observed_at": datetime(2026, 1, 1, tzinfo=UTC),
            "uncertainty": ExpandedUncertainty(Quantity(5, Unit.DEGREE), 2),
        }
        services.sites.register_observation(site.id, fields)
    found = [
        f
        for f in services.decisions.advise(site.id).findings
        if f.category.value == "conflicting_evidence"
    ]
    assert bool(found) is conflict


def test_ra14_another_geometry_library_makes_results_stale(tmp_path: Path) -> None:
    class Newer(PyprojGeospatialProcessor):
        def software(self) -> tuple[SoftwareVersion, ...]:
            return (SoftwareVersion("pyproj", "99"), *super().software()[1:])

    settings = Settings(database_url=f"sqlite:///{tmp_path}/a.db")
    old = build_services(settings)
    project = old.projects.create({"name": "Synthetic"})
    site = old.sites.register(project.id, {"name": "Synthetic"})
    square = rectangle(500_000, 5_700_000, 50, 50)
    old.sites.set_boundary(site.id, square, UTM32, Classification.ASSUMED, ())
    old.analysis.run(site.id, method_ids=["site-geometry"])
    assert old.analysis.history(site.id)[0].currency is Currency.CURRENT
    old.engine.dispose()
    new = build_services(settings, geospatial=Newer())
    (state,) = new.analysis.history(site.id)
    assert state.currency is Currency.STALE and "geometry libraries" in state.reasons[0]
    new.analysis.run(site.id, method_ids=["site-geometry"])
    assert new.analysis.history(site.id)[1].currency is Currency.CURRENT
    new.engine.dispose()
