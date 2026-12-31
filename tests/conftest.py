"""Shared fixtures. All data in this test suite is SYNTHETIC."""

import itertools
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest

from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.entities import Evidence, EvidenceType, Project, Site
from wanger_greensite.domain.geometry import BoundaryGeometry, CoordinateReference
from wanger_greensite.infrastructure.settings import Settings

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)
UTM32 = CoordinateReference("EPSG", "25832")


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
