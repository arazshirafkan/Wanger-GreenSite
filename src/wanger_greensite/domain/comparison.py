"""Contracts for scenario comparison, data assessment, and decision support."""

import math
from dataclasses import dataclass
from enum import StrEnum

from wanger_greensite.domain.analysis import IndicatorValue
from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import Quantity, ResultUncertainty, Unit


class Comparability(StrEnum):
    COMPARABLE = "comparable"
    INCOMPATIBLE = "incompatible"
    MISSING_VALUES = "missing_values"
    STALE = "stale"


@dataclass(frozen=True, slots=True)
class ComparisonCell:
    scenario_id: str
    result_id: str | None
    value: IndicatorValue | None
    # Difference from the first scenario; None unless the row is comparable.
    difference_from_baseline: Quantity | None
    note: str | None = None
    classification: Classification | None = None
    uncertainty: ResultUncertainty | None = None
    synthetic: bool = False


@dataclass(frozen=True, slots=True)
class ComparisonRow:
    indicator: str
    subject: str | None
    method: str | None
    comparability: Comparability
    explanation: str
    cells: tuple[ComparisonCell, ...]
    parameters: tuple[str, ...] = ()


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
    # The value was outside the stated range, so the score was limited to 0 or 1.
    limited: bool = False
    # Lowest and highest score within the stated uncertainty of the value, if it states one.
    low: float | None = None
    high: float | None = None


@dataclass(frozen=True, slots=True)
class ScenarioScore:
    scenario_id: str
    # None when any criterion could not be scored; never a partial total.
    total: float | None
    parts: tuple[CriterionScore, ...]
    missing_criteria: tuple[str, ...]
    # Worst cases of the total if every value lies within its stated uncertainty. None if a
    # value states none; no uncertainty is invented.
    low: float | None = None
    high: float | None = None


@dataclass(frozen=True, slots=True)
class WeightSensitivity:
    """Whether the order of total scores changes when one weight is scaled."""

    indicator: str
    factor: float
    order_changes: bool


@dataclass(frozen=True, slots=True)
class ScenarioRunReference:
    scenario_id: str
    scenario_name: str
    run_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ScenarioComparison:
    site_id: str
    contains_synthetic_data: bool
    scenarios: tuple[ScenarioRunReference, ...]
    rows: tuple[ComparisonRow, ...]
    criteria: tuple[Criterion, ...]
    scores: tuple[ScenarioScore, ...]
    notes: tuple[str, ...]
    weight_sensitivity: tuple[WeightSensitivity, ...] = ()


class InputState(StrEnum):
    PRESENT = "present"
    WEAK = "weak"
    MISSING = "missing"
    # A record exists but cannot be read, which is not the same as missing data.
    INVALID = "invalid"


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
    INDICATION = "indication"
    TRADE_OFF = "trade_off"
    CONSTRAINT = "constraint"
    MISSING_INFORMATION = "missing_information"
    CRITICAL_ASSUMPTION = "critical_assumption"
    CONFLICTING_EVIDENCE = "conflicting_evidence"
    PROFESSIONAL_REVIEW = "professional_review"
    NEXT_ANALYSIS = "next_analysis"


class FindingStrength(StrEnum):
    """How far the records support a statement. This is not a probability."""

    STRONG = "strongly_supported"
    PRELIMINARY = "preliminary"
    CONDITIONAL = "conditional"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class Finding:
    kind: StatementKind
    category: FindingCategory
    statement: str
    # Record identifiers, or the rule that produced the finding.
    basis: tuple[str, ...]
    strength: FindingStrength
    rationale: str
    evidence_ids: tuple[str, ...] = ()
    assumption_ids: tuple[str, ...] = ()
    method_ids: tuple[str, ...] = ()
    result_ids: tuple[str, ...] = ()
    unknowns: tuple[str, ...] = ()
    invalidated_by: tuple[str, ...] = ()
    would_improve: tuple[str, ...] = ()
    depends_on_synthetic_data: bool = False


@dataclass(frozen=True, slots=True)
class DecisionSupport:
    site_id: str
    contains_synthetic_data: bool
    findings: tuple[Finding, ...]


def is_outside_range(value: Quantity, criterion: Criterion) -> bool:
    return not 0 <= _position(value, criterion) <= 1


def score_quantity(value: Quantity, criterion: Criterion) -> float:
    return max(0.0, min(1.0, _position(value, criterion)))


def _position(value: Quantity, criterion: Criterion) -> float:
    worst = criterion.worst.magnitude
    best = criterion.best.to(criterion.worst.unit).magnitude
    return (value.to(criterion.worst.unit).magnitude - worst) / (best - worst)


def subtract(value: Quantity, baseline: Quantity) -> Quantity:
    """Subtract two quantities in the same unit. A temperature difference is in K."""
    if value.unit is not baseline.unit:
        raise InvalidValueError("Only values in the same unit can be subtracted.")
    unit = Unit.KELVIN if value.unit is Unit.CELSIUS else value.unit
    return Quantity(value.magnitude - baseline.magnitude, unit)
