import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from starlette.testclient import TestClient

from tests.unit.test_climate_files import epw
from wanger_greensite.bootstrap import Services
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces import web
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
    provenance = {
        "classification": "estimated",
        "synthetic": True,
        "evidence_ids": [evidence["id"]],
    }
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
        client,
        f"/assumptions/{assumption['id']}/review",
        {"status": "accepted", "expected_version": 1},
        status=200,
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
        assert response.status_code == 200 and len(response.json()["items"]) == 1, path


def test_health_methods_and_openapi(client: TestClient) -> None:
    assert client.get(f"{API}/health").json()["status"] == "ok"
    assert len(client.get(f"{API}/analysis-methods").json()) == 13
    assert f"{API}/sites/{{site_id}}/analyses" in client.get("/openapi.json").json()["paths"]


def test_updates_change_only_supplied_fields(
    client: TestClient, project_id: str, site_id: str
) -> None:
    project = client.patch(
        f"{API}/projects/{project_id}", json={"region": "North", "expected_version": 1}
    ).json()
    assert (project["name"], project["country"], project["region"]) == ("Synthetic", "DE", "North")
    site = client.patch(
        f"{API}/sites/{site_id}",
        json={"location": {"latitude": 51, "longitude": 9}, "expected_version": 1},
    ).json()
    assert site["time_zone"] == "Europe/Berlin"
    response = client.patch(f"{API}/projects/{project_id}", json={"id": "x", "expected_version": 1})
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


def test_conflicting_update_is_a_409(client: TestClient, project_id: str) -> None:
    url = f"{API}/projects/{project_id}"
    assert client.patch(url, json={"region": "North"}).status_code == 422  # no version
    first = client.patch(url, json={"region": "North", "expected_version": 1})
    assert first.json()["version"] == 2
    merged = client.patch(url, json={"intended_use": "Homes", "expected_version": 1})
    assert (merged.status_code, merged.json()["region"]) == (200, "North")
    conflict = client.patch(url, json={"region": "South", "expected_version": 1})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "version_conflict"
    assert "region" in conflict.json()["error"]["message"]


def test_readiness_follows_the_schema(client: TestClient, services: Services) -> None:
    assert client.get(f"{API}/ready").json() == {"ready": True}
    with services.engine.begin() as connection:
        connection.execute(sa.text("UPDATE alembic_version SET version_num = '0001'"))
    response = client.get(f"{API}/ready")
    assert (response.status_code, response.json()) == (503, {"ready": False})
    assert client.get(f"{API}/health").status_code == 200


def test_deletion_needs_the_project_name(client: TestClient, project_id: str) -> None:
    url = f"{API}/projects/{project_id}"
    assert client.delete(url).status_code == 422
    refused = client.delete(url, params={"confirm_name": "x"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "confirmation_mismatch")
    assert client.delete(url, params={"confirm_name": "Synthetic"}).status_code == 204
    assert client.get(url).status_code == 404
    assert client.delete(url, params={"confirm_name": "Synthetic"}).status_code == 404


def test_export_can_be_imported_over_http(client: TestClient, project_id: str) -> None:
    url = f"{API}/projects/{project_id}"
    document = client.get(f"{url}/export").json()
    assert client.post(f"{API}/projects/import", json=document).status_code == 409
    client.delete(url, params={"confirm_name": "Synthetic"})
    imported = client.post(f"{API}/projects/import", json=document)
    assert (imported.status_code, imported.json()["id"]) == (201, project_id)
    assert client.post(f"{API}/projects/import", json={}).status_code == 422
    client.delete(url, params={"confirm_name": "Synthetic"})
    document["project"]["country"] = "Germany"
    assert client.post(f"{API}/projects/import", json=document).status_code == 422


@pytest.mark.parametrize("identifier", ["%00", "a%20b", "..%2f..%2fetc", "x" * 65])
def test_malformed_identifiers_are_client_errors(client: TestClient, identifier: str) -> None:
    assert client.get(f"{API}/projects/{identifier}").status_code in (404, 422)


def test_null_characters_are_refused(client: TestClient, project_id: str) -> None:
    assert client.post(f"{API}/projects", json={"name": "a\0b"}).status_code == 422
    body = {"source_name": "x", "evidence_type": "other", "synthetic": True}
    response = client.post(
        f"{API}/projects/{project_id}/evidence", json={**body, "supersedes_id": "\0"}
    )
    assert response.status_code == 422


def test_documentation_page_is_opt_in(client: TestClient, services: Services) -> None:
    # The page loads scripts from a public server.
    assert client.get("/docs").status_code == 404
    app = create_app(Settings(database_url="sqlite://", api_docs=True), services)
    with TestClient(app, base_url="http://localhost") as with_docs:
        assert with_docs.get("/docs").status_code == 200


def test_list_reports_the_total(client: TestClient) -> None:
    for name in "abc":
        post(client, "/projects", {"name": name})
    page = client.get(f"{API}/projects", params={"limit": 2, "offset": 2}).json()
    assert [p["name"] for p in page["items"]] == ["c"]
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 2)


