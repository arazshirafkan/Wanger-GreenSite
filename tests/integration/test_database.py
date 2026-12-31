import json
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from wanger_greensite.bootstrap import build_services
from wanger_greensite.domain.analysis import Currency, RunStatus
from wanger_greensite.domain.errors import ConflictError, NotFoundError
from wanger_greensite.domain.quantities import UncertaintyNotPropagated
from wanger_greensite.infrastructure.database import (
    SqlUnitOfWork,
    analysis_runs,
    create_engine,
    is_ready,
    metadata,
    migrate,
    migration_config,
)
from wanger_greensite.infrastructure.settings import Settings, load_settings
from wanger_greensite.interfaces.demo import create_demo


def test_migrations_match_the_models_and_can_be_repeated(url: str) -> None:
    engine = create_engine(url)
    migrate(engine)
    migrate(engine)
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), metadata) == []
    engine.dispose()


def test_records_survive_a_restart(url: str) -> None:
    first = build_services(Settings(database_url=url))
    site_id = create_demo(first)
    before = first.transfer.export_project(first.sites.get(site_id).project_id)
    first.engine.dispose()
    second = build_services(Settings(database_url=url))
    after = second.transfer.export_project(second.sites.get(site_id).project_id)
    assert (before.sites, before.evidence, before.project) == (
        after.sites,
        after.evidence,
        after.project,
    )
    second.engine.dispose()


def test_rollback_and_integrity(url: str) -> None:
    services = build_services(Settings(database_url=url))
    project = services.projects.create({"name": "Synthetic"})
    with SqlUnitOfWork(services.engine, write=True) as uow, pytest.raises(ConflictError):
        uow.projects.add(project)
    site = services.sites.register(project.id, {"name": "Synthetic"})
    with (
        pytest.raises(NotFoundError),
        SqlUnitOfWork(services.engine, write=True) as uow,
    ):
        uow.projects.replace(replace(project, name="Not committed"))
        uow.projects.get("missing")
    with (
        services.engine.connect() as connection,
        pytest.raises(sa.exc.IntegrityError),
    ):
        connection.execute(
            sa.text(
                "INSERT INTO sites (id, parent_id, document) VALUES ('x', 'no-such-project', '{}')"
            )
        )
    with SqlUnitOfWork(services.engine, write=True) as uow:
        uow.projects.replace(replace(project, name="Not committed either"))
    assert services.projects.get(project.id) == project
    assert services.sites.get(site.id) == site
    services.engine.dispose()


def test_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GREENSITE_DATABASE_URL", "postgresql://user:hunter2@db/x")
    monkeypatch.setenv("GREENSITE_CORS_ORIGINS", "http://localhost:3000, ")
    settings = load_settings()
    assert settings.cors_origins == ("http://localhost:3000",)
    assert "hunter2" not in repr(settings)
    monkeypatch.setenv("GREENSITE_CORS_ORIGINS", "*")
    with pytest.raises(ValueError, match="exact origins"):
        load_settings()


def test_database_of_version_0_1_0_is_upgraded(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript((Path(__file__).parents[1] / "data/v0_1_0_demo.sql").read_text())
    old.close()
    services = build_services(Settings(database_url=f"sqlite:///{path}"))
    page = services.projects.list_projects(limit=10, offset=0)
    (project,) = page.items
    (site,) = services.sites.list_sites(project.id, limit=10, offset=0).items
    report = services.reports.site_report(site.id)
    assert page.invalid_records == () and report.complete
    assert project.version == site.version == 1
    states = {(h.method_id, h.scenario_id): h for h in report.analysis_history}
    assert states[("boundary-orientation", None)].status is RunStatus.SUCCEEDED
    assert states[("boundary-orientation", None)].currency is Currency.CURRENT
    # The method changed, so its old results are kept but no longer current.
    assert states[("site-geometry", None)].currency is Currency.STALE
    assert states[("solar-day", None)].currency is Currency.STALE
    assert len({h.execution_id for h in report.analysis_history}) == len(report.analysis_history)
    services.sites.update(site.id, {"time_zone": "Europe/Berlin"}, 1)
    old_boundary = services.analysis.run(site.id, method_ids=["site-geometry"]).results[0]
    # The stored boundary has no sensitivity, and states no uncertainty either.
    assert isinstance(old_boundary.uncertainty, UncertaintyNotPropagated)
    services.engine.dispose()


def test_database_of_version_1_0_0_rc1_is_upgraded_and_restored(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    script = (Path(__file__).parents[1] / "data/v1_0_0_rc1_demo.sql").read_text()

    def documents() -> dict[str, list[Any]]:
        with sqlite3.connect(path) as db:
            tables = ("sites", "boundaries", "observations", "climate_series", "analysis_runs")
            return {
                t: [json.loads(d) for (d,) in db.execute(f"SELECT document FROM {t}")]  # noqa: S608
                for t in (*tables, "record_changes")
            }

    with sqlite3.connect(path) as old:
        old.executescript(script)
        # A record that is already damaged must not stop the upgrade.
        old.execute("UPDATE observations SET document = '[]' WHERE sequence = 1")
    before = documents()
    services = build_services(Settings(database_url=f"sqlite:///{path}"))
    (project,) = services.projects.list_projects(limit=10, offset=0).items
    (site,) = services.sites.list_sites(project.id, limit=10, offset=0).items
    assert services.reports.site_report(site.id).contains_synthetic_data
    history = services.analysis.history(site.id)
    # Only the method that has a new version needs another run.
    stale = {h.method_id for h in history if h.currency is not Currency.CURRENT}
    assert history and stale == {"climate-summary"}
    assert "synthetic" not in {s["classification"] for s in documents()["boundaries"]}
    with services.engine.begin() as connection:
        config = migration_config()
        config.attributes["connection"] = connection
        command.downgrade(config, "0002")
    services.engine.dispose()
    assert documents() == before


def test_downgrade_restores_the_first_schema(url: str) -> None:
    services = build_services(Settings(database_url=url))
    create_demo(services)
    with services.engine.begin() as connection:
        config = migration_config()
        config.attributes["connection"] = connection
        command.downgrade(config, "0001")
        documents = connection.execute(sa.select(analysis_runs.c.document)).scalars().all()
        assert documents and "succeeded" not in str(documents)
        assert "record_changes" not in sa.inspect(connection).get_table_names()
    assert not is_ready(services.engine)
    migrate(services.engine)
    assert is_ready(services.engine)
    services.engine.dispose()
