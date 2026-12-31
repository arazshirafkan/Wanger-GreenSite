"""Domain errors. Each carries a stable code so that interfaces can translate it."""


class DomainError(Exception):
    """Base class for expected, actionable errors."""

    code = "domain_error"

    def __init__(self, message: str, *, code: str | None = None, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint
        if code is not None:
            self.code = code


class InvalidValueError(DomainError):
    code = "invalid_value"


class UnitError(DomainError):
    code = "invalid_unit"


class GeometryError(DomainError):
    code = "invalid_geometry"


class CrsError(DomainError):
    code = "invalid_crs"


class NotFoundError(DomainError):
    code = "not_found"


class ConflictError(DomainError):
    code = "conflict"


class VersionConflictError(ConflictError):
    """Another update changed the same fields since the caller read the record."""

    code = "version_conflict"


class BusyError(ConflictError):
    """The database stayed locked by other writers. Nothing was changed."""

    code = "busy"


class InvalidRecordError(DomainError):
    """A stored record no longer satisfies the rules of its type."""

    code = "invalid_stored_record"