def test_published_contract_is_up_to_date(client: TestClient) -> None:
    """A change of the public API must be visible in review."""
    published = json.loads((Path(__file__).parents[2] / "docs/openapi.json").read_text())
    assert client.get("/openapi.json").json() == published, "Run scripts/write_openapi.py"


def test_web_interface_is_served_with_a_strict_policy(client: TestClient) -> None:
    page = client.get("/")
    assert page.url.path == "/app/"
    policy = page.headers["content-security-policy"]
    assert "default-src 'none'" in policy and "unsafe" not in policy and "http" not in policy
    folder = Path(web.__file__).parent
    for file in folder.iterdir():
        if file.suffix not in web.TYPES:
            continue
        response = client.get(f"/app/{file.name}")
        assert response.content == file.read_bytes()
        assert response.headers["content-type"].startswith(web.TYPES[file.suffix])
        text = file.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
        # Nothing from other servers, and no way to turn text into markup.
        for banned in ("http://", "https://", "innerHTML", "insertAdjacentHTML", "document.write"):
            assert banned not in text, (file.name, banned)
    for name in ("__init__.py", "missing.js", "../api.py", "%2e%2e/api.py", "..%2fapi.py"):
        assert client.get(f"/app/{name}").status_code == 404, name


def test_only_the_own_page_may_change_records(services: Services) -> None:
    app = create_app(Settings(cors_origins=("http://localhost:3000",)), services)
    with TestClient(app, base_url="http://localhost") as client:
        for origin, status in (
            ("https://example.org", 403),
            ("null", 403),
            ("http://localhost:9999", 403),
            ("http://localhost", 201),
            ("http://localhost:3000", 201),
        ):
            answer = client.post("/api/v1/projects/demo", headers={"Origin": origin})
            assert answer.status_code == status, origin
        assert client.get("/api/v1/projects").json()["total"] == 2


def test_demo_project_is_synthetic(client: TestClient) -> None:
    site = post(client, "/projects/demo", None)
    report = client.get(f"/api/v1/sites/{site['id']}/report").json()
    assert report["contains_synthetic_data"] is True


