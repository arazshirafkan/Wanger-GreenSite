"""Dependencies and reference checks shared by use cases."""

from collections.abc import Iterable
from dataclasses import dataclass

from wanger_greensite.domain.errors import ConflictError, InvalidValueError
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.domain.quality import Classification
from wanger_greensite.ports.persistence import UnitOfWork, UnitOfWorkFactory
from wanger_greensite.ports.runtime import Clock, IdFactory


@dataclass(frozen=True, slots=True)
class Context:
    unit_of_work: UnitOfWorkFactory
    clock: Clock
    new_id: IdFactory


def describe_location(point: GeographicPoint) -> str:
    return f"Stated site location {point.latitude}, {point.longitude}"


def describe_parameter(name: str, value: str) -> str:
    return f"{name} = {value}"


def check_evidence(
    uow: UnitOfWork,
    project_id: str,
    evidence_ids: Iterable[str],
    classification: Classification | None = None,
) -> tuple[str, ...]:
    """Require evidence from the same project, and keep synthetic labels intact."""
    ids = tuple(dict.fromkeys(evidence_ids))
    for evidence_id in ids:
        evidence = uow.evidence.get(evidence_id)
        if evidence.project_id != project_id:
            raise ConflictError("The evidence belongs to a different project.")
        if (
            evidence.synthetic
            and classification is not None
            and classification is not Classification.SYNTHETIC
        ):
            raise InvalidValueError(
                "A value based on synthetic evidence must be classified as synthetic."
            )
    return ids
