import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from wanger_greensite.bootstrap import build_services
from wanger_greensite.domain.errors import ConflictError, NotFoundError
from wanger_greensite.infrastructure.database import (
    SqlUnitOfWork,
    create_engine,
    metadata,
    migrate,
)
from wanger_greensite.infrastructure.settings import Settings, load_settings
from wanger_greensite.interfaces.demo import create_demo

POSTGRES_URL = os.environ.get("GREENSITE_TEST_POSTGRES_URL")


@pytest.fixture(
    params=[
        "sqlite",
        pytest.param(
            "postgresql",
            marks=pytest.mark.skipif(
                POSTGRES_URL is None, reason="opt-in: set GREENSITE_TEST_POSTGRES_URL"
            ),
        ),
    ]
)
def url(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[str]:
    if request.param == "sqlite":
        yield f"sqlite:///{tmp_path}/nested/test.db"
        return
    assert POSTGRES_URL is not None
    yield POSTGRES_URL
    engine = create_engine(POSTGRES_URL)
    with engine.begin() as connection:
        metadata.drop_all(connection)
        connection.execute(sa.text("DROP TABLE IF EXISTS alembic_version"))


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
    before = first.reports.project_export(first.sites.get(site_id).project_id)
    first.engine.dispose()
    second = build_services(Settings(database_url=url))
    after = second.reports.project_export(second.sites.get(site_id).project_id)
    assert (before.sites, before.evidence, before.project) == (
        after.sites,
        after.evidence,
        after.project,
    )
    second.engine.dispose()


def test_rollback_and_integrity(url: str) -> None:
    services = build_services(Settings(database_url=url))
    project = services.projects.create({"name": "Synthetic"})
    with SqlUnitOfWork(services.engine) as uow, pytest.raises(ConflictError):
        uow.projects.add(project)
    with SqlUnitOfWork(services.engine) as uow:
        site = services.sites.register(project.id, {"name": "Synthetic"})
        with pytest.raises(NotFoundError):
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
    with SqlUnitOfWork(services.engine) as uow:
        uow.projects.replace(project)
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
