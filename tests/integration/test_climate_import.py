"""Originals, reports, and repeated imports of climate files. All data is SYNTHETIC."""

import base64
import hashlib
import json
from collections.abc import Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from starlette.testclient import TestClient

from tests.unit.test_climate_files import RH, WIND, T, epw
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.entities import Evidence, Site
from wanger_greensite.domain.errors import InvalidRecordError, InvalidValueError
from wanger_greensite.infrastructure.database import source_files
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app
from wanger_greensite.interfaces.schemas import read_export
from wanger_greensite.reporting.markdown import render_markdown
from wanger_greensite.shared.serialization import to_jsonable

API = "/api/v1"


@pytest.fixture
def client(services: Services) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(), services), base_url="http://localhost") as c:
        yield c


def send(client: TestClient, site: Site, evidence: Evidence, data: bytes, **more: Any) -> Any:
    body = {
        "content_base64": base64.b64encode(data).decode(),
        "file_name": "synthetic.epw",
        "classification": "estimated",
        "evidence_ids": [evidence.id],
        **more,
    }
    return client.post(f"{API}/sites/{site.id}/climate-files/epw", json=body)


def test_the_original_file_is_returned_byte_by_byte(
    client: TestClient, site: Site, evidence: Evidence
) -> None:
    data = epw().replace("Nowhere", "Nirgendwö").encode("latin-1")
    stored = send(client, site, evidence, data).json()
    record = stored["record"]
    assert record["sha256"] == hashlib.sha256(data).hexdigest()
    assert record["rows_read"] == 48 and record["size_bytes"] == len(data)
    assert record["options"][1:] == ["daily_means=True"]
    assert [s["series_id"] for s in record["series"]] == [s["id"] for s in stored["series"]]
    answer = client.get(f"{API}/climate-imports/{record['id']}/file")
    assert answer.content == data
    # A browser saves the file and never shows it as a page.
    assert answer.headers["content-disposition"].startswith("attachment; filename=")
    assert answer.headers["x-content-type-options"] == "nosniff"
    listed = client.get(f"{API}/sites/{site.id}/climate-imports").json()["items"]
    assert listed == [record]


def test_findings_name_what_deserves_a_look(
    client: TestClient, services: Services, site: Site, evidence: Evidence
) -> None:
    text = epw(changes={0: {T: "71", WIND: "80"}, 1: {RH: "999"}})
    findings = send(client, site, evidence, text.encode()).json()["record"]["findings"]
    seen = {(f["code"], (f["series"] or "").split(",")[0]) for f in findings}
    assert seen == {
        ("implausible_values", "Dry bulb temperature"),
        ("missing_samples", "Relative humidity"),
        ("constant_series", "Relative humidity"),
        ("implausible_values", "Wind speed"),
        ("constant_series", "Wind direction"),
    }
    report = services.reports.site_report(site.id)
    markdown = render_markdown(report)
    assert "Imported climate files" in markdown and "WMO guidelines" in markdown
    assert "WMO" in render_markdown(report, "fa")
    # The flag also reaches the results.
    run = services.analysis.run(site.id, method_ids=["climate-summary"])
    assert "implausible_values" in {f.code for r in run.results for f in r.flags}


def test_a_repeated_import_needs_a_decision(
    client: TestClient, services: Services, site: Site, evidence: Evidence
) -> None:
    data = epw().encode()
    assert send(client, site, evidence, data).status_code == 201
    refused = send(client, site, evidence, data)
    assert refused.status_code == 409 and "already has" in refused.json()["error"]["message"]
    assert len(services.climate_files.list_imports(site.id, limit=9, offset=0).items) == 1
    again = send(client, site, evidence, data, allow_repeated=True).json()["record"]
    assert {"repeated_file", "repeated_series"} <= {f["code"] for f in again["findings"]}
    with services.engine.connect() as connection:
        assert connection.scalar(sa.select(sa.func.count()).select_from(source_files)) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"content": epw()},
        {"content_base64": None},
        {"content_base64": "%%%"},
        {"content_base64": base64.b64encode(b"\0" * 50).decode()},
        {"content_base64": base64.b64encode(epw().encode("utf-16")).decode()},
        {"content_base64": ""},
        {"file_name": "../../etc/passwd"},
    ],
)
def test_unusable_files_store_nothing(
    client: TestClient, services: Services, site: Site, evidence: Evidence, body: dict[str, Any]
) -> None:
    assert send(client, site, evidence, epw().encode(), **body).status_code == 422
    assert services.climate_files.list_imports(site.id, limit=9, offset=0).total == 0
    assert services.sites.list_climate_series(site.id, limit=9, offset=0).total == 0


def test_a_damaged_original_is_never_returned(
    client: TestClient, services: Services, site: Site, evidence: Evidence
) -> None:
    record = send(client, site, evidence, epw().encode()).json()["record"]
    with services.engine.begin() as connection:
        document = connection.scalar(sa.select(source_files.c.document))
        assert document is not None
        other = base64.b64encode(b"not zlib").decode()
        changed = {**document, "content": other}
        connection.execute(sa.update(source_files).values(document=changed))
    assert client.get(f"{API}/climate-imports/{record['id']}/file").status_code == 500
    with pytest.raises(InvalidRecordError, match="checksum"):
        services.climate_files.original(record["id"])


def test_export_contains_the_files_and_checks_them(
    client: TestClient, services: Services, site: Site, evidence: Evidence
) -> None:
    data = epw().encode()
    record = send(client, site, evidence, data).json()["record"]
    export = to_jsonable(services.transfer.export_project(site.project_id))
    export = json.loads(json.dumps(export))
    other = build_services(Settings(database_url="sqlite://"))
    damaged = json.loads(json.dumps(export))
    damaged["source_files"][0]["content"] = base64.b64encode(b"x").decode()
    with pytest.raises(InvalidValueError, match="checksum"):
        other.transfer.import_project(read_export(damaged))
    lost = {**export, "source_files": []}
    with pytest.raises(InvalidValueError, match="import record"):
        other.transfer.import_project(read_export(lost))
    other.transfer.import_project(read_export(export))
    assert other.climate_files.original(record["id"])[1] == data
    name = services.projects.get(site.project_id).name
    other.projects.delete(site.project_id, name)
    with other.engine.connect() as connection:
        assert connection.scalar(sa.select(sa.func.count()).select_from(source_files)) == 0
    other.engine.dispose()
