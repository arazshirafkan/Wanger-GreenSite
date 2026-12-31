"""Attacks on the parts that read untrusted input. All data is synthetic."""

import base64
import copy
import json
import logging
import tracemalloc
import zlib
from collections.abc import Iterator
from typing import Any

import pytest
from starlette.testclient import TestClient

from tests.unit.test_climate_files import epw
from wanger_greensite.bootstrap import Services
from wanger_greensite.domain.entities import Evidence, Site
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app

API = "/api/v1"


@pytest.fixture
def client(services: Services) -> Iterator[TestClient]:
    app = create_app(Settings(database_url="sqlite://"), services)
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as c:
        yield c


def import_file(client: TestClient, site: Site, evidence: Evidence, **changes: Any) -> Any:
    body = {
        "content": epw(),
        "classification": "estimated",
        "evidence_ids": [evidence.id],
        **changes,
    }
    return client.post(f"{API}/sites/{site.id}/climate-files/epw", json=body)


@pytest.fixture
def export(client: TestClient, site: Site, evidence: Evidence) -> dict[str, Any]:
    """An export with one climate file, ready to be damaged and imported again."""
    assert import_file(client, site, evidence).status_code == 201
    document: dict[str, Any] = client.get(f"{API}/projects/{site.project_id}/export").json()
    name = document["project"]["name"]
    deleted = client.delete(f"{API}/projects/{site.project_id}", params={"confirm_name": name})
    assert deleted.status_code in (200, 204), deleted.text
    return document


@pytest.mark.parametrize(
    "digest", ["x\r\nSet-Cookie: a=b", '"; filename="run.exe', "../../etc/passwd", "é"]
)
def test_an_import_cannot_choose_response_headers(
    client: TestClient, export: dict[str, Any], digest: str
) -> None:
    export["sites"][0]["climate_imports"][0]["sha256"] = digest
    answer = client.post(f"{API}/projects/import", json=export)
    assert 400 <= answer.status_code < 500, answer.text
    assert client.get(f"{API}/projects").json()["total"] == 0


def test_a_compressed_bomb_is_not_unpacked(client: TestClient, export: dict[str, Any]) -> None:
    """RA06: this answered with HTTP 500.

    300 MB of zeros need about 300 kB. Only the stated size may be unpacked.
    """
    bomb = base64.b64encode(zlib.compress(bytes(300_000_000), 9)).decode()
    export["source_files"][0]["content"] = bomb
    tracemalloc.start()
    answer = client.post(f"{API}/projects/import", json=export)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert 400 <= answer.status_code < 500
    assert peak < 60_000_000


def test_a_file_cannot_claim_a_size_above_the_limit(
    client: TestClient, export: dict[str, Any]
) -> None:
    export["source_files"][0]["size_bytes"] = 10**12
    assert 400 <= client.post(f"{API}/projects/import", json=export).status_code < 500


@pytest.mark.parametrize(
    "name", ["../../evil.epw", "a/b.epw", "a\\b.epw", "a\r\nb.epw", "\x00.epw", "x" * 300]
)
def test_file_names_cannot_hold_paths(
    client: TestClient, site: Site, evidence: Evidence, name: str
) -> None:
    assert import_file(client, site, evidence, file_name=name).status_code == 422


@pytest.mark.parametrize(
    "path", ["../project", "a' OR '1'='1", "a;DROP TABLE projects", "%2e%2e%2fetc%2fpasswd", "*"]
)
def test_identifiers_are_not_paths_or_sql(client: TestClient, path: str) -> None:
    assert client.get(f"{API}/projects/{path}").status_code in (404, 422)
    assert client.get(f"{API}/projects").status_code == 200


def test_text_that_looks_like_sql_stays_text(client: TestClient) -> None:
    name = "Robert'); DROP TABLE projects;--"
    made = client.post(f"{API}/projects", json={"name": name}).json()
    assert client.get(f"{API}/projects/{made['id']}").json()["name"] == name


@pytest.mark.parametrize("path", ["/app/../api.py", "/app/%2e%2e/api.py", "/app/..%2fweb.py"])
def test_static_files_stay_in_their_folder(client: TestClient, path: str) -> None:
    answer = client.get(path)
    assert answer.status_code == 404 and "import" not in answer.text


def test_a_url_in_a_source_is_never_opened(
    client: TestClient, site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise AssertionError("GreenSite opened a connection")

    monkeypatch.setattr("socket.create_connection", refuse)
    monkeypatch.setattr("socket.getaddrinfo", refuse)
    body = {
        "source_name": "Synthetic",
        "evidence_type": "dataset",
        "reference": "http://169.254.169.254/latest/meta-data/",
        "synthetic": True,
    }
    assert client.post(f"{API}/projects/{site.project_id}/evidence", json=body).status_code == 201
    assert client.get(f"{API}/sites/{site.id}/report").status_code == 200


def test_unexpected_errors_reveal_nothing(
    client: TestClient,
    services: Services,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken(*_: Any, **__: Any) -> None:
        raise RuntimeError("/home/person/secret.db")

    monkeypatch.setattr(type(services.projects), "list_projects", broken)
    with caplog.at_level(logging.ERROR):
        answer = client.get(f"{API}/projects")
    assert answer.status_code == 500
    assert "secret" not in answer.text and "Traceback" not in answer.text
    assert "RuntimeError" in caplog.text


def test_repeated_keys_and_extra_fields_do_not_reach_records(client: TestClient) -> None:
    text = '{"name": "Synthetic", "id": "chosen", "version": 9}'
    headers = {"content-type": "application/json"}
    assert client.post(f"{API}/projects", content=text, headers=headers).status_code == 422


def test_an_import_cannot_add_records_to_another_project(
    client: TestClient, export: dict[str, Any]
) -> None:
    changed = copy.deepcopy(export)
    changed["sites"][0]["site"]["project_id"] = "another"
    answer = client.post(f"{API}/projects/import", json=changed)
    assert 400 <= answer.status_code < 500
    assert "another" not in json.dumps(client.get(f"{API}/projects").json())
