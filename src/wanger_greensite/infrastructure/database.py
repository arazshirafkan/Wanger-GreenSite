"""SQL persistence. Each record is a validated JSON document with relational keys.

Creation order is the integer primary key. Compatible with SQLite and PostgreSQL.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import TracebackType
from typing import Any, Protocol, Self

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy.engine import make_url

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
from wanger_greensite.domain.errors import (
    BusyError,
    ConflictError,
    DomainError,
    InvalidRecordError,
    NotFoundError,
)
from wanger_greensite.shared.serialization import from_jsonable, to_jsonable

metadata = sa.MetaData(
    naming_convention={
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s",
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "pk": "pk_%(table_name)s",
    }
)


def _table(
    name: str, parent: str | None, *extra: sa.schema.SchemaItem, linked: bool = True
) -> sa.Table:
    columns: list[Any] = [
        sa.Column("sequence", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("id", sa.String(64), nullable=False, unique=True),
    ]
    if parent is not None:
        keys = [sa.ForeignKey(f"{parent}.id")] if linked else []
        columns.append(sa.Column("parent_id", sa.String(64), *keys, nullable=False, index=True))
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
source_files = _table("source_files", "projects")
climate_imports = _table("climate_imports", "sites")
scenarios = _table("scenarios", "sites")
analysis_runs = _table("analysis_runs", "sites")
# The parent is a project, site, or assumption, so no foreign key is possible.
record_changes = _table(
    "record_changes",
    "record",
    sa.Column("version", sa.Integer, nullable=False),
    sa.UniqueConstraint("parent_id", "version"),
    linked=False,
)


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
        return self._get(sa.select(self._table.c.document).where(self._table.c.id == entity_id))

    def _get(self, query: sa.Select[Any]) -> T:
        document = self._connection.execute(query).scalar_one_or_none()
        if document is None:
            raise NotFoundError(f"No {self._kind.__name__} has this identifier.")
        return self._require(document)

    def _read(self, document: Any) -> T | InvalidRecord:
        try:
            return from_jsonable(self._kind, document)
        except ValidationError as error:
            reason = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'record'}: {e['msg']}"
                for e in error.errors(include_input=False, include_url=False)[:5]
            )
        except DomainError as error:
            reason = error.message
        except (ValueError, TypeError, OverflowError) as error:
            reason = f"The record could not be read ({type(error).__name__})."
        stored_id = document.get("id") if isinstance(document, dict) else None
        return InvalidRecord(self._kind.__name__, str(stored_id), reason, document)

    def _require(self, document: Any) -> T:
        record = self._read(document)
        if isinstance(record, InvalidRecord):
            raise InvalidRecordError(
                f"The stored {record.record_type} {record.id} is not valid: {record.reason}",
                hint="Reports skip and list invalid records. The project export contains it.",
            )
        return record

    def get_for_update(self, entity_id: str) -> T:
        # SQLite ignores FOR UPDATE. There, a writing unit of work already holds
        # the only write lock of the database.
        query = sa.select(self._table.c.document).where(self._table.c.id == entity_id)
        return self._get(query.with_for_update())

    def scan(
        self, parent_id: str | None = None, *, limit: int | None = None, offset: int = 0
    ) -> tuple[tuple[T, ...], tuple[InvalidRecord, ...]]:
        # The key column is used, because an invalid document may lack its id.
        query = sa.select(self._table.c.id, self._table.c.document).order_by(self._table.c.sequence)
        if parent_id is not None:
            query = query.where(self._table.c.parent_id == parent_id)
        if limit is not None:
            query = query.limit(limit).offset(offset)
        valid: list[T] = []
        invalid: list[InvalidRecord] = []
        for key, document in self._connection.execute(query):
            record = self._read(document)
            if isinstance(record, InvalidRecord):
                invalid.append(replace(record, id=key))
            else:
                valid.append(record)
        return tuple(valid), tuple(invalid)

    def count(self, parent_id: str | None = None) -> int:
        query = sa.select(sa.func.count()).select_from(self._table)
        if parent_id is not None:
            query = query.where(self._table.c.parent_id == parent_id)
        return int(self._connection.execute(query).scalar_one())

    def latest(self, parent_id: str) -> T | None:
        document = self._connection.execute(
            sa.select(self._table.c.document)
            .where(self._table.c.parent_id == parent_id)
            .order_by(self._table.c.sequence.desc())
            .limit(1)
        ).scalar_one_or_none()
        return None if document is None else self._require(document)


class SqlUnitOfWork:
    """One transaction. Leaving the block without ``commit`` rolls it back."""

    def __init__(self, engine: sa.Engine, *, write: bool = False) -> None:
        self._engine = engine
        self._write = write
        self._erased = False

    def __enter__(self) -> Self:
        options: dict[str, Any] = {WRITE_OPTION: self._write}
        if self._engine.dialect.name == "postgresql" and not self._write:
            # Several queries of one report must see the same state.
            options["isolation_level"] = "REPEATABLE READ"
        c = self._connection = self._engine.connect().execution_options(**options)
        try:
            c.begin()
        except sa.exc.OperationalError as error:
            c.close()
            raise _busy(error) from error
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
        self.source_files = SqlRepository(c, source_files, SourceFile, lambda e: e.project_id)
        self.climate_imports = SqlRepository(c, climate_imports, ClimateImport, lambda e: e.site_id)
        self.scenarios = SqlRepository(c, scenarios, Scenario, lambda e: e.site_id)
        self.runs = SqlRepository(c, analysis_runs, AnalysisRun, lambda e: e.site_id)
        self.changes = SqlRepository(
            c, record_changes, RecordChange, lambda e: e.record_id, lambda e: {"version": e.version}
        )
        return self

    def erase_project(self, project_id: str) -> None:
        c = self._connection
        project_sites = sa.select(sites.c.id).where(sites.c.parent_id == project_id)
        project_assumptions = sa.select(assumptions.c.id).where(
            assumptions.c.parent_id.in_(project_sites)
        )
        edited = record_changes.c.parent_id
        c.execute(
            sa.delete(record_changes).where(
                (edited == project_id) | edited.in_(project_sites) | edited.in_(project_assumptions)
            )
        )
        for table in (
            boundaries,
            observations,
            assumptions,
            climate_series,
            climate_imports,
            scenarios,
            analysis_runs,
        ):
            c.execute(sa.delete(table).where(table.c.parent_id.in_(project_sites)))
        for table in (sites, evidence, decisions, source_files):
            c.execute(sa.delete(table).where(table.c.parent_id == project_id))
        if c.execute(sa.delete(projects).where(projects.c.id == project_id)).rowcount == 0:
            raise NotFoundError("No Project has this identifier.")
        self._erased = True

    def commit(self) -> None:
        try:
            self._connection.commit()
        except sa.exc.OperationalError as error:
            raise _busy(error) from error
        if self._erased and self._engine.dialect.name == "sqlite":
            # Deleted text would otherwise stay in the write-ahead log for a while.
            driver = self._connection.connection.driver_connection
            assert driver is not None
            driver.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._connection.close()


def _busy(error: sa.exc.OperationalError) -> Exception:
    if "locked" in str(error.orig) or "busy" in str(error.orig):
        return BusyError("The database is busy. Nothing was changed.", hint="Try again.")
    return error


WRITE_OPTION = "greensite_write"
SQLITE_LOCK_TIMEOUT_S = 15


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
        # Only the current user may enter a newly created data folder.
        Path(str(parsed.database)).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        options = {"connect_args": {"timeout": SQLITE_LOCK_TIMEOUT_S}}
    engine = sa.create_engine(parsed, hide_parameters=True, **options)

    @sa.event.listens_for(engine, "connect")
    def _configure(connection: Any, _: Any) -> None:
        # Python's own transaction handling starts too late for a consistent read.
        connection.isolation_level = None
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA secure_delete=ON")
        # Readers keep one state while another connection writes.
        connection.execute("PRAGMA journal_mode=WAL")

    @sa.event.listens_for(engine, "begin")
    def _begin(connection: sa.Connection) -> None:
        # A writer takes the lock before reading, so it never acts on old data.
        write = connection.get_execution_options().get(WRITE_OPTION, True)
        connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")

    return engine


def migration_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    return config


def migrate(engine: sa.Engine) -> None:
    """Bring the database schema up to the newest version."""
    config = migration_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def is_ready(engine: sa.Engine) -> bool:
    """Tell whether the database answers and has the newest schema."""
    head = ScriptDirectory.from_config(migration_config()).get_current_head()
    try:
        with engine.connect().execution_options(**{WRITE_OPTION: False}) as connection:
            return MigrationContext.configure(connection).get_current_revision() == head
    except sa.exc.SQLAlchemyError:
        return False
