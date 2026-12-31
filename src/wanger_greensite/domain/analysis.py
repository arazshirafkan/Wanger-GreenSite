"""Vendor-neutral contracts for analysis methods, runs, and results."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.geometry import SoftwareVersion
from wanger_greensite.domain.quality import Classification, QualityFlag
from wanger_greensite.domain.quantities import (
    Dimension,
    Quantity,
    Uncertainty,
    UncertaintyNotStated,
    Unit,
    Unknown,
)
from wanger_greensite.domain.validation import require_aware


class InputName(StrEnum):
    VERIFIED_BOUNDARY = "verified_boundary"
    LOCATION = "location"
    TIME_ZONE = "time_zone"
    INSTANT = "instant"
    DATE = "date"
    CLIMATE_SERIES = "climate_series"
    SCENARIO = "scenario"
    BUILDING_LENGTH = "building_length"
    BUILDING_WIDTH = "building_width"
    FLOOR_COUNT = "floor_count"
    FLOOR_TO_FLOOR_HEIGHT = "floor_to_floor_height"
    MAIN_FACADE_AZIMUTH = "main_facade_azimuth"
    WINDOW_HEIGHT = "window_height"
    OVERHANG_DEPTH = "overhang_depth"


class ValidationStatus(StrEnum):
    """What supports the method. None of these is a professional certification."""

    REFERENCE_TESTED = "reference_tested"
    DEFINITION = "arithmetic_definition"


@dataclass(frozen=True, slots=True)
class OutputDefinition:
    indicator: str
    unit: Unit | None
    description: str


@dataclass(frozen=True, slots=True)
class AnalysisMethod:
    id: str
    version: str
    name: str
    category: str
    description: str
    required_inputs: tuple[InputName, ...]
    outputs: tuple[OutputDefinition, ...]
    limitations: tuple[str, ...]
    applicability: str
    validation_status: ValidationStatus
    validation_note: str

    @property
    def needs_scenario(self) -> bool:
        return InputName.SCENARIO in self.required_inputs


@dataclass(frozen=True, slots=True)
class AnalysisParameters:
    """Explicit run parameters. Nothing is defaulted on the user's behalf."""

    instant: datetime | None = None
    day: date | None = None
    heating_base: Quantity | None = None
    cooling_base: Quantity | None = None

    def __post_init__(self) -> None:
        require_aware(self.instant, "Analysis instant")
        for base in (self.heating_base, self.cooling_base):
            if base is not None and base.dimension is not Dimension.TEMPERATURE:
                raise InvalidValueError("A degree-day base must be a temperature.")


class InputKind(StrEnum):
    SITE = "site"
    BOUNDARY = "boundary"
    CLIMATE_SERIES = "climate_series"
    SCENARIO = "scenario"
    PARAMETER = "parameter"


@dataclass(frozen=True, slots=True)
class InputReference:
    kind: InputKind
    reference: str
    description: str
    classification: Classification
    evidence_ids: tuple[str, ...] = ()


type IndicatorValue = Quantity | Unknown | datetime


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    id: str
    indicator: str
    value: IndicatorValue
    method_id: str
    method_version: str
    classification: Classification
    inputs: tuple[InputReference, ...]
    # Hash of every input that is not part of the scenario. Results are only
    # comparable between scenarios when this is equal.
    context_fingerprint: str
    flags: tuple[QualityFlag, ...] = ()
    uncertainty: Uncertainty = UncertaintyNotStated()
    # Distinguishes several results for one indicator, e.g. one per series.
    subject: str | None = None

    @property
    def evidence_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(e for i in self.inputs for e in i.evidence_ids))


class RunStatus(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    FAILED = "failed"


class BlockerCode(StrEnum):
    MISSING_INPUT = "missing_input"
    UNSUPPORTED_ANALYSIS = "unsupported_analysis"
    NOT_APPLICABLE = "not_applicable"
    EXECUTION_ERROR = "execution_error"


@dataclass(frozen=True, slots=True)
class Blocker:
    code: BlockerCode
    explanation: str
    missing_input: InputName | None = None


@dataclass(frozen=True, slots=True)
class MethodExecution:
    method_id: str
    method_version: str | None
    status: RunStatus
    blockers: tuple[Blocker, ...] = ()
    results: tuple[AnalysisResult, ...] = ()
    limitations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnalysisRun:
    id: str
    site_id: str
    scenario_id: str | None
    parameters: AnalysisParameters
    executions: tuple[MethodExecution, ...]
    status: RunStatus
    software: tuple[SoftwareVersion, ...]
    executed_at: datetime

    @property
    def results(self) -> tuple[AnalysisResult, ...]:
        return tuple(r for e in self.executions for r in e.results)


def combine_status(statuses: list[RunStatus]) -> RunStatus:
    """Summarize executions without hiding any that did not succeed."""
    if not statuses:
        raise InvalidValueError("At least one analysis method is required.")
    unique = set(statuses)
    if len(unique) == 1:
        return unique.pop()
    if unique <= {RunStatus.BLOCKED, RunStatus.FAILED}:
        return RunStatus.FAILED
    return RunStatus.PARTIAL
