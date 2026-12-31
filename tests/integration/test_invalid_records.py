"""Stored records that break a rule must be reported, never used, and never hidden."""

import json
from typing import Any

import pytest
import sqlalchemy as sa
from starlette.testclient import TestClient

from wanger_greensite.bootstrap import Services
from wanger_greensite.domain.analysis import BlockerCode, Currency, RunStatus
from wanger_greensite.domain.comparison import InputState
from wanger_greensite.domain.entities import Site
from wanger_greensite.domain.errors import InvalidRecordError
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.infrastructure.database import metadata
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app
from wanger_greensite.interfaces.demo import create_demo
from wanger_greensite.reporting.markdown import render_markdown


def damage(services: Services, table: str, changes: dict[str, Any], *, newest: bool = True) -> str:
    """Change the stored JSON directly, as an older version or a fault could have."""
    t = metadata.tables[table]
    order = t.c.sequence.desc() if newest else t.c.sequence
    with services.engine.begin() as connection:
        key, document = connection.execute(sa.select(t.c.id, t.c.document).order_by(order)).first()
        connection.execute(sa.update(t).where(t.c.id == key).values(document=document | changes))
    return str(key)


@pytest.fixture
def site(services: Services) -> Site:
    return services.sites.get(create_demo(services))


# The last three were storable in version 0.1.0 and stopped every report of the site.
@pytest.mark.parametrize(
    ("table", "changes"),
    [
        ("boundaries", {"geometry": {"polygons": []}}),
        ("evidence", {"source_name": ""}),
        ("observations", {"classification": "guessed"}),
        ("assumptions", {"reason": None}),
        ("climate_series", {"values": []}),
        ("scenarios", {"name": " "}),
        ("analysis_runs", {"status": "finished"}),
        ("climate_series", {"start": "9999-12-30T00:00:00Z"}),
        (
            "observations",
            {"uncertainty": {"kind": "standard", "value": {"magnitude": 1, "unit": "K"}}},
        ),
        ("observations", {"value": {"magnitude": 1e308, "unit": "km"}}),
    ],
)
def test_report_names_an_invalid_record_and_leaves_it_out(
    services: Services, site: Site, table: str, changes: dict[str, Any]
) -> None:
    key = damage(services, table, changes)
    report = services.reports.site_report(site.id)
    assert not report.complete
    assert [r.id for r in report.invalid_records] == [key]
    assert report.invalid_records[0].reason
    assert any(key in warning for warning in report.warnings)
    kept = (*report.evidence, *report.observations, *report.assumptions, *report.climate_series)
    kept_ids = {r.id for r in (*kept, *report.scenarios, *report.runs)}
    assert key not in kept_ids
    text = render_markdown(report)
    assert f"{key} is stored but invalid" in text and "## 19." in text
    findings = services.decisions.advise(site.id).findings
    assert any(key in f.basis for f in findings)

    export = services.transfer.export_project(site.project_id)
    (invalid,) = export.invalid_records
    assert invalid.id == key
    assert changes.items() <= invalid.document.items()
    with pytest.raises(InvalidRecordError):
        services.transfer.import_project(export)


def test_invalid_boundary_is_not_replaced_by_other_data(services: Services, site: Site) -> None:
    # Neither the older revision nor the stated location may take its place.
    services.sites.update(site.id, {"location": GeographicPoint(51, 9)}, 1)
    first = services.sites.list_boundaries(site.id, limit=1, offset=0).items[0]
    services.sites.set_boundary(
        site.id, first.geometry, first.crs, first.classification, first.evidence_ids
    )
    key = damage(services, "boundaries", {"revision": "x"})
    run = services.analysis.run(site.id, method_ids=["site-geometry", "solar-position"])
    for execution in run.executions:
        assert execution.status is RunStatus.BLOCKED and not execution.results
        assert execution.blockers[0].code is BlockerCode.INVALID_INPUT
        assert key in execution.blockers[0].explanation
    item = services.decisions.assess(site.id).items[0]
    assert (item.name, item.state) == ("site_boundary", InputState.INVALID)
    old = [h for h in services.analysis.history(site.id) if h.method_id == "site-geometry"]
    assert old[0].currency is Currency.STALE


def test_invalid_climate_series_makes_the_analysis_partial(services: Services, site: Site) -> None:
    good = services.sites.list_climate_series(site.id, limit=1, offset=0).items[0]
    fields = ("name", "variable", "statistic", "unit", "start", "interval_minutes", "values")
    more = ("classification", "evidence_ids", "measurement_location")
    services.sites.register_climate_series(site.id, {n: getattr(good, n) for n in (*fields, *more)})
    bad = damage(services, "climate_series", {"values": [-9999.0]})
    (execution,) = services.analysis.run(site.id, method_ids=["climate-summary"]).executions
    assert execution.status is RunStatus.PARTIAL
    assert {r.subject for r in execution.results} == {good.id}
    assert bad in execution.blockers[0].explanation


def test_api_lists_identify_invalid_records(services: Services, site: Site) -> None:
    key = damage(services, "observations", {"value": None}, newest=False)
    app = create_app(Settings(database_url="sqlite://"), services)
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as client:
        page = client.get(f"/api/v1/sites/{site.id}/observations").json()
        assert page["total"] == 2 and len(page["items"]) == 1
        assert [r["id"] for r in page["invalid_records"]] == [key]
        assert "document" not in page["invalid_records"][0]
        assert client.get(f"/api/v1/sites/{site.id}/report").status_code == 200

        damage(services, "sites", {"time_zone": "Mars/Base"})
        response = client.get(f"/api/v1/sites/{site.id}")
        error = response.json()["error"]
        assert (response.status_code, error["code"]) == (500, "invalid_stored_record")
        assert site.id in error["message"] and "Traceback" not in json.dumps(error)
        sites = client.get(f"/api/v1/projects/{site.project_id}/sites").json()
        assert sites["items"] == [] and sites["invalid_records"][0]["id"] == site.id
