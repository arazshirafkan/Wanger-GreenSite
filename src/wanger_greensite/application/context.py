"""Dependencies and reference checks shared by use cases."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from importlib.metadata import version
from typing import Any

from wanger_greensite.domain.entities import (
    Assumption,
    InvalidRecord,
    Project,
    RecordChange,
    Site,
)
from wanger_greensite.domain.errors import (
    ConflictError,
    InvalidValueError,
    VersionConflictError,
)
from wanger_greensite.domain.geometry import GeographicPoint, SoftwareVersion
from wanger_greensite.ports.geospatial import GeospatialProcessor
from wanger_greensite.ports.persistence import Repository, UnitOfWork, UnitOfWorkFactory
from wanger_greensite.ports.runtime import Clock, IdFactory


@dataclass(frozen=True, slots=True)
class Context:
    unit_of_work: UnitOfWorkFactory
    clock: Clock
    new_id: IdFactory
    # The geometry libraries in use now. Results made with others are out of date.
    geometry_software: tuple[SoftwareVersion, ...] = ()


@dataclass(frozen=True, slots=True)
class Page[T]:
    """Part of a list. ``total`` also counts the invalid records."""

    items: tuple[T, ...]
    invalid_records: tuple[InvalidRecord, ...]
    total: int
    limit: int
    offset: int


def read_page[T](
    repository: Repository[T], parent_id: str | None, *, limit: int, offset: int
) -> Page[T]:
    items, invalid = repository.scan(parent_id, limit=limit, offset=offset)
    invalid = tuple(replace(record, document=None) for record in invalid)
    return Page(items, invalid, repository.count(parent_id), limit, offset)


def software_versions(geospatial: GeospatialProcessor) -> tuple[SoftwareVersion, ...]:
    return (
        SoftwareVersion("wanger-greensite", version("wanger-greensite")),
        *geospatial.software(),
    )


def describe_location(point: GeographicPoint) -> str:
    return f"Stated site location {point.latitude}, {point.longitude}"


def describe_parameter(name: str, value: str) -> str:
    return f"{name} = {value}"


def check_evidence(
    uow: UnitOfWork,
    project_id: str,
    evidence_ids: Iterable[str],
    synthetic: bool | None = None,
) -> tuple[str, ...]:
    """Require evidence from the same project, and keep synthetic labels intact.

    ``synthetic`` is the marker of the record that uses the evidence. Leave it out for a
    record that has none.
    """
    ids = tuple(dict.fromkeys(evidence_ids))
    for evidence_id in ids:
        evidence = uow.evidence.get(evidence_id)
        if evidence.project_id != project_id:
            raise ConflictError("The evidence belongs to a different project.")
        if evidence.synthetic and synthetic is False:
            raise InvalidValueError("A record based on synthetic evidence must be marked so.")
    return ids


def is_synthetic(uow: UnitOfWork, evidence_ids: Iterable[str], stated: bool) -> bool:
    """A record is synthetic if someone says so, or if one of its sources is."""
    return stated or any(uow.evidence.get(e).synthetic for e in evidence_ids)


def apply_changes[T: (Project, Site, Assumption)](
    context: Context,
    uow: UnitOfWork,
    repository: Repository[T],
    record_id: str,
    changes: Mapping[str, Any],
    expected_version: int,
) -> T:
    """Change some fields of a record that the caller read at ``expected_version``.

    Changes made since then are kept if they concern other fields. If they
    concern the same ones, nothing is written and the caller gets a conflict.
    """
    record = repository.get_for_update(record_id)
    if not 1 <= expected_version <= record.version:
        raise InvalidValueError("The expected version is not a version of this record.")
    actual = {name: value for name, value in changes.items() if getattr(record, name) != value}
    if not actual:
        return record
    if expected_version < record.version:
        history, unreadable = uow.changes.scan(record_id)
        since = {f for c in history if c.version > expected_version for f in c.fields}
        contested = sorted(actual) if unreadable else sorted(since & set(actual))
        if contested:
            raise VersionConflictError(
                f"Another update has changed: {', '.join(contested)}. Nothing was written.",
                hint=f"Read version {record.version} of the record, then decide again.",
            )
    now = context.clock()
    new_version = record.version + 1
    stamps: dict[str, Any] = {} if isinstance(record, Assumption) else {"updated_at": now}
    changed: T = replace(record, **actual, **stamps, version=new_version)
    repository.replace(changed)
    previous = {name: getattr(record, name) for name in actual}
    uow.changes.add(
        RecordChange(context.new_id(), record_id, new_version, now, tuple(sorted(actual)), previous)
    )
    return changed
