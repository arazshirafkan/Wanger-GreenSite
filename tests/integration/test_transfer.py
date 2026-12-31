"""Export, import, and deletion of whole projects."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.errors import ConflictError, DomainError, NotFoundError
from wanger_greensite.domain.quality import Classification
from wanger_greensite.infrastructure.database import metadata
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.demo import create_demo
from wanger_greensite.interfaces.schemas import read_export
from wanger_greensite.reporting.model import ProjectExport
from wanger_greensite.shared.serialization import from_jsonable, to_jsonable


@pytest.fixture
def document(services: Services) -> dict[str, Any]:
    site_id = create_demo(services)
    site = services.sites.update(site_id, {"location_description": "Synthetic"}, 1)
    fields = {"decision": "Study", "rationale": "Synthetic", "decided_by_role": "client"}
    services.projects.record_decision(site.project_id, fields)
    export = services.transfer.export_project(site.project_id)
    result: dict[str, Any] = json.loads(json.dumps(to_jsonable(export), allow_nan=False))
    return result


@pytest.fixture
def other(tmp_path: Path) -> Iterator[Services]:
    services = build_services(Settings(database_url=f"sqlite:///{tmp_path}/other.db"))
    yield services
    services.engine.dispose()


def load(services: Services, document: dict[str, Any]) -> Any:
    return services.transfer.import_project(from_jsonable(ProjectExport, document))


def test_an_imported_project_equals_the_original(
    services: Services, other: Services, document: dict[str, Any]
) -> None:
    project = load(other, document)
    assert project.imported_at is not None
    again = to_jsonable(other.transfer.export_project(project.id))
    again["project"]["imported_at"] = None
    for name in ("project", "sites", "evidence", "decisions", "changes"):
        assert again[name] == document[name], name
    assert document["contains_synthetic_data"] and again["contains_synthetic_data"]
    site_id = document["sites"][0]["site"]["id"]
    before, after = (s.analysis.history(site_id) for s in (services, other))
    assert before == after
    warnings = other.reports.site_report(site_id).warnings
    assert any("was imported" in w for w in warnings)


def test_an_existing_project_is_never_overwritten(
    services: Services, document: dict[str, Any]
) -> None:
    with pytest.raises(ConflictError):
        load(services, document)


def set_path(*path: str | int, value: Any) -> Callable[[Any], None]:
    def change(document: Any) -> None:
        for step in path[:-1]:
            document = document[step]
        document[path[-1]] = value

    return change


SITE = ("sites", 0)
BOUNDARY = (*SITE, "boundaries", 0)
RESULT = (*SITE, "analysis_runs", 0, "executions", 0, "results", 0)


@pytest.mark.parametrize(
    "change",
    [
        set_path("schema_version", value="1.0"),
        set_path("project", "id", value="../../etc"),
        set_path("evidence", 0, "id", value="x"),
        set_path("evidence", 0, "supersedes_id", value="missing"),
        set_path("decisions", 0, "analysis_run_ids", value=["missing"]),
        set_path(*SITE, "site", "project_id", value="missing"),
        set_path(*SITE, "observations", 0, "id", value="id-1"),
        set_path(*SITE, "observations", 0, "site_id", value="missing"),
        set_path(*SITE, "analysis_runs", 0, "scenario_id", value="missing"),
        set_path("changes", 0, "record_id", value="missing"),
        # A synthetic record may not lose its label on the way.
        set_path(*BOUNDARY, "synthetic", value=False),
        set_path(*SITE, "observations", 0, "synthetic", value=False),
        set_path(*RESULT, "synthetic", value=False),
        set_path(*RESULT, "inputs", 0, "synthetic", value=False),
        set_path(*BOUNDARY, "classification", value="measured"),
        set_path(*RESULT, "classification", value="modelled"),
        set_path(*RESULT, "inputs", 0, "classification", value="measured"),
        set_path(*BOUNDARY, "verification", "measures", "area", "magnitude", value=1.0),
        set_path(
            *BOUNDARY, "verification", "measures", "sensitivity", "perimeter_factor", value=0.0
        ),
        set_path(*BOUNDARY, "geometry", "polygons", value=[]),
    ],
)
def test_an_inconsistent_export_is_refused_completely(
    other: Services, document: dict[str, Any], change: Callable[[Any], None]
) -> None:
    change(document)
    with pytest.raises((DomainError, ValueError)):
        load(other, document)
    with other.engine.connect() as connection:
        for table in metadata.sorted_tables:
            assert connection.scalar(sa.select(sa.func.count()).select_from(table)) == 0


def test_an_export_of_version_1_0_0_rc1_is_upgraded(services: Services) -> None:
    path = Path(__file__).parents[1] / "data/v1_0_0_rc1_export.json"
    project = services.transfer.import_project(read_export(json.loads(path.read_text())["export"]))
    (site,) = services.sites.list_sites(project.id, limit=10, offset=0).items
    boundary = services.sites.list_boundaries(site.id, limit=1, offset=0).items[0]
    # What an old synthetic record stood for was never stored, so it is not guessed.
    assert boundary.synthetic and boundary.classification is Classification.UNKNOWN
    results = [
        r
        for run in services.analysis.list_runs(site.id, limit=99, offset=0).items
        for r in run.results
    ]
    assert results and all(r.synthetic for r in results)
    assert {r.classification for r in results} == {Classification.ESTIMATED}
    changes = services.transfer.export_project(project.id).changes
    assert any("location_synthetic" in c.fields for c in changes)
    broken = {"schema_version": "2.0", "sites": [{}]}
    with pytest.raises(ValueError, match="structure"):
        read_export(broken)


def test_deletion_removes_every_record_of_one_project(url: str) -> None:
    services = build_services(Settings(database_url=url))
    keep, remove = (services.sites.get(create_demo(services)) for _ in range(2))
    services.sites.update(remove.id, {"name": "Changed"}, 1)
    services.sites.update(keep.id, {"name": "Changed"}, 1)
    before = services.transfer.export_project(keep.project_id)
    with pytest.raises(ConflictError):
        services.projects.delete(remove.project_id, "wrong")
    assert services.sites.get(remove.id)
    services.projects.delete(remove.project_id, "Synthetic demo project")
    with pytest.raises(NotFoundError):
        services.projects.get(remove.project_id)
    after = services.transfer.export_project(keep.project_id)
    assert (after.sites, after.evidence, after.changes) == (
        before.sites,
        before.evidence,
        before.changes,
    )
    with services.engine.connect() as connection:
        for table in metadata.sorted_tables:
            for document in connection.execute(sa.select(table.c.document)).scalars():
                assert remove.id not in str(document) and remove.project_id not in str(document)
    services.engine.dispose()


def test_deleted_text_does_not_stay_in_the_database_files(tmp_path: Path) -> None:
    services = build_services(Settings(database_url=f"sqlite:///{tmp_path}/a.db"))
    marker = "SYNTHETIC-MARKER-7f3a"
    project = services.projects.create({"name": "x", "description": marker})
    files = [*tmp_path.iterdir()]
    assert any(marker.encode() in f.read_bytes() for f in files)
    services.projects.delete(project.id, "x")
    assert not any(marker.encode() in f.read_bytes() for f in tmp_path.iterdir())
    services.engine.dispose()
