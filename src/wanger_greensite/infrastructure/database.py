"""SQL persistence. Each record is a validated JSON document with relational keys.

Creation order is the integer primary key. Compatible with SQLite and PostgreSQL.
"""

from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Any, Protocol, Self

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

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
from wanger_greensite.domain.errors import ConflictError, NotFoundError
from wanger_greensite.shared.serialization import from_jsonable, to_jsonable

metadata = sa.MetaData(
    naming_convention={
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s",
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "pk": "pk_%(table_name)s",
    }
)


def _table(name: str, parent: str | None, *extra: Any) -> sa.Table:
    columns: list[Any] = [
        sa.Column("sequence", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("id", sa.String(64), nullable=False, unique=True),
    ]
    if parent is not None:
        key = sa.ForeignKey(f"{parent}.id")
        columns.append(sa.Column("parent_id", sa.String(64), key, nullable=False, index=True))
    columns.append(sa.Column("document", sa.JSON, nullable=False))
    return sa.Table(name, metadata, *columns, *extra)


projects = _table("projects", None)
sites = _table("sites", "projects")
evidence = _table("evidence", "projects")
decisions = _table("decisions", "projects")
boundaries = _table(
    "boundaries",
    "sites",
    sa.Column("revision", sa.Integer, nullable=False),
    sa.UniqueConstraint("parent_id", "revision"),
)
observations = _table("observations", "sites")
assumptions = _table("assumptions", "sites")
climate_series = _table("climate_series", "sites")
scenarios = _table("scenarios", "sites")
analysis_runs = _table("analysis_runs", "sites")


class _Entity(Protocol):
    @property
    def id(self) -> str: ...


class SqlRepository[T: _Entity]:
    def __init__(
        self,
        connection: sa.Connection,
        table: sa.Table,
        kind: type[T],
        parent: Callable[[T], str] | None = None,
        columns: Callable[[T], dict[str, Any]] = lambda _: {},
    ) -> None:
        self._connection = connection
        self._table = table
        self._kind = kind
        self._parent = parent
        self._columns = columns

    def add(self, entity: T) -> None:
        values = {"id": entity.id, "document": to_jsonable(entity), **self._columns(entity)}
        if self._parent is not None:
            values["parent_id"] = self._parent(entity)
        try:
            self._connection.execute(sa.insert(self._table).values(**values))
        except sa.exc.IntegrityError as error:
            raise ConflictError("The record conflicts with an existing one. Try again.") from error

    def replace(self, entity: T) -> None:
        self._connection.execute(
            sa.update(self._table)
            .where(self._table.c.id == entity.id)
            .values(document=to_jsonable(entity))
        )

    def get(self, entity_id: str) -> T:
        document = self._connection.execute(
            sa.select(self._table.c.document).where(self._table.c.id == entity_id)
        ).scalar_one_or_none()
        if document is None:
            raise NotFoundError(f"No {self._kind.__name__} has this identifier.")
        return from_jsonable(self._kind, document)

    def get_for_update(self, entity_id: str) -> T:
        # SQLite has no SELECT FOR UPDATE. An update that changes nothing takes
        # the write lock on both databases before the record is read.
        self._connection.execute(
            sa.update(self._table).where(self._table.c.id == entity_id).values(id=entity_id)
        )
        return self.get(entity_id)

    def list(
        self, parent_id: str | None = None, *, limit: int | None = None, offset: int = 0
    ) -> list[T]:
        query = sa.select(self._table.c.document).order_by(self._table.c.sequence)
        if parent_id is not None:
            query = query.where(self._table.c.parent_id == parent_id)
        if limit is not None:
            query = query.limit(limit).offset(offset)
        return [from_jsonable(self._kind, d) for d in self._connection.execute(query).scalars()]

    def latest(self, parent_id: str) -> T | None:
        document = self._connection.execute(
            sa.select(self._table.c.document)
            .where(self._table.c.parent_id == parent_id)
            .order_by(self._table.c.sequence.desc())
            .limit(1)
        ).scalar_one_or_none()
        return None if document is None else from_jsonable(self._kind, document)


class SqlUnitOfWork:
    """One transaction. Leaving the block without ``commit`` rolls it back."""

    def __init__(self, engine: sa.Engine) -> None:
        self._engine = engine

    def __enter__(self) -> Self:
        c = self._connection = self._engine.connect()
        self.projects = SqlRepository(c, projects, Project)
        self.sites = SqlRepository(c, sites, Site, lambda e: e.project_id)
        self.evidence = SqlRepository(c, evidence, Evidence, lambda e: e.project_id)
        self.decisions = SqlRepository(c, decisions, DecisionRecord, lambda e: e.project_id)
        self.boundaries = SqlRepository(
            c, boundaries, SiteBoundary, lambda e: e.site_id, lambda e: {"revision": e.revision}
        )
        self.observations = SqlRepository(c, observations, Observation, lambda e: e.site_id)
        self.assumptions = SqlRepository(c, assumptions, Assumption, lambda e: e.site_id)
        self.climate_series = SqlRepository(c, climate_series, ClimateSeries, lambda e: e.site_id)
        self.scenarios = SqlRepository(c, scenarios, Scenario, lambda e: e.site_id)
        self.runs = SqlRepository(c, analysis_runs, AnalysisRun, lambda e: e.site_id)
        return self

    def commit(self) -> None:
        self._connection.commit()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._connection.close()


def create_engine(url: str) -> sa.Engine:
    """Open a database. Statement parameters are kept out of logs and errors."""
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return sa.create_engine(parsed, hide_parameters=True)
    options: dict[str, Any] = {}
    if parsed.database in (None, "", ":memory:"):
        # One shared connection, or every checkout would see an empty database.
        options = {"poolclass": sa.StaticPool, "connect_args": {"check_same_thread": False}}
    else:
        Path(str(parsed.database)).parent.mkdir(parents=True, exist_ok=True)
    engine = sa.create_engine(parsed, hide_parameters=True, **options)

    @sa.event.listens_for(engine, "connect")
    def _enforce_foreign_keys(connection: Any, _: Any) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


def migrate(engine: sa.Engine) -> None:
    """Bring the database schema up to the newest version."""
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
