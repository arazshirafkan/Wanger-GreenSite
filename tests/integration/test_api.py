import json
from collections.abc import Iterator
from typing import Any

import pytest
from starlette.testclient import TestClient

from wanger_greensite.bootstrap import Services
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app

API = "/api/v1"
RING = [[9.0, 51.0], [9.002, 51.0], [9.002, 51.001], [9.0, 51.001], [9.0, 51.0]]
POLYGON = {"type": "Polygon", "coordinates": [RING]}


@pytest.fixture
def client(services: Services) -> Iterator[TestClient]:
    app = create_app(Settings(database_url="sqlite://", max_request_bytes=200_000), services)
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as c:
        yield c


def post(client: TestClient, path: str, body: Any, status: int = 201) -> Any:
    response = client.post(API + path, json=body)
    assert response.status_code == status, response.text
    return response.json()


@pytest.fixture
def project_id(client: TestClient) -> str:
    return str(post(client, "/projects", {"name": "Synthetic", "country": "DE"})["id"])


@pytest.fixture
def site_id(client: TestClient, project_id: str) -> str:
    body = {"name": "Synthetic", "time_zone": "Europe/Berlin"}
    return str(post(client, f"/projects/{project_id}/sites", body)["id"])


def scenario(name: str, floors: int) -> dict[str, Any]:
    values = {
        "building_length": (20, "m"),
        "building_width": (10, "m"),
        "floor_count": (floors, "count"),
        "floor_to_floor_height": (3, "m"),
    }
    return {
        "name": name,
        "parameters": [
            {"name": k, "value": {"magnitude": m, "unit": u}, "reason": "Synthetic"}
            for k, (m, u) in values.items()
        ],
    }


def test_complete_workflow(client: TestClient, project_id: str, site_id: str) -> None:
    evidence = post(
        client,
        f"/projects/{project_id}/evidence",
        {"source_name": "Synthetic", "evidence_type": "survey", "synthetic": True},
    )
    provenance = {"classification": "synthetic", "evidence_ids": [evidence["id"]]}
    boundary = post(
        client,
        f"/sites/{site_id}/boundaries",
        {"geojson": POLYGON, "crs": "EPSG:4326", **provenance},
    )
    assert boundary["revision"] == 1
    observation = post(
        client,
        f"/sites/{site_id}/observations",
        {
            "observed_property": "elevation",
            "value": {"magnitude": 101, "unit": "m"},
            "uncertainty": {
                "kind": "expanded",
                "half_width": {"magnitude": 0.1, "unit": "m"},
                "coverage_factor": 2,
            },
            **provenance,
        },
    )
    assert observation["uncertainty"]["kind"] == "expanded"
    unknown = post(
        client,
        f"/sites/{site_id}/observations",
        {
            "observed_property": "ground_slope",
            "value": {"reason": "not_available", "explanation": "No survey"},
            "classification": "unknown",
        },
    )
    assert unknown["value"]["reason"] == "not_available"
    assumption = post(
        client,
        f"/sites/{site_id}/assumptions",
        {"description": "Level", "reason": "No survey", "origin": "architect", "impact": "high"},
    )
    reviewed = post(
        client, f"/assumptions/{assumption['id']}/review", {"status": "accepted"}, status=200
    )
    assert reviewed["review_status"] == "accepted"
    post(
        client,
        f"/sites/{site_id}/climate-series",
        {
            "name": "Synthetic",
            "variable": "air_temperature",
            "statistic": "mean",
            "unit": "degC",
            "start": "2026-01-01T00:00:00+01:00",
            "interval_minutes": 1440,
            "values": [1, None, 3],
            "measurement_location": "Synthetic",
            **provenance,
        },
    )
    times = {"instant": "2026-06-21T12:00:00+02:00", "day": "2026-06-21"}
    run = post(client, f"/sites/{site_id}/analyses", times)
    assert client.get(f"{API}/analyses/{run['id']}").json() == run
    sunrise = next(
        r for e in run["executions"] for r in e["results"] if r["indicator"] == "sunrise"
    )
    assert sunrise["value"].endswith("+02:00")

    ids = [
        post(client, f"/sites/{site_id}/scenarios", scenario(name, floors))["id"]
        for name, floors in (("A", 2), ("B", 3))
    ]
    for scenario_id in ids:
        post(client, f"/sites/{site_id}/analyses", {**times, "scenario_id": scenario_id})
    comparison = post(
        client,
        f"/sites/{site_id}/scenario-comparisons",
        {
            "scenario_ids": ids,
            "criteria": [
                {
                    "indicator": "building_height",
                    "weight": 1,
                    "worst": {"magnitude": 12, "unit": "m"},
                    "best": {"magnitude": 6, "unit": "m"},
                    "rationale": "Low rise",
                }
            ],
        },
        status=200,
    )
    assert [s["total"] for s in comparison["scores"]] == [1.0, 0.5]
    post(
        client,
        f"/projects/{project_id}/decisions",
        {
            "decision": "Study A",
            "rationale": "Lower",
            "decided_by_role": "client",
            "scenario_id": ids[0],
        },
    )

    report = client.get(f"{API}/sites/{site_id}/report").json()
    assert report["contains_synthetic_data"] is True
    assert len(report["runs"]) == 3
    markdown = client.get(f"{API}/sites/{site_id}/report", params={"format": "markdown"})
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert "SYNTHETIC DATA" in markdown.text
    export = client.get(f"{API}/projects/{project_id}/export").json()
    assert export["sites"][0]["climate_series"][0]["values"] == [1.0, None, 3.0]
    geojson = client.get(f"{API}/sites/{site_id}/boundary.geojson").json()
    assert geojson["geometry"]["coordinates"] == [RING]
    for path in ("data-assessment", "decision-support"):
        assert client.get(f"{API}/sites/{site_id}/{path}").status_code == 200
    for path in (
        f"/projects/{project_id}/sites",
        f"/projects/{project_id}/evidence",
        f"/projects/{project_id}/decisions",
        f"/sites/{site_id}/boundaries",
        f"/sites/{site_id}/observations",
        f"/sites/{site_id}/assumptions",
        f"/sites/{site_id}/climate-series",
        f"/sites/{site_id}/scenarios",
        f"/sites/{site_id}/analyses",
    ):
        response = client.get(API + path, params={"limit": 1})
        assert response.status_code == 200 and len(response.json()) == 1, path


