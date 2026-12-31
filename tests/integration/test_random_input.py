"""Seeded random input: requests must never cause a server error or a wrong measure."""

import copy
import json
import math
import random
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from tests.conftest import UTM32
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.geometry import BoundaryGeometry
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app
from wanger_greensite.interfaces.demo import create_demo
from wanger_greensite.shared.serialization import to_jsonable

EXAMPLES = Path(__file__).parents[2] / "examples"
ODD: tuple[Any, ...] = (
    *(None, True, False, 0, -1, 1e308, -1e-320, 2**70, "", " ", "\0", "\ud83d", "NaN", "é" * 5000),
    *([], {}, [[]], [None], {"type": "Polygon"}, "9999-12-31T23:59:59Z", "0001-01-01", "m", "K"),
)


def places(value: Any, path: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    found = [path] if path else []
    if isinstance(value, dict | list):
        for key in value if isinstance(value, dict) else range(len(value)):
            found += places(value[key], (*path, key))
    return found


def damaged(value: Any, rng: random.Random) -> Any:
    """Replace, remove, or duplicate one to three parts of a valid document."""
    value = copy.deepcopy(value)
    for _ in range(rng.randint(1, 3)):
        options = places(value)
        if not options:
            break
        *parents, last = rng.choice(options)
        target = value
        for step in parents:
            target = target[step]
        action = rng.random()
        if action < 0.7:
            target[last] = copy.deepcopy(rng.choice(ODD))
        elif action < 0.85 or not isinstance(target, list):
            del target[last]
        else:
            target.append(target[last])
    return value


@pytest.mark.parametrize("seed", range(4))
def test_damaged_requests_are_client_errors_and_leave_reports_working(url: str, seed: int) -> None:
    rng = random.Random(seed)
    services = build_services(Settings(database_url=url))
    site = services.sites.get(create_demo(services))
    evidence = services.projects.list_evidence(site.project_id, limit=1, offset=0).items[0]
    climate = json.loads((EXAMPLES / "climate-series.json").read_text())
    feature = json.loads((EXAMPLES / "boundary.geojson").read_text())
    boundary = {"geojson": feature, "crs": "EPSG:4326", "classification": "unknown"}
    length = {"magnitude": 20, "unit": "m"}
    stated = {"kind": "standard", "value": {"magnitude": 0.1, "unit": "m"}}
    parameter = {"name": "building_length", "value": length, "reason": "x", "uncertainty": stated}
    root, project = f"/sites/{site.id}", f"/projects/{site.project_id}"
    requests = [
        (f"{root}/climate-series", {**climate, "evidence_ids": [evidence.id]}),
        (f"{root}/boundaries", {**boundary, "position_uncertainty": stated}),
        ("/boundaries/validate", {"geojson": feature, "crs": "EPSG:4326"}),
        (f"{root}/assumptions", json.loads((EXAMPLES / "assumption.json").read_text())),
        (f"{project}/evidence", json.loads((EXAMPLES / "evidence.json").read_text())),
        (f"{root}/scenarios", {"name": "x", "parameters": [parameter]}),
        (f"{root}/analyses", {"date": "2026-06-21", "instant": "2026-06-21T12:00:00Z"}),
        ("/projects/import", json.loads(export(services, site.project_id))),
    ]
    app = create_app(Settings(database_url="sqlite://"), services)
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as client:
        for path, body in requests:
            for _ in range(25):
                text = json.dumps(damaged(body, rng))
                headers = {"Content-Type": "application/json"}
                response = client.post(f"/api/v1{path}", content=text, headers=headers)
                assert response.status_code < 500, (path, text[:2000], response.text)
        # Whatever was accepted must not break the site.
        for name in ("report", "decision-support", "analysis-history"):
            assert client.get(f"/api/v1{root}/{name}").status_code == 200, name
    services.engine.dispose()


def export(services: Services, project_id: str) -> str:
    return json.dumps(to_jsonable(services.transfer.export_project(project_id)))


def test_measures_do_not_depend_on_how_a_shape_is_written() -> None:
    rng = random.Random(5)
    geospatial = PyprojGeospatialProcessor()

    def values(polygons: Any) -> list[float]:
        m = geospatial.verify(BoundaryGeometry(polygons), UTM32).measures
        assert m is not None and m.sensitivity is not None
        s = m.sensitivity
        factors = (s.area_factor.magnitude, s.perimeter_factor, s.shortest_edge.magnitude)
        return [m.area.magnitude, m.perimeter.magnitude, m.centroid.latitude, *factors]

    for _ in range(60):
        n, size = rng.randint(3, 12), 10 ** rng.uniform(1, 3)
        x0, y0 = rng.uniform(300_000, 700_000), rng.uniform(4_500_000, 7_500_000)
        ring = []
        for k in range(n):
            angle, radius = 2 * math.pi * k / n, size * rng.uniform(0.6, 1)
            ring.append((x0 + radius * math.cos(angle), y0 + radius * math.sin(angle)))
        turn = rng.randrange(n)
        other = [*ring[turn:], *ring[:turn]]
        if rng.random() < 0.5:
            other.reverse()
        first = values((((*ring, ring[0]),),))
        assert values((((*other, other[0]),),)) == pytest.approx(first, rel=1e-6)
