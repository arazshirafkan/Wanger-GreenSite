"""Persistence ports."""

from types import TracebackType
from typing import Protocol, Self

from wanger_greensite.domain.analysis import AnalysisRun
from wanger_greensite.domain.entities import (
    Assumption,
    ClimateSeries,
    DecisionRecord,
    Evidence,
    Observation,
    Project,
    Scenario,
    Site,
    SiteBoundary,
)


class Repository[T](Protocol):
    """Stores one entity type. ``parent_id`` is the owning project or site."""

    def add(self, entity: T) -> None: ...

    def replace(self, entity: T) -> None: ...

    def get(self, entity_id: str) -> T:
        """Return the entity or raise NotFoundError."""
        ...

    def get_for_update(self, entity_id: str) -> T:
        """Like ``get``, but block other writers of it until this unit of work ends."""
        ...

    def list(
        self, parent_id: str | None = None, *, limit: int | None = None, offset: int = 0
    ) -> list[T]:
        """Return entities in creation order."""
        ...

    def latest(self, parent_id: str) -> T | None: ...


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
    def scenarios(self) -> Repository[Scenario]: ...

    @property
    def runs(self) -> Repository[AnalysisRun]: ...

    @property
    def decisions(self) -> Repository[DecisionRecord]: ...

    def commit(self) -> None: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...


class UnitOfWorkFactory(Protocol):
    def __call__(self) -> UnitOfWork: ...
