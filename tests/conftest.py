"""Shared fixtures. All data in this test suite is SYNTHETIC."""

import itertools
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import hypothesis
import pytest
import sqlalchemy as sa

from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.entities import Evidence, EvidenceType, Project, Site
from wanger_greensite.domain.geometry import BoundaryGeometry, CoordinateReference
from wanger_greensite.infrastructure.database import create_engine, metadata
from wanger_greensite.infrastructure.settings import Settings

# The same generated input on every run and machine, and no limit on the time of one example.
hypothesis.settings.register_profile("greensite", derandomize=True, deadline=None)
hypothesis.settings.load_profile("greensite")

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)
UTM32 = CoordinateReference("EPSG", "25832")

POSTGRES_URL = os.environ.get("GREENSITE_TEST_POSTGRES_URL")


def rectangle(x: float, y: float, width: float, height: float) -> BoundaryGeometry:
    ring = ((x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y))
    return BoundaryGeometry(((ring,),))


@pytest.fixture
def services() -> Iterator[Services]:
    counter = itertools.count(1)
    built = build_services(
        Settings(database_url="sqlite://"), clock=lambda: NOW, new_id=lambda: f"id-{next(counter)}"
    )
    yield built
    built.engine.dispose()


@pytest.fixture
def project(services: Services) -> Project:
    return services.projects.create({"name": "Synthetic project"})


@pytest.fixture
def site(services: Services, project: Project) -> Site:
    return services.sites.register(project.id, {"name": "Synthetic site", "time_zone": "UTC"})


@pytest.fixture
def evidence(services: Services, project: Project) -> Evidence:
    fields: dict[str, Any] = {
        "source_name": "Synthetic source",
        "evidence_type": EvidenceType.DATASET,
        "synthetic": True,
    }
    return services.projects.register_evidence(project.id, fields)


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