def test_health_methods_and_openapi(client: TestClient) -> None:
    assert client.get(f"{API}/health").json()["status"] == "ok"
    assert len(client.get(f"{API}/analysis-methods").json()) == 8
    assert f"{API}/sites/{{site_id}}/analyses" in client.get("/openapi.json").json()["paths"]


def test_updates_change_only_supplied_fields(
    client: TestClient, project_id: str, site_id: str
) -> None:
    project = client.patch(f"{API}/projects/{project_id}", json={"region": "North"}).json()
    assert (project["name"], project["country"], project["region"]) == ("Synthetic", "DE", "North")
    site = client.patch(
        f"{API}/sites/{site_id}", json={"location": {"latitude": 51, "longitude": 9}}
    ).json()
    assert site["time_zone"] == "Europe/Berlin"
    response = client.patch(f"{API}/projects/{project_id}", json={"id": "x"})
    assert response.status_code == 422


def test_boundary_validation_reports_problems(client: TestClient) -> None:
    ok = post(client, "/boundaries/validate", {"geojson": POLYGON, "crs": "EPSG:4326"}, 200)
    assert ok["status"] == "verified"
    unknown = post(client, "/boundaries/validate", {"geojson": POLYGON}, 200)
    assert unknown["status"] == "crs_unknown" and unknown["measures"] is None
    bow_tie = {"type": "Polygon", "coordinates": [[[0, 0], [2, 2], [2, 0], [0, 1], [0, 0]]]}
    error = post(client, "/boundaries/validate", {"geojson": bow_tie, "crs": "EPSG:4326"}, 422)
    assert error["error"]["code"] == "invalid_geometry"
    declared = {**POLYGON, "crs": {"type": "name", "properties": {"name": "EPSG:25832"}}}
    error = post(client, "/boundaries/validate", {"geojson": declared, "crs": "EPSG:4326"}, 422)
    assert error["error"]["code"] == "crs_conflict"


@pytest.mark.parametrize(
    ("path", "body", "status", "code"),
    [
        ("/projects", {"name": ""}, 422, "invalid_value"),
        ("/projects", {}, 422, "invalid_request"),
        ("/projects", {"name": "x", "password": "hunter2"}, 422, "invalid_request"),
        ("/projects/none/sites", {"name": "x"}, 404, "not_found"),
        ("/nowhere", {}, 404, "http_error"),
    ],
)
def test_errors_have_one_shape(
    client: TestClient, path: str, body: Any, status: int, code: str
) -> None:
    error = post(client, path, body, status)
    assert error["error"]["code"] == code
    assert "hunter2" not in json.dumps(error)


@pytest.mark.parametrize("text", ['{"name": NaN}', "{", "[" * 100_000, '{"name": "\\ud800"}'])
def test_malformed_json_is_a_client_error(client: TestClient, text: str) -> None:
    response = client.post(
        f"{API}/projects", content=text, headers={"content-type": "application/json"}
    )
    assert 400 <= response.status_code < 500
    assert "error" in response.json()


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1e999"])
def test_non_finite_quantities_are_rejected(client: TestClient, site_id: str, value: str) -> None:
    body = (
        '{"observed_property": "elevation", "classification": "estimated", '
        f'"value": {{"magnitude": {value}, "unit": "m"}}}}'
    )
    response = client.post(
        f"{API}/sites/{site_id}/observations",
        content=body,
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422


def test_request_size_limit(client: TestClient) -> None:
    large = json.dumps({"name": "x" * 300_000}).encode()
    headers = {"content-type": "application/json"}
    declared = client.post(f"{API}/projects", content=large, headers=headers)
    chunked = client.post(f"{API}/projects", content=iter([large]), headers=headers)
    assert (declared.status_code, chunked.status_code) == (413, 413)
    assert declared.json() == chunked.json()


def test_foreign_host_and_origin_are_refused(client: TestClient) -> None:
    assert client.get(f"{API}/health", headers={"host": "evil.example"}).status_code == 400
    response = client.get(f"{API}/health", headers={"origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_page_limits(client: TestClient) -> None:
    assert client.get(f"{API}/projects", params={"limit": 0}).status_code == 422
    assert client.get(f"{API}/projects", params={"limit": 10_000}).status_code == 422