def test_weather_file_gives_degree_days(client: TestClient, project_id: str, site_id: str) -> None:
    source = {"source_name": "Synthetic", "evidence_type": "dataset", "synthetic": True}
    evidence = post(client, f"/projects/{project_id}/evidence", source)["id"]
    body = {
        "content": epw(),
        "classification": "estimated",
        "synthetic": True,
        "evidence_ids": [evidence],
    }
    stored = post(client, f"/sites/{site_id}/climate-files/epw", body)["series"]
    assert [s["interval_minutes"] for s in stored] == [60, 1440, 60, 60, 60, 60]
    assert "SHA-256" in stored[0]["transformations"][0]["description"]
    base = {"magnitude": 18, "unit": "degC"}
    request = {"method_ids": ["climate-summary"], "heating_base": base}
    run = post(client, f"/sites/{site_id}/analyses", request)
    values = {
        r["value"]["magnitude"]
        for r in run["executions"][0]["results"]
        if r["indicator"] == "heating_degree_days" and "magnitude" in r["value"]
    }
    # Daily means are 11.5 and 35.5 degC: 18 - 11.5 and nothing.
    assert values == {6.5}

    # One series that is not valid keeps the whole file out.
    bad = body | {"content": epw(changes={0: {8: "105"}})}
    answer = post(client, f"/sites/{site_id}/climate-files/epw", bad, 422)
    assert "humidity" in answer["error"]["message"]
    typical = body | {"content": epw(source="TMY3"), "classification": "measured"}
    answer = post(client, f"/sites/{site_id}/climate-files/epw", typical, 422)
    assert "typical year" in answer["error"]["message"]
    assert client.get(f"/api/v1/sites/{site_id}/climate-series").json()["total"] == 6

    table = {
        "content": "time;T\n2026-01-01 00:00;1,5\n2026-01-03 00:00;2",
        "time_column": "time",
        "value_column": "T",
        "utc_offset": "-03:30",
        "name": "Synthetic table",
        "variable": "air_temperature",
        "statistic": "mean",
        "unit": "degC",
        "measurement_location": "Nowhere",
        "classification": "estimated",
        "synthetic": True,
        "evidence_ids": [evidence],
    }
    (series,) = post(client, f"/sites/{site_id}/climate-files/csv", table)["series"]
    assert (series["start"], series["values"]) == ("2026-01-01T00:00:00-03:30", [1.5, 2])


def test_sun_paths(client: TestClient, project_id: str) -> None:
    def paths(latitude: float, zone: str = "Europe/Berlin", year: int = 2026) -> Any:
        place = {"latitude": latitude, "longitude": 9.0}
        body = {"name": "Synthetic", "location": place, "time_zone": zone}
        site = post(client, f"/projects/{project_id}/sites", body)["id"]
        return client.get(f"/api/v1/sites/{site}/sun-paths", params={"year": year}).json()

    march, june, december = paths(51.45)["days"]
    assert [d["day"] for d in (march, june, december)] == ["2026-03-21", "2026-06-21", "2026-12-21"]
    # Highest altitude is 90 - latitude + declination (23.44 degrees at the solstice).
    for day, declination in ((june, 23.44), (december, -23.44)):
        top = max(day["points"], key=lambda p: p["altitude"])
        assert top["altitude"] == pytest.approx(90 - 51.45 + declination, abs=0.1)
        assert top["azimuth"] == pytest.approx(180, abs=3)
    # Close to the equinox the sun rises almost in the east and sets almost in the west.
    assert march["points"][0]["azimuth"] == pytest.approx(90, abs=3)
    assert march["points"][-1]["azimuth"] == pytest.approx(270, abs=3)
    # 21 June 2026 is in summer time.
    assert june["points"][0]["time"].endswith("+02:00")
    north = paths(75)["days"]
    assert len(north[1]["points"]) == 145 and north[2]["points"] == []

    empty = post(client, f"/projects/{project_id}/sites", {"name": "Synthetic"})["id"]
    answer = client.get(f"/api/v1/sites/{empty}/sun-paths", params={"year": 2026})
    assert answer.status_code == 422
    assert answer.json()["error"]["code"] == "missing_location"


def test_report_language(client: TestClient, site_id: str) -> None:
    def text(language: str, status: int = 200) -> str:
        query = {"format": "markdown", "language": language}
        answer = client.get(f"/api/v1/sites/{site_id}/report", params=query)
        assert answer.status_code == status
        return answer.text

    assert "# Site feasibility report" in text("en")
    assert "# گزارش امکان‌سنجی زمین" in text("fa")
    text("de", 422)
