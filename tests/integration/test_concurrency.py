"""Simultaneous and conflicting updates. Runs on SQLite and, opt-in, PostgreSQL."""

from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from tests.conftest import UTM32, rectangle
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.entities import EvidenceType, Project, RecordChange
from wanger_greensite.domain.errors import (
    InvalidValueError,
    NotFoundError,
    VersionConflictError,
)
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.domain.quality import Classification, ReviewStatus
from wanger_greensite.infrastructure.database import SqlUnitOfWork
from wanger_greensite.infrastructure.settings import Settings


@pytest.fixture
def stored(url: str) -> Iterator[Services]:
    services = build_services(Settings(database_url=url))
    yield services
    services.engine.dispose()


@pytest.fixture
def record(stored: Services) -> Project:
    return stored.projects.create({"name": "Synthetic"})


def history(services: Services, record_id: str) -> tuple[RecordChange, ...]:
    with SqlUnitOfWork(services.engine) as uow:
        return uow.changes.scan(record_id)[0]


def test_updates_of_different_fields_are_merged(stored: Services, record: Project) -> None:
    stored.projects.update(record.id, {"region": "North"}, 1)
    merged = stored.projects.update(record.id, {"intended_use": "Homes"}, 1)
    assert (merged.region, merged.intended_use, merged.version) == ("North", "Homes", 3)


def test_update_of_a_changed_field_conflicts_and_can_be_retried(
    stored: Services, record: Project
) -> None:
    stored.projects.update(record.id, {"region": "North"}, 1)
    with pytest.raises(VersionConflictError, match="region"):
        stored.projects.update(record.id, {"region": "South", "intended_use": "Homes"}, 1)
    current = stored.projects.get(record.id)
    assert (current.region, current.intended_use, current.version) == ("North", None, 2)
    retried = stored.projects.update(record.id, {"region": "South"}, current.version)
    assert (retried.region, retried.version) == ("South", 3)
    assert [(c.version, c.fields, c.previous_values) for c in history(stored, record.id)] == [
        (2, ("region",), {"region": None}),
        (3, ("region",), {"region": "North"}),
    ]


def test_an_unchanged_value_is_not_an_update(stored: Services, record: Project) -> None:
    stored.projects.update(record.id, {"region": "North"}, 1)
    assert stored.projects.update(record.id, {"region": "North"}, 1).version == 2


@pytest.mark.parametrize("version", [0, 2])
def test_an_impossible_version_is_refused(stored: Services, record: Project, version: int) -> None:
    with pytest.raises(InvalidValueError):
        stored.projects.update(record.id, {"region": "North"}, version)


def test_simultaneous_updates_of_one_field_have_one_winner(
    stored: Services, record: Project
) -> None:
    for i in range(10):
        barrier = Barrier(4)
        version = stored.projects.get(record.id).version

        def write(value: str, version: int = version, barrier: Barrier = barrier) -> str:
            barrier.wait()
            try:
                stored.projects.update(record.id, {"region": value}, version)
            except VersionConflictError:
                return "conflict"
            return value

        with ThreadPoolExecutor(4) as pool:
            outcomes = list(pool.map(write, [f"{i}-{n}" for n in range(4)]))
        assert Counter(outcomes)["conflict"] == 3
        assert stored.projects.get(record.id).region in outcomes


def test_simultaneous_boundaries_get_one_revision_each(stored: Services, record: Project) -> None:
    site = stored.sites.register(record.id, {"name": "Synthetic"})

    def add(width: int) -> int:
        shape = rectangle(500_000, 5_700_000, width, 50)
        return stored.sites.set_boundary(site.id, shape, UTM32, Classification.UNKNOWN, ()).revision

    with ThreadPoolExecutor(8) as pool:
        revisions = list(pool.map(add, range(20, 40)))
    assert sorted(revisions) == list(range(1, 21))


def test_a_refused_update_writes_nothing(stored: Services, record: Project) -> None:
    site = stored.sites.register(record.id, {"name": "Synthetic"})
    changes = {"location": GeographicPoint(51, 9), "location_evidence_ids": ("missing",)}
    with pytest.raises(NotFoundError):
        stored.sites.update(site.id, changes, 1)
    assert stored.sites.get(site.id) == site
    assert history(stored, site.id) == ()


def test_reviews_of_an_assumption_can_conflict(stored: Services, record: Project) -> None:
    site = stored.sites.register(record.id, {"name": "Synthetic"})
    fields = {"description": "Level", "reason": "No survey", "origin": "architect"}
    assumption = stored.sites.register_assumption(site.id, fields)
    stored.sites.review_assumption(assumption.id, ReviewStatus.ACCEPTED, None, 1)
    with pytest.raises(VersionConflictError):
        stored.sites.review_assumption(assumption.id, ReviewStatus.REJECTED, None, 1)


def test_a_reader_sees_one_state(stored: Services, record: Project) -> None:
    with SqlUnitOfWork(stored.engine) as uow:
        before = uow.projects.get(record.id)
        stored.projects.update(record.id, {"region": "North"}, 1)
        assert uow.projects.get(record.id) == before
    assert stored.projects.get(record.id).region == "North"


def test_a_new_location_drops_the_source_of_the_old_one(stored: Services, record: Project) -> None:
    evidence = stored.projects.register_evidence(
        record.id,
        {"source_name": "Synthetic", "evidence_type": EvidenceType.SURVEY, "synthetic": True},
    )
    place = {
        "location": GeographicPoint(51, 9),
        "location_classification": Classification.SYNTHETIC,
        "location_evidence_ids": (evidence.id,),
    }
    site = stored.sites.register(record.id, {"name": "Synthetic", **place})
    moved = stored.sites.update(site.id, {"location": GeographicPoint(52, 9)}, 1)
    assert moved.location_classification is Classification.UNKNOWN
    assert moved.location_evidence_ids == ()
    with pytest.raises(InvalidValueError):
        stored.sites.register(
            record.id, {"name": "x", **place, "location_classification": Classification.MEASURED}
        )
