"""Persistence ports."""

from types import TracebackType
from typing import Protocol, Self

from wanger_greensite.domain.analysis import AnalysisRun
from wanger_greensite.domain.climate_files import ClimateImport, SourceFile
from wanger_greensite.domain.entities import (
    Assumption,
    ClimateSeries,
    DecisionRecord,
    Evidence,
    InvalidRecord,
    Observation,
    Project,
    RecordChange,
    Scenario,
    Site,
    SiteBoundary,
)


class Repository[T](Protocol):
    """Stores one entity type. ``parent_id`` is the owning project, site, or record."""

    def add(self, entity: T) -> None: ...

    def replace(self, entity: T) -> None: ...

    def get(self, entity_id: str) -> T:
        """Return the entity or raise NotFoundError."""
        ...

    def get_for_update(self, entity_id: str) -> T:
        """Like ``get``, but block other writers of it until this unit of work ends."""
        ...

    def scan(
        self, parent_id: str | None = None, *, limit: int | None = None, offset: int = 0
    ) -> tuple[tuple[T, ...], tuple[InvalidRecord, ...]]:
        """Return usable entities in creation order, and separately the unusable records."""
        ...

    def count(self, parent_id: str | None = None) -> int: ...

    def latest(self, parent_id: str) -> T | None:
        """Return the newest entity, or raise InvalidRecordError. Never an older one."""
        ...


class UnitOfWork(Protocol):
    @property
    def projects(self) -> Repository[Project]: ...

    @property
    def sites(self) -> Repository[Site]: ...

    @property
    def boundaries(self) -> Repository[SiteBoundary]: ...

    @property
    def evidence(self) -> Repository[Evidence]: ...

    @property
    def observations(self) -> Repository[Observation]: ...

    @property
    def assumptions(self) -> Repository[Assumption]: ...

    @property
    def climate_series(self) -> Repository[ClimateSeries]: ...

    @property
    def source_files(self) -> Repository[SourceFile]: ...

    @property
    def climate_imports(self) -> Repository[ClimateImport]: ...

    @property
    def scenarios(self) -> Repository[Scenario]: ...

    @property
    def runs(self) -> Repository[AnalysisRun]: ...

    @property
    def decisions(self) -> Repository[DecisionRecord]: ...

    @property
    def changes(self) -> Repository[RecordChange]: ...

    def erase_project(self, project_id: str) -> None:
        """Permanently delete a project and every record that belongs to it."""
        ...

    def commit(self) -> None: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...


class UnitOfWorkFactory(Protocol):
    def __call__(self, *, write: bool = False) -> UnitOfWork:
        """Open a unit of work that reads one consistent state.

        A writing unit of work must be requested as such, so that it can take
        its lock before it reads.
        """
        ...
