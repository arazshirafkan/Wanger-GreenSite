"""Contracts for scenario comparison, data assessment, and decision support."""

import math
from dataclasses import dataclass
from enum import StrEnum

from wanger_greensite.domain.analysis import IndicatorValue
from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import Quantity, Unit


class Comparability(StrEnum):
    COMPARABLE = "comparable"
    INCOMPATIBLE = "incompatible"
    MISSING_VALUES = "missing_values"


@dataclass(frozen=True, slots=True)
class ComparisonCell:
    scenario_id: str
    result_id: str | None
    value: IndicatorValue | None
    # Difference from the first scenario; None unless the row is comparable.
    difference_from_baseline: Quantity | None
    note: str | None = None
    classification: Classification | None = None


@dataclass(frozen=True, slots=True)
class ComparisonRow:
    indicator: str
    subject: str | None
    method: str | None
    comparability: Comparability
    explanation: str
    cells: tuple[ComparisonCell, ...]


@dataclass(frozen=True, slots=True)
class Criterion:
    """A user's value judgement, not a scientific fact.

    ``worst`` scores 0 and ``best`` scores 1, linearly, clamped in between.
    """

    indicator: str
    weight: float
    worst: Quantity
    best: Quantity
    rationale: str

    def __post_init__(self) -> None:
        if not (math.isfinite(self.weight) and self.weight > 0):
            raise InvalidValueError("A criterion weight must be positive.")
        if self.best.to(self.worst.unit).magnitude == self.worst.magnitude:
            raise InvalidValueError("The worst and best values of a criterion must differ.")
        if not self.rationale.strip():
            raise InvalidValueError("A criterion needs a rationale.")


@dataclass(frozen=True, slots=True)
class CriterionScore:
    indicator: str
    normalized_weight: float
    score: float | None
    contribution: float | None


@dataclass(frozen=True, slots=True)
class ScenarioScore:
    scenario_id: str
    # None when any criterion could not be scored; never a partial total.
    total: float | None
    parts: tuple[CriterionScore, ...]
    missing_criteria: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ScenarioRunReference:
    scenario_id: str
    scenario_name: str
    run_id: str | None


@dataclass(frozen=True, slots=True)
class ScenarioComparison:
    site_id: str
    contains_synthetic_data: bool
    scenarios: tuple[ScenarioRunReference, ...]
    rows: tuple[ComparisonRow, ...]
    criteria: tuple[Criterion, ...]
    scores: tuple[ScenarioScore, ...]
    notes: tuple[str, ...]


class InputState(StrEnum):
    PRESENT = "present"
    WEAK = "weak"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class DataItem:
    name: str
    required: bool
    state: InputState
    explanation: str
    needed_for: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DataAssessment:
    """Counts of supplied items. This is not a probability or a quality score."""

    site_id: str
    items: tuple[DataItem, ...]
    required_present: int
    required_total: int


class StatementKind(StrEnum):
    FACT = "fact"
    CALCULATION = "calculation"
    INTERPRETATION = "interpretation"
    RECOMMENDATION = "recommendation"
    UNRESOLVED_QUESTION = "unresolved_question"


class FindingCategory(StrEnum):
    OPPORTUNITY = "opportunity"
    CONSTRAINT = "constraint"
    MISSING_INFORMATION = "missing_information"
    CRITICAL_ASSUMPTION = "critical_assumption"
    CONFLICTING_EVIDENCE = "conflicting_evidence"
    PROFESSIONAL_REVIEW = "professional_review"
    NEXT_ANALYSIS = "next_analysis"


@dataclass(frozen=True, slots=True)
class Finding:
    kind: StatementKind
    category: FindingCategory
    statement: str
    # Record identifiers, or the rule that produced the finding.
    basis: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DecisionSupport:
    site_id: str
    contains_synthetic_data: bool
    findings: tuple[Finding, ...]


def score_quantity(value: Quantity, criterion: Criterion) -> float:
    worst = criterion.worst.magnitude
    best = criterion.best.to(criterion.worst.unit).magnitude
    position = (value.to(criterion.worst.unit).magnitude - worst) / (best - worst)
    return max(0.0, min(1.0, position))


def subtract(value: Quantity, baseline: Quantity) -> Quantity:
    """Subtract two quantities in the same unit. A temperature difference is in K."""
    if value.unit is not baseline.unit:
        raise InvalidValueError("Only values in the same unit can be subtracted.")
    unit = Unit.KELVIN if value.unit is Unit.CELSIUS else value.unit
    return Quantity(value.magnitude - baseline.magnitude, unit)
